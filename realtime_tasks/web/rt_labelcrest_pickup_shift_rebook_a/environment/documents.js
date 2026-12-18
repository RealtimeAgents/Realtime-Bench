'use strict';

const documentKinds = {label: 'Label', packing: 'Packing Slip', pick: 'Pick List', summary: 'Order Summary', manifest: 'End Of Day Form'};
const labelFormatOptions = ['4 x 6', '8.5 x 11', 'A4', 'A6'];
const labelFormatText = value => ['A4', 'A6'].includes(value) ? value : value.replace(' x ', '" x ') + '"';
function printMenu(key, options = ['packing', 'label', 'pick', 'summary']) {
  return {html: options.map(kind => btn(documentKinds[kind], 'choose', 'menu-' + key + '-' + kind, {value: kind, key, css: 'menu-item'})).join('')};
}
function orderPrintContext(parts, kind) {
  const labels = parts.map(labelOf).filter(label => label && label.void_at === null && !label.manual);
  if (kind === 'label' && !labels.length) {
    if (current()) current().error = 'There is no purchased label for the selected shipment.';
    else feedback('There is no purchased label for the selected shipment.', true);
    return;
  }
  showPrint({kind, labels: labels.map(label => label.id), parts: kind !== 'label' ? parts.map(part => part.id) : [], batch: null, manifest: null});
}
for (const key of ['order-print', 'detail-print', 'sidebar-print']) {
  menus[key] = () => printMenu(key, ui.batch && key === 'order-print' ? ['packing', 'pick', 'summary'] : undefined);
  choices[key] = kind => {
    let parts = key === 'detail-print' ? contextParts() : activeParts();
    if (key === 'order-print' && ui.batch && !parts.length) parts = w.batches[ui.batch].parts.map(partOf).filter(Boolean);
    orderPrintContext(parts, kind);
  };
}
for (const key of ['ship-print', 'shipment-detail-print']) {
  menus[key] = () => printMenu(key, ['label', 'packing', 'pick', 'summary']);
  choices[key] = kind => showPrint({kind, labels: key === 'ship-print' ? activeLabels().map(label => label.id) : [current().label],
    parts: [], batch: null, manifest: null});
}

function showPrint(context, justBought = false) {
  let labelIds = context.labels || [];
  if (context.kind === 'label') {
    labelIds = labelIds.filter(id => w.labels[id] && !w.labels[id].manual && w.labels[id].void_at === null);
    if (!labelIds.length) {
      if (current()) current().error = 'Select a shipment with a printable label.';
      else feedback('Select a shipment with a printable label.', true);
      render();
      return;
    }
  }
  const data = {...context, labels: labelIds, page: 0, zoom: 100, thumbnails: labelIds.length > 1, savedDefault: false};
  if (!justBought && data.kind === 'label' && labelIds.some(id => w.labels[id].printed_at !== null)) show('reprint', {preview: data});
  else show('print', data);
}
dialogs.reprint = data => dialogFrame(data, 'Print Warning',
  '<div class="print-warning"><span class="warn" aria-hidden="true">▲</span><p>This label has already been printed. Reprint anyway?</p></div>',
  footer('Yes, Reprint', 'reprint-confirm', {id: 'reprint-confirm'}), 'small-dialog');

function openCost(parts, {mode = 'buy', batch = null, print = true, returnTo = null} = {}) {
  if (!parts.length) {
    feedback('Select shipments to process.', true);
    return;
  }
  const data = {parts: parts.map(part => part.id), mode, batch, print, returnTo, dateDraft: '', dateTouched: false, funds: '', errors: new Set()};
  const invalid = parts.filter(part => part.problem || !shippable(part));
  if (invalid.length) {
    if (mode === 'batch' || parts.length > 1) show('batch-errors', data);
    else if (current()) { current().error = invalid[0].problem || 'The selected shipment cannot get a label.'; render(); }
    else feedback(invalid[0].problem || 'The selected shipment cannot get a label.', true);
    return;
  }
  const prepaid = parts.reduce((sum, part) => {
    const account = w.directory.services[part.service]?.account;
    return sum + (w.directory.accounts[account]?.prepaid ? part.rate || 0 : 0);
  }, 0);
  const deficit = Math.max(0, prepaid - w.balance);
  if (parts.length > 1 || mode === 'batch' || deficit) {
    data.funds = deficit ? (Math.max(1000, deficit) / 100).toFixed(2) : '';
    show('cost', data);
  } else executePurchase(data);
}

function executePurchase(data) {
  const command = {
    operation: data.mode === 'batch' ? 'process_batch' : 'buy_labels',
    parts: data.parts, date: data.dateTouched ? parseDate(data.dateDraft) : null,
    print: data.print, funds: data.funds ? fromMoney(data.funds) : 0,
  };
  if (data.mode === 'batch') {
    command.batch = data.batch;
    if (data.useAll) command.parts = [];
  }
  const before = new Set(Object.keys(w.batches));
  send(command, () => {
    if (current() === data) ui.stack.pop();
    if (data.mode === 'batch') show('batch-status', {batch: data.batch, errorsOpen: false, printRequested: data.print});
    else if (data.parts.length > 1) {
      const batches = values(w.batches).filter(batch => !before.has(batch.id) && batch.parts.some(id => data.parts.includes(id)));
      if (batches.length) show('batch-status', {batch: batches[0].id, siblings: batches.map(batch => batch.id), errorsOpen: false, printRequested: data.print});
    } else if (data.print) {
      const label = labelOf(w.parts[data.parts[0]]);
      if (label) showPrint({kind: 'label', labels: [label.id], parts: [], batch: null, manifest: null}, true);
    }
  });
}
function costSummary(data) {
  const packages = data.parts.map(partOf).filter(Boolean);
  const total = packages.reduce((sum, part) => sum + (part.rate || 0), 0);
  const prepay = packages.reduce((sum, part) => sum + (w.directory.accounts[w.directory.services[part.service]?.account]?.prepaid ? part.rate || 0 : 0), 0);
  const funds = data.funds ? fromMoney(data.funds) : 0;
  const deficit = Math.max(0, prepay - w.balance);
  const date = data.dateTouched ? data.dateDraft : dateText(packages.length ? effectiveDate(packages[0]) : w.clock.today);
  const valid = (!data.dateTouched || !!parseDate(date)) && funds >= (deficit ? Math.max(1000, deficit) : 0);
  return {packages, total, prepay, funds, deficit, date, valid};
}
dialogs.cost = data => {
  const summary = costSummary(data);
  const accounts = new Map();
  for (const part of summary.packages) {
    const key = w.directory.services[part.service]?.account;
    let group = accounts.get(key);
    if (!group) {
      group = new Map();
      accounts.set(key, group);
    }
    group.set(part.service, (group.get(part.service) || 0) + (part.rate || 0));
  }
  const blocks = [...accounts].map(([key, group]) => '<div class="cost-account"><div class="line-heading"><h3>' +
    esc(nameOf(w.directory.accounts, key)) + '</h3>' + (w.directory.accounts[key]?.prepaid ? '<strong class="valid">Current Balance: ' + money(w.balance) + '</strong>' : '') +
    '</div>' + [...group].map(([service, cents]) => '<div class="cost-line"><span>' + esc(serviceName(service)) + '</span><strong>' + money(cents) + '</strong></div>').join('') +
    '<div class="cost-subtotal">Postage Cost Subtotal: <strong>' + money([...group.values()].reduce((a, b) => a + b, 0)) + '</strong></div></div>').join('');
  const add = summary.deficit ? '<div class="add-funds"><div><strong class="warn">Insufficient balance. Add funds to continue.</strong><div>Minimum purchase ' +
    money(Math.max(1000, summary.deficit)) + '</div></div>' +
    field('Add Funds', moneyField('cost-funds', data.funds, 'cost-funds'), {id: 'cost-funds'}) + '</div>' : '';
  const dates = '<div class="cost-scheduled">' + field('Scheduled Ship Date', calendarField('cost-date', 'cost-date', summary.date, {bind: 'cost-date'}), {id: 'cost-date'}) +
    '<span>Total Funds to Add: <strong id="cost-funds-total">' + money(Math.max(0, summary.funds)) + '</strong></span>' +
    '<span>Total Postage Cost: <strong>' + money(summary.total) + '</strong></span></div>';
  return dialogFrame(data, data.mode === 'batch' || data.parts.length > 1 ? 'Label Batch Status: Cost Review' : 'Cost Review',
    '<div class="cost-body">' + blocks + add + '</div>' + dates,
    footer('Continue', 'cost-submit', {id: 'cost-submit', disabled: !summary.valid}), 'cost-dialog');
};
menus['cost-date'] = () => calendarMenu('cost-date', parseDate(costSummary(current()).date) || w.clock.today, w.clock.today);
choices['cost-date'] = value => { current().dateTouched = true; current().dateDraft = dateText(Number(value)); };

dialogs['batch-errors'] = data => {
  const invalid = data.parts.map(partOf).filter(part => part && (part.problem || !shippable(part)));
  return dialogFrame(data, 'Errors and Warnings', '<p>Resolve or ignore errors on shipments before creating labels.</p>' +
    btn('Remove Selected', 'remove-error-selected', 'remove-error-selected', {disabled: !data.errors.size}) +
    '<table class="detail-table errors-table"><thead><tr><th></th><th>Order #</th><th>Problem</th><th>Remove from Batch</th></tr></thead><tbody>' +
    invalid.map(part => '<tr><td>' + checkbox('error-select-' + part.id, 'Select ' + partNumber(part), data.errors.has(part.id), 'error-select',
      {value: part.id, hiddenLabel: true}) + '</td><td>' + link(partNumber(part), 'order-detail', 'error-open-' + part.id, {value: part.id}) +
      '</td><td class="warn">▲ ' + esc(part.problem || 'Shipment is no longer awaiting postage.') + '</td><td>' +
      link('Remove', 'remove-error', 'error-remove-' + part.id, {value: part.id}) + '</td></tr>').join('') +
    '</tbody></table>', invalid.length ? '' : footer('Continue', 'review-corrected', {id: 'review-corrected'}), 'error-dialog');
};

function printingSetup() {
  const format = labelFormatText(w.options.format) + (w.options.packing_slip ? ' (w/ Packing Slip)' : '');
  const rows = [
    ['Label', format], ['Return Label', format], ['Packing Slip', w.options.packing_slip ? 'Included w/ Labels' : '8.5" x 11"'],
    ['End Of Day Form', '8.5" x 11"'], ['Other Forms', '8.5" x 11"'], ['Order Summary', '8.5" x 11"'], ['Pick List', '8.5" x 11"'],
  ];
  return '<div class="workspace-head"><h1>Printing Setup</h1></div><section class="printing-body"><p>Choose how your documents print from Labelcrest. ' +
    'Document Options are account-wide settings, but your Print To settings will be saved for this machine and browser only.</p>' +
    '<table class="detail-table setup-table"><thead><tr><th>Document Type</th><th>Print To</th><th>Document Format</th><th>Options</th></tr></thead><tbody>' +
    rows.map(([name, size], i) => '<tr><td>' + esc(name) + '</td><td>Always Prompt</td><td>' + esc(size) + '</td><td>' +
      (i === 0 ? link('Document Options', 'document-options', 'label-options') : '') + '</td></tr>').join('') + '</tbody></table></section>';
}
function labelOptionsDialog(data) {
  const d = data.options;
  const docSize = labelFormatText(d.format);
  const cards = '<div class="format-cards">' + [false, true].map(packing => btn(
    '<strong>' + esc(docSize + (packing ? ' + Packing Slip' : '')) + '</strong><span class="format-hint">' +
    (['A4', '8.5 x 11'].includes(d.format) ? 'Letter / Inkjet Printer' : 'Label Printer') +
    '</span><span class="format-illustration" aria-hidden="true"><i></i>' + (packing ? '<i></i>' : '') + '</span>',
    'doc-packing', packing ? 'format-with-packing' : 'format-label-only', {value: packing ? 'yes' : 'no', css: d.packing_slip === packing ? 'chosen' : '', raw: true}
  )).join('') + '</div>';
  const html = '<div class="info-line">Adjusting any of the following options affects all users on your account.</div>' +
    '<div class="format-tabs">' + labelFormatOptions.map(value => btn(labelFormatText(value), 'doc-format', 'format-' + safeId(value),
      {value, css: value === d.format ? 'tab-active' : ''})).join('') + '</div>' + cards + link('View Sample Label', 'preview-settings', 'sample-label') +
    '<div class="label-pref-grid">' + field('Label DPI', optionButton('doc-dpi', d.dpi + ' DPI', 'doc-dpi'), {id: 'doc-dpi'}) +
    field('Batch Summary Page Option', optionButton('doc-summary', w.directory.summary_options[d.summary], 'doc-summary'), {id: 'doc-summary'}) +
    field('Order Labels By', optionButton('doc-order-by', w.directory.sort_options[d.order_by], 'doc-order-by'), {id: 'doc-order-by'}) + '</div>' +
    '<section class="opt-section"><h3>Label Branding</h3>' + checkbox('doc-branding', 'Print my store logos on my shipping labels.', d.branding, 'doc-branding') +
    '</section><section class="opt-section"><h3>Label Messages</h3><p>Define up to 3 custom messages to print on your labels. Each message is limited to 26 characters.</p>' +
    d.messages.map((value, i) => field('Message #' + (i + 1), '<div class="label-message-control">' + input('doc-message-' + i, value, {bind: 'label-message', attrs: 'maxlength="26"'}) +
      icon('⌄', 'Choose field replacement', 'dropdown', 'replacement-' + i, {key: 'replacement-' + i}) + '</div>', {id: 'doc-message-' + i})).join('') +
    '</section><section class="opt-section cutoff-section"><h3>Shipping Cutoff</h3><div class="cutoff-line">' +
    checkbox('shipping-cutoff-check', 'Set the Ship Date to the next day if the time is after:', d.cutoff_on, 'shipping-cutoff-check') +
    optionButton('shipping-cutoff-time', timeText(d.cutoff_minute), 'shipping-cutoff-time', {disabled: !d.cutoff_on}) + '</div></section>';
  const tail = '<div class="foot-actions">' + btn('Preview', 'preview-settings', 'preview-settings') +
    btn('Save Settings', 'save-settings', 'save-settings', {css: 'primary', disabled: JSON.stringify(data.options) === JSON.stringify(w.options)}) + '</div>';
  return dialogFrame(data, 'Select a Label Layout', html, tail, 'label-options-dialog');
}
dialogs.options = labelOptionsDialog;
for (const [key, attr, list] of [
  ['doc-dpi', 'dpi', () => [[203, '203 DPI'], [300, '300 DPI']]],
  ['doc-summary', 'summary', () => entries(w.directory.summary_options)],
  ['doc-order-by', 'order_by', () => entries(w.directory.sort_options)],
  ['shipping-cutoff-time', 'cutoff_minute', () => quarterHours(0, 1425)],
]) {
  menus[key] = () => ({html: menuOptions(list(), key, current().options[attr]), css: key === 'shipping-cutoff-time' ? 'time-menu' : ''});
  choices[key] = value => { current().options[attr] = ['dpi', 'cutoff_minute'].includes(attr) ? Number(value) : value; };
}
for (let i = 0; i < 3; i++) {
  const key = 'replacement-' + i;
  const fields = ['Order #', 'Ship Date', 'Order Date', 'SKU #1', 'Product #1', 'Dimensions', 'Weight', 'Notes from Buyer', 'Custom Field #1', 'Buyer Name', 'Recipient Name'];
  menus[key] = () => ({html: menuOptions(fields.map(label => ['[' + label + ']', label]), key)});
  choices[key] = value => { current().options.messages[i] = value.slice(0, 26); };
}
function quarterHours(from, to) {
  const options = [];
  for (let minute = from; minute <= to; minute += 15) options.push([minute, timeText(minute)]);
  return options;
}

function documentPages(data) {
  const labels = data.labels.map(id => w.labels[id]).filter(Boolean);
  const parts = data.parts.map(partOf).filter(Boolean);
  const form = w.manifests[data.manifest];
  const batch = w.batches[data.batch];
  const mode = data.kind;
  if (mode === 'sample') {
    return [{heading: 'Sample Label', subheading: 'Labelcrest', code: 'LC012683467', section: 'Ship To',
      lines: ['Sample Recipient', '65 Wharf Lane', 'Milwaukee WI 53204', 'USA'], bottom: ['Sample Document', labelFormatText(data.format || '4 x 6')]}];
  }
  if (mode === 'manifest' && form) {
    if (!form.preview_ready) return [];
    const list = form.labels.map(id => w.labels[id]).filter(Boolean);
    const location = w.directory.locations[form.location];
    const pages = [{heading: nameOf(w.directory.carriers, w.directory.accounts[form.account]?.carrier),
      subheading: 'Shipment Confirmation Acceptance Notice',
      section: 'End Of Day Form ' + form.number, code: form.number,
      lines: ['Ship Date: ' + dateText(form.ship_date), 'Ship From: ' + location.name, compactAddress(location),
        'Total Packages: ' + form.labels.length], bottom: ['Scan once for the packages on this form.']}];
    const tracking = form.labels.map(id => dispatchLabel(id)?.tracking || 'Shipment ' + id.slice(1));
    for (let i = 0; i < tracking.length; i += 18) {
      pages.push({heading: 'End Of Day Form ' + form.number, subheading: 'Shipment List', section: 'Tracking #',
        lines: tracking.slice(i, i + 18), code: '', bottom: []});
    }
    return pages;
  }
  if (mode === 'label') {
    let ordered = labels.slice();
    const rule = w.options.order_by;
    const get = label => {
      const p = partOf(label.part);
      const o = w.orders[label.orders[0]];
      if (rule.startsWith('order_')) return o?.created_at || label.created_at;
      if (rule.startsWith('number_')) return o?.number || '';
      if (rule.startsWith('buyer_')) return label.recipient;
      if (rule.startsWith('paid_')) return o?.paid_at || 0;
      if (rule.startsWith('sku_')) return p?.items[0]?.sku || '';
      return p?.items[0]?.name || '';
    };
    if (rule !== 'none') ordered.sort((a, b) => {
      const av = get(a), bv = get(b);
      const result = typeof av === 'number' ? av - bv : av.localeCompare(bv, undefined, {numeric: true});
      return result * (rule.endsWith('_new') || rule.endsWith('_down') ? -1 : 1);
    });
    const pages = [];
    if (batch && w.options.summary === 'first') pages.push(batchSummaryPage(batch));
    for (const label of ordered) {
      const part = partOf(label.part);
      const address = label.address || part?.address;
      const location = w.directory.locations[label.location];
      const order = w.orders[label.orders[0]];
      const opts = w.options;
      const messages = (label.messages || []).map(text =>
        text.replaceAll('[Order #]', order?.number || '').replaceAll('[Ship Date]', dateText(label.ship_date)).replaceAll('[Recipient Name]', label.recipient)
          .replaceAll('[Order Date]', dateText(order?.created_at)).replaceAll('[SKU #1]', part?.items[0]?.sku || '')
          .replaceAll('[Product #1]', part?.items[0]?.name || '').replaceAll('[Dimensions]', label.size.join(' × '))
          .replaceAll('[Weight]', label.ounces + ' oz').replaceAll('[Notes from Buyer]', part?.notes.from_buyer || '')
          .replaceAll('[Custom Field #1]', part?.notes.custom1 || '').replaceAll('[Buyer Name]', label.recipient)
      ).filter(Boolean);
      pages.push({
        heading: serviceName(label.service), subheading: (opts.branding ? nameOf(w.directory.stores, order?.store) + ' · ' : '') + Math.ceil(label.ounces / 16) + ' LB   1 OF 1',
        section: 'Ship To', code: label.tracking, lines: [label.recipient, address?.company, address?.street, address?.unit,
          [address?.city, address?.region, address?.postal].filter(Boolean).join(' ')].filter(Boolean),
        bottom: ['Ship Date: ' + dateText(label.ship_date), 'Ship From: ' + (location?.name || nt), ...messages],
        format: opts.format,
      });
      if (opts.packing_slip && part) pages.push(partDocument(part, 'packing'));
    }
    if (batch && w.options.summary === 'last') pages.push(batchSummaryPage(batch));
    return pages;
  }
  if (mode === 'summary' && batch) return [batchSummaryPage(batch)];
  if (mode === 'packing' || mode === 'pick' || mode === 'summary') {
    return unique([...parts, ...labels.map(label => partOf(label.part)).filter(Boolean)]).map(part => partDocument(part, mode));
  }
  return [];
}
function batchSummaryPage(batch) {
  const location = batch.labels.map(id => w.labels[id]?.location).filter(Boolean);
  return {heading: 'Batch Summary for Batch# ' + batch.name, subheading: '', section: '',
    lines: ['Batch Notes: ' + (batch.note || ''), 'Processed by: ' + nameOf(w.directory.staff, batch.processed_by),
      'Processed Date: ' + dateText(batch.processed_at), 'Ship Date: ' + dateText(batch.ship_date), 'Ship From: ' +
      (unique(location).length === 1 ? nameOf(w.directory.locations, location[0]) : 'Multiple locations'), '# Labels: ' + batch.labels.length],
    code: '', bottom: []};
}
function partDocument(part, kind) {
  return {heading: documentKinds[kind], subheading: partNumber(part), section: 'Recipient: ' + part.address.name,
    lines: [compactAddress(part.address), '', ...part.items.map(item => item.qty + ' × ' + item.name + ' · ' + item.sku)],
    code: '', bottom: [part.notes.gift || '', part.notes.to_buyer || ''].filter(Boolean)};
}

const CODE39 = {
  '0':'nnnwwnwnn','1':'wnnwnnnnw','2':'nnwwnnnnw','3':'wnwwnnnnn','4':'nnnwwnnnw','5':'wnnwwnnnn',
  '6':'nnwwwnnnn','7':'nnnwnnwnw','8':'wnnwnnwnn','9':'nnwwnnwnn',
  A:'wnnnnwnnw', B:'nnwnnwnnw', C:'wnwnnwnnn', D:'nnnnwwnnw', E:'wnnnwwnnn', F:'nnwnwwnnn',
  G:'nnnnnwwnw', H:'wnnnnwwnn', I:'nnwnnwwnn', J:'nnnnwwwnn', K:'wnnnnnnww', L:'nnwnnnnww',
  M:'wnwnnnnwn', N:'nnnnwnnww', O:'wnnnwnnwn', P:'nnwnwnnwn', Q:'nnnnnnwww', R:'wnnnnnwwn',
  S:'nnwnnnwwn', T:'nnnnwnwwn', U:'wwnnnnnnw', V:'nwwnnnnnw', W:'wwwnnnnnn', X:'nwnnwnnnw',
  Y:'wwnnwnnnn', Z:'nwwnwnnnn', '-':'nwnnnnwnw', '.':'wwnnnnwnn', ' ':'nwwnnnwnn', '*':'nwnnwnwnn',
};
function barcode(code) {
  const bars = [];
  let width = 0;
  for (const char of '*' + code.toUpperCase().replace(/[^0-9A-Z. -]/g, '') + '*') {
    [...CODE39[char]].forEach((stroke, index) => {
      const size = stroke === 'w' ? 3 : 1;
      if (index % 2 === 0) bars.push([width, size]);
      width += size;
    });
    width++;
  }
  return {width, bars};
}
function pageHtml(page, thumbnail = false) {
  if (!page) return '';
  if (thumbnail) return '<div class="paper miniature" aria-hidden="true"><i></i><i></i><i></i><i></i></div>';
  const code = page.code ? barcode(page.code) : null;
  return '<article class="paper' + (page.format === '4 x 6' || page.format === 'A6' ? ' thermal' : '') + '"><header><h3>' + esc(page.heading) + '</h3><div>' + esc(page.subheading) + '</div></header>' +
    (page.section ? '<h4>' + esc(page.section) + '</h4>' : '') + '<div class="paper-lines">' +
    page.lines.map(line => '<div>' + (line ? esc(line) : '<br>') + '</div>').join('') + '</div>' +
    (code ? '<div class="barcode" aria-hidden="true">' + code.bars.map(([at, size]) => '<i style="left:' + (100 * at / code.width) + '%;width:' + (100 * size / code.width) + '%"></i>').join('') +
      '</div><strong class="label-code">' + esc(page.code) + '</strong>' : '') + '<footer>' + page.bottom.map(line => '<div>' + esc(line) + '</div>').join('') + '</footer></article>';
}
function pdfBytes(pages) {
  const text = value => String(value).normalize('NFKD').replace(/[^ -~]/g, ' ').replace(/[\\()]/g, '\\$&');
  const objects = ['<< /Type /Catalog /Pages 2 0 R >>', '', '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'];
  const refs = [];
  for (const page of pages) {
    const dimensions = {'4 x 6': [288, 432], '8.5 x 11': [612, 792], A4: [595, 842], A6: [298, 420]};
    const [pageWidth, pageHeight] = dimensions[page.format] || dimensions['8.5 x 11'];
    const scale = pageWidth < 400 ? .62 : 1;
    const margin = Math.round(45 * scale);
    const barcodeWidth = pageWidth - margin * 2;
    const pageId = objects.length + 1;
    refs.push(pageId + ' 0 R');
    objects.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + pageWidth + ' ' + pageHeight + '] /Resources << /Font << /F1 3 0 R >> >> /Contents ' + (pageId + 1) + ' 0 R >>');
    let y = pageHeight - margin;
    let ops = '';
    const line = (label, font = 13) => { ops += 'BT /F1 ' + (font * scale).toFixed(1) + ' Tf ' + margin + ' ' + y + ' Td (' + text(label) + ') Tj ET\n'; y -= (font + 9) * scale; };
    line(page.heading, 23);
    if (page.subheading) line(page.subheading, 16);
    if (page.section) line(page.section, 16);
    for (const value of page.lines) line(value);
    if (page.code) {
      const code = barcode(page.code);
      y -= 58 * scale;
      for (const [x, width] of code.bars) ops += (margin + x * barcodeWidth / code.width).toFixed(2) + ' ' + y +
        ' ' + (width * barcodeWidth / code.width).toFixed(2) + ' ' + Math.round(43 * scale) + ' re f\n';
      y -= 22 * scale;
      line(page.code, 16);
    }
    for (const value of page.bottom) line(value);
    objects.push('<< /Length ' + ops.length + ' >>\nstream\n' + ops + 'endstream');
  }
  objects[1] = '<< /Type /Pages /Count ' + refs.length + ' /Kids [' + refs.join(' ') + '] >>';
  let result = '%PDF-1.4\n';
  const offsets = [0];
  objects.forEach((object, i) => {
    offsets.push(result.length);
    result += (i + 1) + ' 0 obj\n' + object + '\nendobj\n';
  });
  const index = result.length;
  result += 'xref\n0 ' + offsets.length + '\n0000000000 65535 f \n' +
    offsets.slice(1).map(offset => px(offset, 10) + ' 00000 n \n').join('') +
    'trailer\n<< /Size ' + offsets.length + ' /Root 1 0 R >>\nstartxref\n' + index + '\n%%EOF\n';
  return result;
}
function savePdf(data) {
  const url = URL.createObjectURL(new Blob([pdfBytes(documentPages(data))], {type: 'application/pdf'}));
  const download = document.createElement('a');
  download.href = url;
  download.download = 'Labelcrest-' + (data.manifest ? w.manifests[data.manifest].number : data.kind) + '.pdf';
  download.click();
  URL.revokeObjectURL(url);
}
dialogs.print = data => {
  const pages = documentPages(data);
  const labelCount = data.labels.length;
  const title = data.kind === 'label' ? labelCount + (labelCount === 1 ? ' Label' : ' Labels') :
    data.kind === 'sample' ? 'Sample Label' : documentKinds[data.kind];
  const page = pages[Math.min(pages.length - 1, data.page)];
  const tools = '<div class="viewer-tools">' + icon('☰', 'Toggle page thumbnails', 'preview-toggle', 'viewer-thumbnails') +
    '<span>Labelcrest</span><div class="viewer-page">' + icon('‹', 'Previous page', 'preview-page', 'preview-prev', {value: -1, disabled: data.page <= 0}) +
    '<span>' + (pages.length ? data.page + 1 : 0) + ' / ' + pages.length + '</span>' +
    icon('›', 'Next page', 'preview-page', 'preview-next', {value: 1, disabled: data.page + 1 >= pages.length}) + '</div>' +
    icon('−', 'Zoom out', 'preview-zoom', 'preview-out', {value: -15, disabled: data.zoom <= 70}) + '<span>' + data.zoom + '%</span>' +
    icon('+', 'Zoom in', 'preview-zoom', 'preview-in', {value: 15, disabled: data.zoom >= 130}) +
    (data.kind !== 'sample' ? icon('', 'Browser Print', 'print-browser', 'print-browser', {css: 'printer-icon', disabled: !pages.length}) : '') + '</div>';
  const viewer = '<div class="doc-viewer">' + tools + '<div class="viewer-main">' +
    (data.thumbnails && pages.length ? '<div class="thumbnails" data-scroll="thumbnails">' + pages.map((entry, i) =>
      btn(pageHtml(entry, true) + '<span>' + (i + 1) + '</span>', 'preview-slide', 'preview-slide-' + i, {value: i, css: data.page === i ? 'chosen' : '', raw: true})).join('') + '</div>' : '') +
    '<div class="paper-viewport" data-scroll="paper-viewport" style="--paper-zoom:' + data.zoom / 100 + '">' +
    (page ? pageHtml(page) : '<div class="empty-viewer">The carrier is still preparing this document.</div>') + '</div></div></div>';
  const settings = '<aside class="print-options"><h3>Print Options</h3><div><strong>Browser Print</strong><p>Use the preview toolbar to print, or download the document using the button below.</p>' +
    (data.kind !== 'sample' ? btn('Download', 'print-download', 'print-download', {disabled: !pages.length}) : '') + '</div>' +
    '<div><strong>Print through Labelcrest Connect</strong><div class="printer-placeholder">Select Printer…</div>' +
    '<p class="warn">Labelcrest Connect is offline.</p></div></aside>';
  const canVoid = data.kind === 'label' && data.labels.length === 1;
  return dialogFrame(data, 'Print Preview: ' + title, '<div class="print-layout">' + viewer + settings + '</div>',
    (canVoid ? btn('Void Label', 'void-one', 'preview-void', {value: data.labels[0]}) : '<span></span>') +
    '<div class="foot-actions">' + btn('Cancel', 'close-dialog', 'close-preview') +
    btn('Print through Labelcrest Connect', null, 'connect-print', {disabled: true}) + '</div>', 'print-dialog');
};

function openRates(part = null) {
  const configuration = part ? {
    part: part.id, location: part.location, postal: part.address.postal || '', country: 'US',
    pounds: Math.floor(part.ounces / 16), ounces: part.ounces % 16,
    length: part.size[0], width: part.size[1], height: part.size[2], package: part.package, confirmation: part.confirmation, insurance: (part.insurance / 100).toFixed(2),
  } : {part: null, location: 'river', postal: '', country: 'US', pounds: 1, ounces: 0, length: 10, width: 8, height: 5, package: '', confirmation: 'none'};
  show('rate-browser', {...configuration, rateView: 'Carriers', account: '', chosenService: '', quoted: !!part, residential: true, classFilter: ''});
}
function browserRates(data) {
  const result = [];
  const zone = [...data.postal.slice(0, 5)].filter(char => /\d/.test(char)).reduce((sum, char) => sum + Number(char), 0) % 5;
  const poundsEntered = Number(data.pounds);
  const ouncesEntered = Number(data.ounces);
  const weight = poundsEntered * 16 + ouncesEntered;
  const dimensions = [data.length, data.width, data.height].map(Number);
  if (!/^\d{5}(?:-\d{4})?$/.test(data.postal) || !Number.isInteger(poundsEntered) || poundsEntered < 0 ||
      !Number.isInteger(ouncesEntered) || ouncesEntered < 0 || ouncesEntered > 15 || !weight ||
      dimensions.some(value => !Number.isInteger(value) || value < 0 || value > 108)) return result;
  for (const [id, info] of entries(w.directory.services)) {
    if (data.account && data.rateView === 'Carriers' && data.account !== info.account) continue;
    if (data.classFilter && (data.classFilter === 'fast') !== (info.days <= 2)) continue;
    const pkg = data.package || info.packages[0];
    if (!info.packages.includes(pkg) || w.connections[info.account] === 'Inactive') continue;
    if (weight <= 0 || weight > info.max_oz) continue;
    if (['package', 'tube'].includes(pkg) && dimensions.some(value => !value)) continue;
    let pounds = Math.ceil(weight / 16);
    if (['aster', 'anchor', 'anchor_direct'].includes(info.account)) pounds = Math.max(pounds, Math.ceil(data.length * data.width * data.height / 139));
    const cents = info.base + pounds * info.per_lb + zone * 22 + (['signature', 'adult'].includes(data.confirmation) ? 395 : 0);
    result.push({id, info, cents, pkg});
  }
  result.sort((a, b) => a.cents - b.cents);
  if (data.rateView === 'All Rates' && result.length > 1) {
    const fastest = result.reduce((best, row) => row.cents + row.info.days * 165 < best.cents + best.info.days * 165 ? row : best);
    return [{...fastest, recommended: true}, ...result.filter(row => row.id !== fastest.id)];
  }
  return result;
}
dialogs['rate-browser'] = data => {
  const all = data.quoted ? browserRates({...data, account: ''}) : [];
  const accounts = entries(w.directory.accounts);
  const available = accounts.filter(([id]) => w.connections[id] !== 'Inactive').length;
  const rates = data.rateView === 'Carriers' ? all.filter(rate => rate.info.account === data.account) : all;
  const fieldNum = (id, value, label) => input('rate-' + id, value, {bind: 'rate', attrs: 'inputmode="numeric" maxlength="4" aria-label="' + label + '"'});
  const configure = '<div class="rate-fields" data-scroll="rate-fields"><h3>Configure Rates</h3><strong>Ship From</strong>' +
    '<div class="rate-origin-caption"><label>Postal Code</label>' +
    dropdown(nameOf(w.directory.locations, data.location), 'rate-location', 'rate-location', {css: 'link'}) + '</div>' +
    '<div class="readonly-input rate-origin-postal">' + esc(w.directory.locations[data.location]?.postal || nt) + '</div>' +
    '<strong>Ship To</strong>' + field('Country', '<div class="readonly-input">United States</div>') +
    field('Postal Code', input('rate-postal', data.postal, {bind: 'rate', attrs: 'maxlength="10"'}), {id: 'rate-postal', required: true}) +
    checkbox('rate-residential', 'Residential Address', data.residential, 'rate-residential') +
    '<strong>Shipment Information</strong>' + field('Weight (lb / oz)', '<div class="measure-pair">' +
      fieldNum('pounds', data.pounds, 'Pounds') + fieldNum('ounces', data.ounces, 'Ounces') + '</div>') +
    field('Package', optionButton('rate-package', nameOf(w.directory.packages, data.package, 'All Package Types'), 'rate-package')) +
    field('Size (in)', '<div class="measure-pair">' + ['length', 'width', 'height'].map(id => fieldNum(id, data[id], id)).join('') + '</div>') +
    field('Confirmation', optionButton('rate-confirmation', nameOf(w.directory.confirmations, data.confirmation), 'rate-confirmation')) +
    field('Service Class', optionButton('rate-class', data.classFilter === 'fast' ? 'Expedited' : data.classFilter ? 'Standard' : 'Show All', 'rate-class')) + '</div>';
  const carriers = data.rateView === 'Carriers' ? '<div class="rate-carriers" data-scroll="rate-carriers">' + accounts.map(([id, account]) => {
    const count = all.filter(rate => rate.info.account === id).length;
    return btn('<i class="carrier-dot" data-carrier="' + esc(account.carrier) + '"></i><span>' + esc(account.name) +
      '</span><b class="rate-count' + (count ? ' has-rates' : '') + '">' + count + '</b>', 'rate-account', 'rate-account-' + id,
      {value: id, css: 'rate-account' + (data.account === id ? ' chosen' : ''), raw: true});
  }).join('') + '</div>' : '';
  const ratesHeader = '<div class="line-heading rate-heading"><div><h3>Rates</h3><span>' + available + ' out of ' + accounts.length +
    ' carriers available</span></div><div><span>View By</span>' + dropdown(data.rateView, 'rate-view', 'rate-view') + '</div></div>';
  let rows = '<div class="empty"><strong>Rate Browsing Requires Shipment Details</strong>' +
    '<p>Enter your shipment details to view available services and estimated rates.</p></div>';
  if (data.quoted && all.length && !data.account && data.rateView === 'Carriers') {
    rows = '<div class="empty">Select a carrier to see available services and estimated rates.</div>';
  } else if (data.quoted && !rates.length && data.account) {
    rows = '<div class="empty">No services are available for this carrier and shipment configuration.</div>';
  } else if (rates.length) {
    rows = rates.map(rate => {
      const account = w.directory.accounts[rate.info.account];
      const summary = '<strong>' + esc(serviceName(rate.id)) + '</strong>' + (rate.recommended ? ' <em>Recommended</em>' : '');
      const packageName = esc(w.directory.packages[rate.pkg]);
      const delivery = rate.info.days + (rate.info.days === 1 ? ' day' : ' days');
      const detail = data.rateView === 'Carriers' ? summary + '<span>' + packageName + '</span><span>Est. Delivery ' + delivery + '</span>' :
        '<i class="carrier-dot" data-carrier="' + esc(account.carrier) + '"></i><div>' + summary +
        '<span>' + esc(account.name) + '</span></div><span>' + packageName + '</span><span>' + delivery + '</span>';
      return btn(detail + '<b class="rate-amount">' + money(rate.cents) + '</b>', 'rate-service', 'rate-service-' + rate.id,
        {value: rate.id, css: 'rate-row' + (data.chosenService === rate.id ? ' chosen' : ''), raw: true});
    }).join('');
  }
  const estimate = data.account && data.rateView === 'Carriers' ? '<div class="rate-estimate"><strong>' +
    esc(w.directory.accounts[data.account]?.name) + '</strong><span>Estimated Rates</span></div>' : '';
  const results = '<div class="rate-pane">' + ratesHeader + '<div class="rate-comparison">' + carriers +
    '<div class="rate-results ' + (data.rateView === 'All Rates' ? 'all-rates' : '') + '" data-scroll="rate-results">' + estimate + rows + '</div></div></div>';
  const actions = '<div class="rate-quote-action">' + btn('Browse Rates', 'rate-quote', 'rate-quote', {css: 'primary'}) + '</div>' +
    '<div class="foot-actions">' + btn('Configure Label →', 'rate-configure', 'rate-configure',
      {css: 'primary', disabled: !rates.some(rate => rate.id === data.chosenService)}) + '</div>';
  return dialogFrame(data, 'Rate Browser', '<div class="rate-layout">' + configure + results + '</div>', actions, 'rate-dialog');
};
for (const [key, attr, options] of [
  ['rate-view', 'rateView', () => [['Carriers', 'Carriers'], ['All Rates', 'All Rates']]],
  ['rate-location', 'location', () => optionsFrom(w.directory.locations)],
  ['rate-package', 'package', () => [['', 'All Package Types'], ...optionsFrom(w.directory.packages)]],
  ['rate-confirmation', 'confirmation', () => optionsFrom(w.directory.confirmations)],
  ['rate-class', 'classFilter', () => [['', 'Show All'], ['fast', 'Expedited'], ['standard', 'Standard']]],
]) {
  menus[key] = () => ({html: menuOptions(options(), key, current()[attr])});
  choices[key] = value => { current()[attr] = value; current().chosenService = ''; };
}

function ratedConfig(data) {
  const quote = browserRates({...data, rateView: 'All Rates', classFilter: ''}).find(row => row.id === data.chosenService);
  const number = value => Number.isInteger(Number(value)) ? Number(value) : -1;
  return {
    location: data.location, service: data.chosenService, package: quote?.pkg || data.package,
    ounces: number(data.pounds) * 16 + number(data.ounces),
    size: [number(data.length), number(data.width), number(data.height)], confirmation: data.confirmation,
    insurance: fromMoney(String(data.insurance || '0')),
  };
}
function openStandalone(data) {
  const address = Object.fromEntries(['name', 'company', 'street', 'unit', 'line3', 'city', 'region', 'postal', 'country', 'phone', 'email']
    .map(key => [key, key === 'postal' ? data.postal : key === 'country' ? 'US' : '']));
  const {ounces, size, insurance, ...choices} = ratedConfig(data);
  const measures = {
    lb: String(Math.floor(ounces / 16)), oz: String(ounces % 16),
    l: String(size[0]), w: String(size[1]), h: String(size[2]), insurance: (insurance / 100).toFixed(2),
  };
  show('standalone', {...choices, measures, address, addressSuggestion: null, date: null});
}
function standaloneRate(data) {
  const configuration = standaloneConfig(data);
  if (configuration.ounces <= 0 || configuration.insurance < 0 || configuration.insurance > 500000) return null;
  const draft = {...data, rateView: 'All Rates', classFilter: '', postal: data.address.postal,
    pounds: data.measures.lb, ounces: data.measures.oz, length: configuration.size[0], width: configuration.size[1], height: configuration.size[2]};
  const rate = browserRates(draft).find(row => row.id === data.service);
  if (!rate) return null;
  return rate.cents + Math.ceil(configuration.insurance / 10000) * 135;
}
function standaloneConfig(data) {
  const value = name => /^\d+$/.test(data.measures[name]) ? Number(data.measures[name]) : -1;
  const pounds = value('lb');
  const remainder = value('oz');
  const ounces = pounds >= 0 && remainder >= 0 && remainder <= 15 ? pounds * 16 + remainder : -1;
  return {location: data.location, service: data.service, package: data.package, ounces, size: ['l', 'w', 'h'].map(value),
    confirmation: data.confirmation, insurance: fromMoney(data.measures.insurance)};
}
function readyStandalone(data, amount) {
  return validAddress(data.address) && amount !== null;
}
const standaloneDateLabel = data => {
  const day = data.date || effectiveDate(data);
  return !data.date && day === w.clock.today ? 'Ship Today' : dateShort(day);
};
function standaloneForm(data) {
  const directory = w.directory;
  const info = [
    ['name', 'Name', true], ['company', 'Company'], ['country', 'Country', true], ['street', 'Address', true],
    ['unit', 'Address Line 2'], ['line3', 'Address Line 3'], ['city', 'City', true], ['region', 'State', true],
    ['postal', 'Zip Code', true], ['phone', 'Phone'], ['email', 'Email'],
  ];
  const amount = standaloneRate(data);
  const ready = readyStandalone(data, amount);
  const value = (name, limit = 4) => input('standalone-' + name, data.measures[name], {bind: 'standalone-config', attrs: 'inputmode="' +
    (name === 'insurance' ? 'decimal' : 'numeric') + '" maxlength="' + limit + '"'});
  const address = '<div class="standalone-address">' + checkbox('return-label', 'Create a Return Label', false, 'none', {disabled: true}) +
    info.map(([key, label, required]) => field(label, input('standalone-addr-' + key, data.address[key], {bind: 'standalone-address',
      attrs: 'maxlength="' + ({street: 40, region: 2, postal: 10}[key] || 120) + '"'}),
      {id: 'standalone-addr-' + key, required, css: ['name', 'street'].includes(key) ? 'span-two' : ''})).join('') +
    '<div class="span-two">' + link('Validate Address', 'standalone-validate', 'standalone-validate') +
    (data.addressSuggestion ? '<div class="info-line" id="standalone-suggestion"><strong>Suggested Address</strong>' + addressBlock(data.addressSuggestion) +
    btn('Use this Address', 'standalone-use-address', 'standalone-use-address') + '</div>' : '') + '</div></div>';
  const configuration = '<div class="standalone-config"><div class="line-heading"><h3>Configure Shipment</h3>' +
    dropdown(standaloneDateLabel(data), 'standalone-date-trigger', 'standalone-date', {css: 'link'}) + '</div>' +
    field('Ship From', optionButton('standalone-location', nameOf(directory.locations, data.location), 'standalone-location')) +
    field('Weight (lb / oz)', '<div class="measure-pair">' + value('lb') + value('oz') + '</div>') +
    field('Service', optionButton('standalone-service', serviceName(data.service), 'standalone-service')) +
    field('Package', optionButton('standalone-package', nameOf(directory.packages, data.package, 'Select Package'), 'standalone-package')) +
    field('Size (in)', '<div class="measure-pair">' + ['l', 'w', 'h'].map(key => value(key)).join('') + '</div>') +
    field('Confirmation', optionButton('standalone-confirmation', nameOf(directory.confirmations, data.confirmation), 'standalone-confirmation')) +
    field('Insurance', value('insurance', 9)) + '<div class="rate-footer"><div><div>Rate</div><strong id="standalone-rate" class="rate-money">' +
    money(amount) + '</strong><div class="muted">Delivery ' + (directory.services[data.service] ? directory.services[data.service].days + ' business days' : nt) +
    '</div></div>' + splitButton('Create + Print Label', 'standalone-buy', 'standalone-buy', 'standalone-buy-menu', !ready) + '</div>' +
    '<div class="standalone-options"><h3>Other Shipping Options</h3><span>Shipping Account</span><strong>' +
    esc(nameOf(directory.accounts, directory.services[data.service]?.account)) + '</strong></div></div>';
  const layout = '<div class="line-heading">' + link('‹ Back To Rates', 'close-dialog', 'back-to-rates') +
    '<span class="muted">Reminder this shipment will not be associated with an order.</span></div>' +
    '<div class="standalone-layout">' + address + configuration + '</div>';
  return dialogFrame(data, 'Rate Browser', layout, '', 'standalone-dialog');
}
dialogs.standalone = standaloneForm;
for (const fieldName of ['location', 'service', 'package', 'confirmation']) {
  const key = 'standalone-' + fieldName;
  menus[key] = () => {
    const data = current();
    const directory = w.directory;
    let options = optionsFrom(directory[{location: 'locations', service: 'services', package: 'packages', confirmation: 'confirmations'}[fieldName]]);
    if (fieldName === 'service') options = options.map(([id]) => [id, serviceName(id)]);
    if (fieldName === 'package') options = options.filter(([id]) => directory.services[data.service].packages.includes(id));
    return {html: menuOptions(options, key, data[fieldName]), css: fieldName === 'service' ? 'wide-menu' : ''};
  };
  choices[key] = value => {
    const data = current();
    data[fieldName] = value;
    if (fieldName === 'service' && !w.directory.services[value].packages.includes(data.package)) data.package = w.directory.services[value].packages[0];
  };
}
menus['standalone-date'] = () => calendarMenu('standalone-date', current().date || effectiveDate(current()), w.clock.today);
choices['standalone-date'] = value => { current().date = Number(value); };
menus['standalone-buy-menu'] = () => ({html: btn('Create Label', 'standalone-buy-only', 'standalone-buy-only', {css: 'menu-item'})});

function purchaseStandalone(data, print, funds = null) {
  const rate = standaloneRate(data);
  const account = w.directory.accounts[w.directory.services[data.service]?.account];
  const deficit = account?.prepaid ? Math.max(0, rate - w.balance) : 0;
  if (funds === null && deficit) {
    show('standalone-cost', {draft: data, print, deficit, rate, funds: (Math.max(deficit, 1000) / 100).toFixed(2)});
    return;
  }
  const prior = new Set(Object.keys(w.labels));
  const reviewed = current()?.name === 'standalone-cost';
  const command = {
    operation: 'buy_standalone_label',
    address: {...data.address}, configuration: standaloneConfig(data), date: data.date, print, funds: funds || 0,
  };
  send(command, () => {
    if (reviewed) ui.stack.pop();
    ui.stack.pop();
    ui.stack.pop();
    const label = values(w.labels).find(row => !prior.has(row.id) && !row.orders.length);
    if (print && label) showPrint({kind: 'label', labels: [label.id], parts: [], batch: null, manifest: null}, true);
  });
}
dialogs['standalone-cost'] = data => dialogFrame(data, 'Cost Review', '<div class="cost-body"><div class="cost-account"><h3>' +
  esc(nameOf(w.directory.accounts, w.directory.services[data.draft.service]?.account)) + '</h3><div class="cost-line"><span>' +
  esc(serviceName(data.draft.service)) + '</span><strong>' + money(data.rate) + '</strong></div><div class="cost-subtotal">Postage Cost Subtotal: ' +
  money(data.rate) + '</div></div><div class="add-funds"><div>Insufficient balance. Add funds to continue.<br>Minimum purchase ' +
  money(Math.max(1000, data.deficit)) + '</div>' + field('Add Funds', moneyField('standalone-funds', data.funds, 'standalone-funds'), {id: 'standalone-funds'}) +
  '</div></div>', footer('Continue', 'standalone-cost-submit', {id: 'standalone-cost-submit', disabled: fromMoney(data.funds) < Math.max(1000, data.deficit)}), 'cost-dialog');

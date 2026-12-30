'use strict';

const activityAt = (batch, key) => key === 'created' ? batch.created_at : key === 'processed' ? batch.processed_at : key === 'date' ? batch.ship_date :
  key === 'assigned' ? batch.assignee : key === 'quantity' ? batch.parts.length : batch[key];
function batchList() {
  const status = ui.view === 'Processed' ? ['Processed', 'Processing'] : [ui.view];
  const batches = values(w.batches).filter(batch => status.includes(batch.status) && filterMatch(batch, activityAt));
  const show = pager(sorted(batches, 'batches', activityAt, 'created'));
  const selected = [...ui.selected].map(id => w.batches[id]).filter(Boolean);
  const canChange = !!selected.length && selected.every(ownsBatch);
  const mark = show.rows.map(batch => batch.id).join(',');
  const head = '<thead><tr><th class="select-cell">' + checkbox('select-all', 'Select all batches', !!show.rows.length && show.rows.every(batch => ui.selected.has(batch.id)),
    'select-all', {value: mark, hiddenLabel: true}) + '</th>' + [
    ['name', 'Batch Name'], ['quantity', '# Shipments'], ['created', 'Created'], ['assigned', 'Assignee'], ['note', 'Note'], ['status', 'Status'],
  ].map(([key, label]) => '<th>' + btn(label + (ui.sort === key ? (ui.desc ? ' ▼' : ' ▲') : ''), 'sort', 'sort-batch-' + key, {value: key, css: 'heading-button'}) + '</th>').join('') + '</tr></thead>';
  const rows = show.rows.map(batch => '<tr class="' + (ui.selected.has(batch.id) ? 'selected' : '') + '"><td class="select-cell">' +
    checkbox('select-' + batch.id, 'Select ' + batch.name, ui.selected.has(batch.id), 'select-row', {value: batch.id, hiddenLabel: true}) + '</td><td>' +
    link(batch.name, 'open-batch', 'batch-' + batch.id, {value: batch.id}) + '</td>' + textCell(batch.parts.length, 'number') +
    textCell(dateShort(batch.created_at)) + textCell(nameOf(w.directory.staff, batch.assignee)) + textCell(batch.note) +
    '<td class="batch-progress">' + batchLineStatus(batch) + '</td></tr>').join('');
  const isOpen = ui.view === 'Open';
  const archived = ui.view === 'Archived';
  return gridTitle('Batches / ' + ui.view) + (archived ? '' : toolbar(
    (isOpen ? '' : dropdown('Print', 'batches-print', 'batches-print', {disabled: selected.length !== 1 || !canChange})) +
    btn('Assign Batch', 'assign-batch-open', 'assign-batch-open', {disabled: !selected.length}) +
    btn('Archive Batch', 'archive-batch-open', 'archive-batch-open', {disabled: !canChange}) +
    (isOpen ? btn('Cancel Batch', 'cancel-batch-list', 'cancel-batch-list', {disabled: !canChange}) : ''))) +
    filterBar(isOpen ? ['assigned', 'created'] : ['assigned', 'processed', 'date']) + '<div class="grid-scroll" data-scroll="batches-grid"><table class="grid batch-grid">' +
    '<colgroup><col class="selection-col"><col style="width:265px"><col style="width:170px"><col style="width:155px"><col style="width:180px"><col><col style="width:250px"></colgroup>' +
    head + '<tbody>' + rows + '</tbody></table>' + (rows ? '' : '<div class="empty">No batches match this view.</div>') + '</div>' + show.html;
}
function batchLineStatus(batch) {
  const errors = Object.keys(batch.errors).length;
  const total = batch.labels.length + errors + Object.keys(batch.jobs).length;
  if (batch.status === 'Opened' || batch.status === 'Open') return 'Open';
  if (batch.status === 'Processed' && !errors) return '<span class="valid">✓ Complete</span>';
  if (batch.status === 'Archived') return 'Archived';
  return '<div>' + batch.labels.length + '/' + total + (errors ? ', ' + errors + (errors === 1 ? ' issue' : ' issues') : ' · Processing') +
    '</div><div class="batch-bar" style="--done:' + (total ? batch.labels.length / total * 100 : 0) + '%"></div>';
}

function browseBatch(id) {
  const batch = w.batches[id];
  if (!batch) return;
  if (batch.status !== 'Open') {
    show('batch-status', {batch: id, errorsOpen: false});
    return;
  }
  ui.batchReturn = {tab: ui.tab, view: ui.view};
  ui.batch = id;
  ui.filters = {};
  resetGrid();
  render();
}
function prepareBatch(print = false) {
  const batch = w.batches[ui.batch];
  if (!batch) return;
  const explicit = activeParts();
  const parts = explicit.length ? explicit : batch.parts.map(partOf).filter(Boolean);
  openCost(parts, {mode: 'batch', batch: batch.id, print});
  const frame = current();
  if (frame?.mode === 'batch') frame.useAll = !explicit.length;
}
menus['process-menu'] = () => ({html: btn('Process + Print Labels', 'process-and-print', 'process-and-print', {css: 'menu-item'})});
menus['batches-print'] = () => ({html: btn('Labels', 'open-batch-print-grid', 'batch-grid-print-labels', {value: 'label', css: 'menu-item'}) +
  btn('Packing Slips', 'open-batch-print-grid', 'batch-grid-print-packing', {value: 'packing', css: 'menu-item'})});

dialogs['add-to-batch'] = data => {
  const batches = values(w.batches).filter(batch => batch.status === 'Open' && ownsBatch(batch));
  return dialogFrame(data, 'Add to Batch', '<div class="batch-pick-title">My Batches</div><div class="batch-pick-list" data-scroll="batch-picker">' +
    batches.map(batch => btn('<span>' + esc(batch.name) + '</span><strong class="rail-count">' + batch.parts.length + '</strong>',
      'pick-batch', 'pick-' + batch.id, {value: batch.id, raw: true, css: batch.id === data.batch ? 'chosen' : ''})).join('') + '</div>' +
    link('+ Create New Batch', 'new-batch-in-dialog', 'create-batch-dialog'), footer('Move to Batch', 'move-to-batch', {id: 'move-to-batch', disabled: !data.batch}), 'small-dialog');
};
for (const key of ['sidebar-batch', 'detail-batch-menu']) {
  menus[key] = () => {
    const parts = key === 'sidebar-batch' ? activeParts() : contextParts();
    return {html: btn('Add to Batch', 'add-to-batch', key + '-add', {css: 'menu-item', disabled: !parts.every(p => shippable(p) && editablePart(p))}) +
      btn('Create New Batch', 'create-batch', key + '-new', {css: 'menu-item'}) +
      (parts.length === 1 && parts[0].batch && w.batches[parts[0].batch] ? btn('View Batch', 'open-batch', key + '-view',
        {value: parts[0].batch, css: 'menu-item'}) : '')};
  };
}
dialogs['batch-note'] = data => dialogFrame(data, 'Batch Notes',
  field('Batch Notes', '<textarea id="batch-note-text" maxlength="2000" data-bind="batch-note" rows="4">' + esc(data.text) + '</textarea>', {id: 'batch-note-text'}),
  footer('Save', 'batch-note-save', {id: 'batch-note-save'}), 'small-dialog');
dialogs['batch-assignment'] = data => dialogFrame(data, 'Update Assignment',
  field('Assigned To', optionButton('batch-assignee', nameOf(w.directory.staff, data.assignee, '(Nobody)'), 'batch-assignee'), {id: 'batch-assignee'}),
  footer('Update Assignment', 'batch-assignment-save', {id: 'batch-assignment-save'}), 'small-dialog');
menus['batch-assignee'] = () => ({html: menuOptions(optionsFrom(w.directory.staff), 'batch-assignee', current().assignee)});
choices['batch-assignee'] = value => { current().assignee = value; };

function openBatchPrint(batch, kind) {
  showPrint({kind, batch: batch.id, labels: batch.labels, parts: kind === 'label' ? [] : batch.parts.filter(id => !!partOf(id)), manifest: null});
}
dialogs['batch-status'] = data => {
  const batch = w.batches[data.batch];
  const count = batch.labels.length;
  const pending = Object.keys(batch.jobs).length;
  const problems = entries(batch.errors);
  const total = count + pending + problems.length;
  const percent = total ? count / total * 100 : 0;
  const processing = batch.status === 'Processing';
  const archived = batch.status === 'Archived';
  const readOnly = archived || !ownsBatch(batch);
  const label = processing ? 'Processing' : batch.status;
  const locations = unique(batch.parts.map(id => partOf(id)?.location).filter(Boolean)).map(id => nameOf(w.directory.locations, id));
  const buttons = toolbar(btn('Print Labels', 'print-batch', 'batch-print-labels', {value: 'label', disabled: !count || readOnly, css: 'primary'}) +
    btn('Print Packing Slips', 'print-batch', 'batch-print-packing', {value: 'packing', disabled: readOnly}) +
    dropdown('Other Docs', 'batch-other-docs', 'batch-other-docs', {disabled: readOnly}) +
    btn('Archive Batch', 'archive-from-status', 'archive-from-status', {disabled: processing || readOnly}));
  const head = '<div class="batch-label-heading"><strong>Batch: <span>' + esc(batch.name) + '</span></strong>' +
    (data.siblings?.length > 1 ? dropdown('Batches', 'related-batches', 'related-batches') : '') + '</div>';
  const detail = '<div class="batch-summary"><div class="gauge-wrap"><div class="gauge" style="--pct:' + percent + '%"><div>' +
    '<strong>' + count + ' of ' + total + '</strong><span>Labels Created</span></div></div></div><dl><dt>Processed By</dt><dd>' +
    esc(nameOf(w.directory.staff, batch.processed_by)) + '</dd><dt>Processed Date</dt><dd>' + dateText(batch.processed_at) +
    '</dd><dt>Ship Date</dt><dd>' + dateText(batch.ship_date) + '</dd><dt>Ship From</dt><dd>' +
    esc(locations.length === 1 ? locations[0] : locations.length ? 'Multiple locations' : nt) + '</dd></dl></div>' +
    checkbox('mark-batch-printed', batch.printed ? 'Printed. Click to mark as not printed.' : 'Not yet printed. Click to mark as printed.',
      batch.printed, 'mark-batch-printed', {disabled: processing || readOnly});
  const details = problems.length ? '<div class="batch-problems">' + link((data.errorsOpen ? '⌄ ' : '› ') + problems.length + (problems.length === 1 ? ' Error' : ' Errors'),
    'batch-toggle-errors', 'batch-toggle-errors', {css: 'warn'}) +
    (data.errorsOpen ? btn('Retry All Failures', 'retry-batch', 'retry-batch', {disabled: processing || readOnly, css: 'primary'}) +
      '<table class="detail-table"><thead><tr><th>Order #</th><th>Problem</th></tr></thead><tbody>' + problems.map(([id, text]) =>
        '<tr><td>' + (partOf(id) ? link(partNumber(partOf(id)), 'order-detail', 'batch-error-' + id, {value: id}) : esc(id)) +
        '</td><td>▲ ' + esc(text) + '</td></tr>').join('') + '</tbody></table>' : '') + '</div>' : '';
  const note = '<div class="batch-note">Batch Notes: ' + (archived ? esc(batch.note || nt) : link(batch.note.length > 80 ? 'View note' : batch.note || 'Add a note', 'open-batch-note', 'batch-status-note', {value: batch.id})) + '</div>';
  return dialogFrame(data, 'Label Batch Status: ' + label, head + buttons + detail + note + details +
    '<div class="batch-status-message">' + (processing ? 'Creating labels. You can close this window and continue working.'
      : problems.length ? 'Your batch completed, but there were one or more errors.'
      : 'This batch has completed successfully. You can close this window at anytime.') +
    '<br><span>You can always find this and other batches in the Batch History page.</span></div>', '', 'batch-status-dialog');
};
menus['batch-other-docs'] = () => ({html: btn('Pick List', 'print-batch', 'batch-print-pick', {value: 'pick', css: 'menu-item'}) +
  btn('Batch Summary', 'print-batch', 'batch-print-summary', {value: 'summary', css: 'menu-item'})});
menus['related-batches'] = () => ({html: menuOptions((current().siblings || []).map(id => [id, nameOf(w.batches, id)]), 'related-batches', current().batch)});
choices['related-batches'] = value => { current().batch = value; current().errorsOpen = false; };

const manifestKey = label => (label.carrier === 'cross' ? 'postal' : label.account) + '|' + label.location;
const eodEligible = label => !label.manual && label.void_at === null && !label.manifest && label.tracking && !label.electronic &&
  ['post_ground', 'post_priority', 'post_express', 'post_media', 'post_east_ground', 'cross_standard', 'aster_ground', 'aster_home'].includes(label.service);
function eodGrid() {
  const closed = ui.section.eod === 'closed';
  const date = ui.date || w.clock.today;
  const labels = dispatchLabels().filter(label => label.ship_date === date && eodEligible(label));
  const bySite = new Map();
  for (const label of labels) {
    const key = manifestKey(label);
    if (!bySite.has(key)) bySite.set(key, []);
    bySite.get(key).push(label);
  }
  const groups = [...bySite].sort((a, b) => a[0].localeCompare(b[0]));
  const forms = values(w.manifests).filter(form => form.ship_date === date).sort((a, b) => b.created_at - a.created_at || b.id.localeCompare(a.id));
  const show = pager(forms);
  const selection = activeDispatch().filter(eodEligible);
  const selectedForms = [...ui.selected].map(id => w.manifests[id]).filter(Boolean);
  const openHtml = '<table class="grid eod-grid"><colgroup><col class="selection-col"><col style="width:320px"><col style="width:288px"><col>' +
    '<col style="width:200px"><col style="width:180px"></colgroup><thead><tr><th class="select-cell">' +
    checkbox('select-all', 'Select all open shipments', !!labels.length && labels.every(label => ui.selected.has(label.id)), 'select-all',
      {value: labels.map(l => l.id).join(','), hiddenLabel: true}) +
    '</th><th>Carrier</th><th>Shipping Account</th><th>Ship From</th><th>Ship Date</th><th>Open Shipments</th></tr></thead><tbody>' +
    groups.map(([key, group]) => {
      const [account, location] = key.split('|');
      const first = group[0];
      const ids = group.map(l => l.id);
      const groupId = safeId(key);
      const picked = ids.every(id => ui.selected.has(id));
      return '<tr class="' + (picked ? 'selected' : '') + '"><td class="select-cell"><span class="expander-space"></span>' +
        checkbox('eod-group-' + groupId, 'Select ' + nameOf(w.directory.accounts, account) + ' ' + nameOf(w.directory.locations, location), picked, 'select-all', {value: ids.join(','), hiddenLabel: true}) +
        '</td><td>' + link((ui.expanded.has(key) ? '⌄ ' : '› ') + nameOf(w.directory.carriers, w.directory.accounts[account]?.carrier),
          'expand-row', 'eod-expand-' + groupId, {value: key}) + '</td>' + textCell(nameOf(w.directory.accounts, account)) +
        textCell(nameOf(w.directory.locations, location)) + textCell(dateText(first.ship_date)) + textCell(group.length, 'big-count') + '</tr>' +
        (ui.expanded.has(key) ? group.map(label => '<tr class="expanded-row"><td class="select-cell">' +
          checkbox('select-' + label.id, 'Select shipment ' + label.number, ui.selected.has(label.id), 'select-row', {value: label.id, hiddenLabel: true}) +
          '</td><td>' + (w.labels[label.id] ? link(label.number, 'shipment-detail', 'eod-shipment-' + label.id, {value: label.id}) : esc(label.number)) + '</td>' +
          textCell(label.tracking) + textCell(label.recipient) + textCell(dateText(label.ship_date)) + '<td></td></tr>').join('') : '');
    }).join('') + '</tbody></table>' + (groups.length ? '' : '<div class="empty">There are no open shipments for this Ship Date.</div>');
  const closedHtml = '<table class="grid eod-grid"><colgroup><col class="selection-col"><col style="width:240px"><col style="width:310px">' +
    '<col><col style="width:150px"><col style="width:170px"><col style="width:180px"></colgroup><thead><tr><th></th><th>End Of Day Form</th><th>Carrier</th><th>Ship From</th>' +
    '<th>Ship Date</th><th>Shipments</th><th>Printed</th></tr></thead><tbody>' +
    show.rows.map(form => '<tr class="' + (ui.selected.has(form.id) ? 'selected' : '') + '"><td class="select-cell">' +
      checkbox('select-' + form.id, 'Select ' + form.number, ui.selected.has(form.id), 'select-row', {value: form.id, hiddenLabel: true}) + '</td><td>' +
      link(form.number, 'form-details', 'eod-form-' + form.id, {value: form.id}) + '</td>' +
      textCell(nameOf(w.directory.carriers, w.directory.accounts[form.account]?.carrier)) + textCell(nameOf(w.directory.locations, form.location)) +
      textCell(dateShort(form.ship_date)) + textCell(form.labels.length, 'big-count') + textCell(form.printed_at ? 'Printed' : nt) + '</tr>').join('') +
    '</tbody></table>' + (forms.length ? '' : '<div class="empty">There are no closed forms for this Ship Date.</div>');
  return gridTitle('End of Day') + toolbar(closed
    ? btn('Print Selected', 'print-selected-form', 'print-selected-form', {css: 'primary', disabled: selectedForms.length !== 1})
    : btn('Close Shipments', 'close-shipments-open', 'close-shipments-open', {css: 'primary', disabled: !selection.length || date !== w.clock.today})) +
    '<div class="view-tabs">' + btn('Open', 'eod-tab', 'eod-open', {value: 'open', css: closed ? '' : 'tab-active'}) +
    btn('Closed', 'eod-tab', 'eod-closed', {value: 'closed', css: closed ? 'tab-active' : ''}) + '</div>' +
    '<div class="filter-bar"><span class="filter-label">Ship Date:</span>' + dropdown(dateText(date), 'eod-date', 'eod-date', {css: 'filter'}) + '</div>' +
    '<div class="grid-scroll" data-scroll="eod-grid">' + (closed ? closedHtml : openHtml) + '</div>' +
    (closed ? show.html : '<div class="grid-footer"><span>' + labels.length + ' Open Shipments</span><span class="selected-count">' +
      (selection.length ? selection.length + ' Selected' : '') + '</span></div>');
}
menus['eod-date'] = () => calendarMenu('eod-date', ui.date || w.clock.today);
choices['eod-date'] = value => { ui.date = Number(value); resetGrid(); };
dialogs['form-details'] = data => {
  const form = w.manifests[data.manifest];
  return dialogFrame(data, 'End Of Day Form ' + form.number,
    '<div class="manifest-details"><dl><dt>Carrier</dt><dd>' + esc(nameOf(w.directory.accounts, form.account)) +
    '</dd><dt>Ship From</dt><dd>' + esc(nameOf(w.directory.locations, form.location)) + '</dd><dt>Ship Date</dt><dd>' +
    dateText(form.ship_date) + '</dd><dt>Closed</dt><dd>' + dateTime(form.created_at) + '</dd><dt>Printed</dt><dd>' +
    dateTime(form.printed_at) + '</dd><dt>Accepted</dt><dd>' + dateTime(form.accepted_at) + '</dd></dl></div>' +
    '<table class="detail-table"><thead><tr><th>Shipment #</th><th>Tracking #</th><th>Recipient</th><th>Status</th></tr></thead><tbody>' +
    form.labels.map(id => {
      const label = dispatchLabel(id);
      return '<tr><td>' + esc(label?.number || id.slice(1)) + '</td><td>' + esc(label?.tracking || nt) +
        '</td><td>' + esc(label?.recipient || nt) + '</td><td>' + esc(label?.status || nt) + '</td></tr>';
    }).join('') + '</tbody></table>', footer('Print', 'open-form-preview', {id: 'print-form-details', cancel: 'Done'}), 'manifest-dialog');
};

function standardPickups() {
  const pickAttr = (pickup, key) => key === 'ship_date' ? pickup.date : pickup[key];
  const rows = sorted(values(w.pickups), 'pickups', pickAttr, 'ship_date');
  const show = pager(rows, rows.length, 7);
  const selected = [...ui.selected].map(id => w.pickups[id]).filter(Boolean);
  return gridTitle('Standard Pickups') + toolbar(dropdown('Schedule a Pickup', 'schedule-a-pickup', 'schedule-a-pickup', {css: 'primary'}) +
    btn('Cancel Pickup', 'cancel-pickup-open', 'cancel-pickup-open', {disabled: selected.length !== 1 || selected[0].status !== 'Scheduled' || selected[0].locked})) +
    '<div class="grid-scroll" data-scroll="pickups"><table class="grid pickups-grid"><colgroup><col class="selection-col"><col style="width:205px">' +
    '<col style="width:270px"><col style="width:250px"><col style="width:143px"><col><col style="width:162px"><col style="width:100px"></colgroup>' +
    '<thead><tr><th></th><th>Confirmation #</th><th>Carrier / Service</th><th>Pickup Location</th><th>Pickup Date</th><th>Pickup Window</th><th>Status</th><th>Fee</th></tr></thead><tbody>' +
    show.rows.map(pickup => '<tr class="' + (ui.selected.has(pickup.id) ? 'selected' : '') + '"><td class="select-cell">' +
      checkbox('select-' + pickup.id, 'Select ' + pickup.confirmation, ui.selected.has(pickup.id), 'select-single-row', {value: pickup.id, hiddenLabel: true}) +
      '</td><td>' + link(pickup.confirmation, 'pickup-record', 'pickup-' + pickup.id, {value: pickup.id}) + '</td>' +
      textCell(pickup.service.includes(nameOf(w.directory.carriers, w.directory.accounts[pickup.account]?.carrier)) ? pickup.service : nameOf(w.directory.carriers, w.directory.accounts[pickup.account]?.carrier) + ' / ' + pickup.service) +
      textCell(nameOf(w.directory.locations, pickup.location)) + textCell(dateShort(pickup.date)) +
      textCell(timeText(pickup.ready) + ' – ' + timeText(pickup.close)) + textCell(pickup.status, 'pickup-status') + textCell(money(pickup.fee)) +
      '</tr>').join('') + '</tbody></table>' + (rows.length ? '' : '<div class="empty">No pickup requests.</div>') + '</div>' + show.html;
}
menus['schedule-a-pickup'] = () => ({html: entries(w.directory.pickup_services).map(([id]) => {
  const account = w.directory.accounts[id];
  return btn('<span class="carrier-dot" data-carrier="' + esc(account.carrier) + '"></span><div><strong>' +
    esc(account.name) + '</strong><span>' + esc(nameOf(w.directory.carriers, account.carrier)) + '</span></div>',
    'pickup-open', 'schedule-' + id, {value: id, css: 'menu-item pickup-account', raw: true});
}).join(''), css: 'wide-menu'});
function pickupDefault(account, location) {
  const carrier = w.directory.accounts[account].carrier;
  const next = nextWorkday(w.clock.today, carrier, location, true);
  return carrier === 'post' && (w.clock.now - w.clock.today) < 7200 && workingDay(w.clock.today, carrier, location, true) ? w.clock.today : next;
}
function bookingCounts(data) {
  const date = parseDate(data.date);
  const matching = dispatchLabels().filter(label => date && label.account === data.account && label.location === data.location && label.ship_date === date &&
    label.void_at === null && label.accepted_at === null && !label.manual && label.service !== 'post_media' &&
    (data.service !== 'Aster Ground' || ['aster_ground', 'aster_home'].includes(label.service)) &&
    (data.service !== 'Aster Express' || label.service === 'aster_express'));
  const carrier = w.directory.accounts[data.account].carrier;
  const closed = w.booking_closed.some(row => row.account === data.account && row.location === data.location && row.date === date) ||
    w.handoffs.some(row => row.carrier === carrier && row.location === data.location && row.date === date &&
      (!row.pickup || w.pickups[row.pickup]?.service === data.service));
  return {count: matching.length, ounces: matching.reduce((sum, label) => sum + label.ounces, 0), closed};
}
function openPickup(account) {
  const service = w.directory.pickup_services[account]?.[0];
  if (!service) return;
  const location = 'river';
  show('pickup-form', {account, service, location, contact: '', date: dateText(pickupDefault(account, location)), ready: 900, close: 1080});
}
function pickupForm(data) {
  const account = w.directory.accounts[data.account];
  const carrier = nameOf(w.directory.carriers, account.carrier);
  const location = w.directory.locations[data.location];
  const contact = w.contacts[data.contact];
  const count = bookingCounts(data);
  const date = parseDate(data.date);
  const fields = '<div class="pickup-fields">' +
    field('Pickup Service', optionButton('pickup-service', data.service, 'pickup-service'), {id: 'pickup-service'}) +
    field('Pickup Location', optionButton('pickup-location', location.name, 'pickup-location'), {id: 'pickup-location'}) +
    '<div class="form-info"><strong>Address</strong>' + addressBlock(location, false) + '<span>' + esc(location.phone) + '</span></div>' +
    field('Pickup Contact', '<div class="pickup-contact-picker">' + optionButton('pickup-contact', contact?.name || 'Select contact…', 'pickup-contact') +
    icon('⚙', 'Manage Pickup Contact', 'manage-contacts', 'pickup-contact-settings') + '</div>', {id: 'pickup-contact'}) +
    (contact ? '<div class="form-info contact-details"><div><strong>Name</strong> ' + esc(contact.name) + '</div><div><strong>Phone</strong> ' + esc(contact.phone) +
      '</div><div><strong>Email</strong> ' + esc(contact.email) + '</div></div>' : '') +
    field('Pickup Date', calendarField('pickup-date', 'pickup-date', data.date, {bind: 'pickup-date'}), {id: 'pickup-date'}) +
    field('Pickup Window', '<div class="pickup-hours">' + optionButton('pickup-ready', timeText(data.ready), 'pickup-ready') + '<span>To</span>' +
      optionButton('pickup-close', timeText(data.close), 'pickup-close') + '</div>') +
    '<div class="pickup-note"><strong>Only qualifying shipments with matching Ship and Pickup dates are counted above.</strong>' +
    '<p>Additional fees may apply. ' + (account.carrier === 'anchor' ? 'This pickup fee is $6.50.' : 'The charge is determined by the carrier.') + '</p></div></div>';
  const counts = '<aside class="pickup-stats"><h3>Open Shipments</h3><dl><dd id="pickup-count-shipments">' + count.count + '</dd><dt>Shipments</dt>' +
    '<dd id="pickup-count-packages">' + count.count + '</dd><dt>Packages</dt><dd id="pickup-count-weight">' +
    (count.ounces / 16).toFixed(count.ounces % 16 ? 1 : 0) + '</dd><dt>Pounds</dt></dl><div id="pickup-closed-message" class="warn"' +
    (count.closed ? '' : ' hidden') + '>Booking closed for this date.</div></aside>';
  return dialogFrame(data, 'Schedule ' + carrier + ' Pickup for “' + account.name + '”', '<div class="pickup-layout">' + fields + counts + '</div>',
    footer('Schedule Pickup', 'schedule-pickup', {id: 'schedule-pickup', disabled: !contact || !date || !count.count || count.closed || data.close - data.ready < 60,
      prefix: 'Submit before midnight for next business day pickup.'}), 'pickup-dialog');
}
dialogs['pickup-form'] = pickupForm;
menus['pickup-service'] = () => ({html: menuOptions(w.directory.pickup_services[current().account].map(service => [service, service]), 'pickup-service', current().service)});
choices['pickup-service'] = value => { current().service = value; };
menus['pickup-location'] = () => ({html: menuOptions(optionsFrom(w.directory.locations), 'pickup-location', current().location)});
choices['pickup-location'] = value => {
  const data = current();
  data.location = value;
  data.contact = '';
  data.date = dateText(pickupDefault(data.account, value));
};
menus['pickup-contact'] = () => ({html: menuOptions(values(w.contacts).filter(contact => contact.location === current().location).map(contact => [contact.id, contact.name]), 'pickup-contact', current().contact) +
  btn('Add new Shipment Contact', 'add-contact-open', 'add-contact-open', {css: 'menu-item'})});
choices['pickup-contact'] = value => { current().contact = value; };
menus['pickup-date'] = () => calendarMenu('pickup-date', parseDate(current().date) || w.clock.today, w.clock.today, w.clock.today + 14 * DAY);
choices['pickup-date'] = value => { current().date = dateText(Number(value)); };
for (const key of ['ready', 'close']) {
  menus['pickup-' + key] = () => ({html: menuOptions(quarterHours(key === 'ready' ? 480 : 540, key === 'ready' ? 1050 : 1200), 'pickup-' + key, current()[key]), css: 'time-menu'});
  choices['pickup-' + key] = value => { current()[key] = Number(value); };
}
dialogs.contacts = data => dialogFrame(data, 'Manage Pickup Contact',
  '<table class="detail-table contacts-table"><thead><tr><th>Name</th><th>Actions</th></tr></thead><tbody>' +
  values(w.contacts).filter(contact => contact.location === data.location).map(contact => '<tr><td>' + esc(contact.name) +
    '</td><td>' + link('Edit', 'edit-contact-open', 'edit-' + contact.id, {value: contact.id}) +
    link('Delete', 'delete-contact', 'delete-' + contact.id, {value: contact.id, css: 'warn'}) + '</td></tr>').join('') + '</tbody></table>' +
  link('Add new Pickup Contact', 'add-contact-open', 'add-contact-manager'),
  '<div class="foot-actions">' + btn('Done', 'close-dialog', 'contacts-done', {css: 'primary'}) + '</div>', 'contacts-dialog');
dialogs.contact = data => dialogFrame(data, 'Pickup Contact', '<p>The person a driver will contact with questions about the pickup location, or ask for when initiating a pickup.</p>' +
  '<div class="contact-form">' + [
    ['name', 'Full Name'], ['email', 'Email'], ['phone', 'Phone Number'], ['extension', 'Extension (optional)'],
  ].map(([key, label]) => field(label, input('contact-' + key, data.details[key], {bind: 'contact', attrs: 'maxlength="120"'}), {id: 'contact-' + key, required: key !== 'extension'})).join('') +
  field('Default Location Notes', '<textarea id="contact-notes" data-bind="contact" maxlength="500" rows="3">' + esc(data.details.notes) + '</textarea>', {id: 'contact-notes', css: 'span-two'}) +
  '</div>', footer('Save Contact', 'save-contact', {id: 'save-contact', disabled: !validContact(data.details)}), 'contact-dialog');
const validContact = contact => !!contact.name.trim() && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(contact.email) &&
  contact.phone.replace(/\D/g, '').length >= 10 && contact.phone.replace(/\D/g, '').length <= 15;
dialogs['pickup-record'] = data => {
  const pickup = w.pickups[data.pickup];
  return dialogFrame(data, 'Pickup ' + pickup.confirmation, '<dl class="pickup-record"><dt>Status</dt><dd>' + esc(pickup.status) +
    '</dd><dt>Pickup Date</dt><dd>' + dateText(pickup.date) + '</dd><dt>Pickup Window</dt><dd>' + timeText(pickup.ready) + ' – ' + timeText(pickup.close) +
    '</dd><dt>Pickup Location</dt><dd>' + esc(nameOf(w.directory.locations, pickup.location)) + '</dd><dt>Pickup Contact</dt><dd>' +
    esc(pickup.contact.name) + '</dd><dt>Fee</dt><dd>' + money(pickup.fee) +
    '</dd><dt>Change Cutoff</dt><dd>' + dateTime(pickup.change_until) + '</dd><dt>Packages Collected</dt><dd>' + pickup.labels.length + '</dd></dl>',
    pickup.status === 'Scheduled' && !pickup.locked ? footer('Cancel Pickup', 'cancel-pickup-from-record', {id: 'cancel-pickup-record', cancel: 'Done'}) : '', 'small-dialog');
};
const manualServices = [['express', 'Priority Mail Express'], ['priority', 'Priority Mail'], ['first', 'First Class Mail'], ['international', 'International'], ['other', 'Other']];
const manualDefault = () => ({counts: {}, pounds: '', ounces: '', place: 'Front door', instructions: '', first: '', last: ''});
function validManual(data) {
  return data.first.trim() && data.last.trim() && values(data.counts).some(value => Number(value) > 0) &&
    Number(data.pounds) * 16 + Number(data.ounces) > 0;
}
function manualPickups() {
  const data = ui.manual ||= manualDefault();
  const location = w.directory.locations[ui.location];
  const day = pickupDefault('postal', ui.location);
  const friendly = local(day).toLocaleDateString('en-US', {weekday: 'long', month: 'short', day: 'numeric', timeZone: 'UTC'});
  const small = (id, value) => input('manual-' + id, value, {bind: 'manual', attrs: 'inputmode="numeric" maxlength="3"'});
  return gridTitle('Postal Pickups') +
    '<div class="view-tabs manual-locations">' + optionsFrom(w.directory.locations).map(([id, name]) =>
      btn(name, 'manual-location', 'manual-location-' + id, {value: id, css: id === ui.location ? 'tab-active' : ''})).join('') + '</div>' +
    '<section class="manual-body" data-scroll="manual-body"><h2>Schedule Pickup for ' + esc(friendly) + '</h2><div class="manual-layout"><div><h3>Number of services</h3>' +
    manualServices.map(([key, label]) => field(label, small(key, data.counts[key] || ''), {id: 'manual-' + key, css: 'manual-line'})).join('') +
    '<h3>Pickup Address</h3>' + field('First Name', input('manual-first-name', data.first, {bind: 'manual', attrs: 'maxlength="60"'}), {id: 'manual-first-name'}) +
    field('Last Name', input('manual-last-name', data.last, {bind: 'manual', attrs: 'maxlength="60"'}), {id: 'manual-last-name'}) + addressBlock(location, false) + '</div>' +
    '<div><h3>Total Weight (Lbs) and Pickup Details</h3>' + field('Total weight', '<div class="measure-pair">' + small('pounds', data.pounds) +
    '<span>lb</span>' + small('ounces', data.ounces) + '<span>oz</span></div>') + field('Pickup location', optionButton('manual-place', data.place, 'manual-place')) +
    field('Special instructions', '<textarea id="manual-instructions" data-bind="manual" maxlength="500" rows="4">' + esc(data.instructions) + '</textarea>', {id: 'manual-instructions'}) +
    btn('Request pickup', 'request-manual', 'request-manual', {css: 'primary', disabled: !validManual(data)}) + '</div></div>' +
    '<div class="manual-note">Postal pickups are free if made part of your delivery. Submit this form before 2 a.m. Central for the next postal business day pickup.<br>' +
    '<strong>Confirm the packages meet the carrier’s pickup criteria.</strong></div></section>';
}
menus['manual-place'] = () => ({html: menuOptions(w.directory.pickup_places.map(label => [label, label]), 'manual-place', ui.manual.place)});
choices['manual-place'] = value => { ui.manual.place = value; };

const bulkConfigLabels = {location: 'Ship From', service: 'Service', package: 'Package', ounces: 'Weight', size: 'Size',
  confirmation: 'Confirmation', insurance: 'Insurance'};
function bulkConfigOptions(key) {
  const d = w.directory;
  if (key === 'service') return Object.keys(d.services).map(id => [id, serviceName(id)]);
  return optionsFrom(d[{location: 'locations', package: 'packages', confirmation: 'confirmations'}[key]]);
}
function bulkConfigValue(data) {
  if (data.field === 'ounces') return Number(data.pounds) * 16 + Number(data.ounces);
  if (data.field === 'size') return ['length', 'width', 'height'].map(key => Number(data[key]));
  if (data.field === 'insurance') return fromMoney(data.value);
  return data.value;
}
function validBulkConfig(data) {
  const value = bulkConfigValue(data);
  if (data.field === 'ounces') return Number.isInteger(value) && value > 0 && value <= 2400 && Number(data.ounces) <= 15;
  if (data.field === 'size') return value.every(n => Number.isInteger(n) && n >= 0 && n <= 108);
  if (data.field === 'insurance') return value >= 0 && value <= 500000;
  return !!value;
}
dialogs['bulk-config'] = data => {
  const fieldName = data.field;
  const title = bulkConfigLabels[fieldName];
  const number = (key, label) => input('bulk-config-' + key, data[key] || '', {bind: 'bulk-config', attrs: 'inputmode="numeric" maxlength="3" aria-label="' + esc(label) + '"'});
  const uiField = fieldName === 'ounces' ? field('Weight', '<div class="measure-pair">' +
    number('pounds', 'Pounds') + '<span>lb</span>' + number('ounces', 'Ounces') + '<span>oz</span></div>') :
    fieldName === 'size' ? field('Size (in)', '<div class="measure-pair">' + ['length', 'width', 'height'].map(key => number(key, key)).join('') + '</div>') :
    fieldName === 'insurance' ? field('Insurance', moneyField('bulk-config-value', data.value, 'bulk-config')) :
    field(title, optionButton('bulk-config-value', bulkConfigOptions(fieldName).find(([id]) => id === data.value)?.[1] || 'Select ' + title, 'bulk-config-value'));
  return dialogFrame(data, 'Bulk Update: ' + title, '<div class="info-line">This will apply to ' + data.parts.length +
    ' selected shipment' + (data.parts.length === 1 ? '' : 's') + '</div><div class="bulk-field-box">' + uiField + '</div>',
    footer('Update Selection', 'bulk-config-save', {id: 'bulk-config-save', disabled: !validBulkConfig(data)}), 'small-dialog');
};
menus['bulk-config-value'] = () => {
  const data = current();
  return {html: menuOptions(bulkConfigOptions(data.field), 'bulk-config-value', data.value), css: data.field === 'service' ? 'wide-menu' : ''};
};
choices['bulk-config-value'] = value => { current().value = value; };

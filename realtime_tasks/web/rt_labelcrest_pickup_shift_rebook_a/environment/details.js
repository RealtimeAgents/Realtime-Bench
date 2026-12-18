'use strict';

function detailPart() {
  const data = ui.stack.findLast(frame => frame.name === 'order');
  return data && w.parts[data.part];
}
const detailFrame = () => ui.stack.findLast(frame => frame.name === 'order');
function contextParts() {
  return detailPart() ? [detailPart()] : activeParts();
}
function configuration(part, side = false) {
  const d = w.directory;
  const prefix = side ? 'side-' : '';
  const ready = shippable(part) && editablePart(part);
  const editable = editablePart(part);
  const shipDate = effectiveDate(part);
  const fields = [
    field('Ship From', optionButton(prefix + 'config-location', nameOf(d.locations, part.location, 'Select Ship From'), prefix + 'config-location', {disabled: !editable}), {id: prefix + 'config-location'}),
    '<div class="field"><label for="' + prefix + 'config-weight_lb">Weight</label><div class="measure-pair">' +
      configNumeric('weight_lb', Math.floor(part.ounces / 16), 'lb', prefix, !editable) +
      configNumeric('weight_oz', part.ounces % 16, 'oz', prefix, !editable) + '</div></div>',
    field('Service', optionButton(prefix + 'config-service', part.service ? serviceName(part.service) : 'Select Service', prefix + 'config-service', {disabled: !editable}), {id: prefix + 'config-service'}),
    field('Package', optionButton(prefix + 'config-package', nameOf(d.packages, part.package, 'Select Package'), prefix + 'config-package', {disabled: !editable}), {id: prefix + 'config-package'}),
    '<div class="field"><label for="' + prefix + 'config-length">Size (in)</label><div class="measure-pair size-inputs">' +
      part.size.map((value, i) => configNumeric(['length', 'width', 'height'][i], value, ['L', 'W', 'H'][i], prefix, !editable)).join('') + '</div></div>',
    field('Confirmation', optionButton(prefix + 'config-confirmation', nameOf(d.confirmations, part.confirmation), prefix + 'config-confirmation', {disabled: !editable}), {id: prefix + 'config-confirmation'}),
    field('Insurance', configNumeric('insurance', (part.insurance / 100).toFixed(2), '$', prefix, !editable), {id: prefix + 'config-insurance'}),
  ];
  const rate = part.rate;
  const service = d.services[part.service];
  const delivery = service && rate !== null ? dateShort(shipDate + service.days * DAY) : nt;
  const footer = '<div class="rate-footer"><div class="rate-copy"><div>Rate</div><div class="rate-money">' +
    (rate === null ? '<span class="warn">▲ Rate Error</span>' : money(rate)) +
    '</div><div class="muted">Delivery <span data-delivery="' + esc(part.id) + '">' + esc(delivery) + '</span></div></div>' +
    (ready ? splitButton('Create + Print Label', 'detail-buy-print', prefix + 'detail-buy', prefix + 'detail-buy-menu') : '') + '</div>';
  return '<section class="configure' + (side ? ' side-configure' : '') + '"><div class="config-head"><h3>' + (side ? 'Shipping' : 'Configure Shipment') + '</h3>' +
    (editable ? dropdown('<Ship Date>', prefix + 'ship-date-trigger', prefix + 'ship-date-detail', {css: 'ship-date link',
      attrs: 'data-ship-date="' + esc(part.id) + '" aria-label="Ship Date"' }).replace('&lt;Ship Date&gt;', esc(shipDate === w.clock.today ? 'Ship Today' : dateShort(shipDate))) : '') + (editable ? dropdown(side ? 'Apply Preset' : 'Preset', prefix + 'preset-menu', prefix + 'preset-menu', {css: 'link'}) : '') + '</div>' +
    '<div class="configure-body" data-scroll="' + prefix + 'configure"><div class="requested"><div><strong>Requested</strong><span>' + esc(orderOf(part)?.requested || 'Not Specified') +
    '</span></div>' + (editable ? btn('Browse Rates', 'browse-rates', prefix + 'browse-rates', {value: part.id}) : '') + '</div>' + fields.join('') +
    (part.problem ? '<div class="rate-problem">' + esc(part.problem) + '</div>' : '') + '</div>' + (editable ? footer : '') + '</section>';
}

function configNumeric(key, value, unit, prefix, disabled) {
  return '<div class="measure-input">' + input(prefix + 'config-' + key, value, {
    attrs: 'inputmode="' + (key === 'insurance' ? 'decimal' : 'numeric') + '" maxlength="8" data-commit="config" data-field="' + key + '" data-scope="' + prefix +
      '" aria-label="' + esc({weight_lb: 'Pounds', weight_oz: 'Ounces', length: 'Length', width: 'Width', height: 'Height', insurance: 'Insurance amount'}[key]) +
      '"' + disable(disabled),
  }) + '<span>' + esc(unit) + '</span></div>';
}
function configPart(prefix) {
  return prefix ? activeParts()[0] : detailPart();
}
for (const prefix of ['', 'side-']) {
  for (const fieldName of ['location', 'service', 'package', 'confirmation']) {
    const key = prefix + 'config-' + fieldName;
    menus[key] = () => {
      const part = configPart(prefix);
      if (!part) return null;
      const catalog = w.directory;
      let list = [];
      if (fieldName === 'service') {
        list = entries(catalog.services).map(([id, info]) => [id, serviceName(id) + (['postal_east', 'anchor_direct'].includes(info.account) ? ' · ' + catalog.accounts[info.account].name.split('•').at(-1).trim() : '')]);
      } else if (fieldName === 'package' && catalog.services[part.service]) {
        list = catalog.services[part.service].packages.map(id => [id, catalog.packages[id]]);
      } else list = optionsFrom(catalog[{location: 'locations', package: 'packages', confirmation: 'confirmations'}[fieldName]]);
      if (fieldName !== 'confirmation') list.unshift(['', 'Select ' + {location: 'Ship From', service: 'Service', package: 'Package'}[fieldName]]);
      return {html: menuOptions(list, key, part[fieldName]), css: fieldName === 'service' ? 'wide-menu' : ''};
    };
    choices[key] = value => send({operation: 'configure', part: configPart(prefix).id, field: fieldName, value});
  }
  const presetKey = prefix + 'preset-menu';
  menus[presetKey] = () => ({html: menuOptions(optionsFrom(w.directory.presets), presetKey)});
  choices[presetKey] = value => send({operation: 'apply_preset', parts: [configPart(prefix).id], preset: value});
  const dateKey = prefix + 'ship-date-detail';
  menus[dateKey] = () => {
    const p = configPart(prefix);
    const max = ['post', 'cross'].includes(configCarrier(p)) ? w.clock.today + 7 * DAY : null;
    return {...calendarMenu(dateKey, effectiveDate(p), w.clock.today, max),
      html: monthGrid(dateKey, effectiveDate(p), w.clock.today, max) +
        (p.ship_date ? link('Use default Ship Date', 'clear-ship-date', prefix + 'clear-ship-date', {value: p.id}) : '')};
  };
  choices[dateKey] = value => send({operation: 'set_ship_date', part: configPart(prefix).id, date: Number(value)});
  menus[prefix + 'detail-buy-menu'] = () => ({html: btn('Create Label', 'detail-buy-only', prefix + 'detail-create-label', {css: 'menu-item', value: configPart(prefix)?.id})});
}

function shippingSidebar(parts) {
  const part = parts[0];
  const multi = parts.length > 1;
  const title = multi ? parts.length + ' Rows Selected' : partNumber(part);
  return '<aside class="shipping-sidebar"><div class="shipping-side-head">' +
    (multi ? '<strong>' + esc(title) + '</strong>' : link(title, 'order-detail', 'sidebar-order-' + part.id, {value: part.id})) +
    dropdown(multi ? 'Batch (Multiple)' : 'Batch', 'side-batch', 'sidebar-batch', {css: 'link'}) +
    dropdown('Print', 'side-print', 'sidebar-print', {css: 'link'}) + '</div>' +
    (multi ? multiSidebar(parts) : configuration(part, true) +
      '<div class="side-recipient"><div class="line-heading">' +
      link((ui.section.sidebarRecipient ? '⌄' : '›') + ' Recipient', 'sidebar-recipient-toggle', 'sidebar-recipient-toggle') +
      (ui.section.sidebarRecipient && editablePart(part) ? link('Edit', 'edit-address', 'side-edit-address', {value: part.id}) : '') + '</div>' +
      (ui.section.sidebarRecipient ? '<div class="side-recipient-address">' + addressBlock(part.address) +
      '<div class="muted">' + esc(part.address.validation || '') + '</div></div>' : '') + '</div>') + '</aside>';

}
function multiSidebar(parts) {
  const groups = new Map();
  for (const part of parts) {
    if (ui.section.itemGrouping === 'items') {
      for (const item of part.items) {
        const original = groups.get(item.sku);
        groups.set(item.sku, [{...item, qty: (original?.[0].qty || 0) + item.qty}]);
      }
    } else groups.set(partNumber(part), part.items);
  }
  return '<div class="sidebar-multi" data-scroll="sidebar-multi"><div class="rate-footer"><strong>Rate: $—</strong>' +
    splitButton('Create + Print Labels', 'buy-print', 'side-buy-many', 'buy') + '</div>' +
    '<div class="side-summary"><strong>Revalidate Addresses</strong><span>Multiple Addresses</span>' +
    (parts.every(openPart) ? link('Validate Address', 'validate-selection', 'validate-selection') : '') + '</div>' +
    '<div class="side-summary"><strong>Apply Preset</strong>' + dropdown('Presets', 'side-multi-presets', 'side-multi-presets') + '</div>' +
    '<div class="side-summary"><strong>Bulk Update</strong>' + dropdown('Options', 'side-bulk', 'bulk') + '</div>' +
    '<div class="side-summary"><strong>Items</strong>' + icon('⚙', 'Group items', 'dropdown', 'side-items-group', {key: 'items-group'}) + '</div>' +
    [...groups].map(([name, list]) => '<div class="side-items">' + (ui.section.itemGrouping === 'items' ? '' : '<strong>Items from Order #' + esc(name) + '</strong>') +
      list.map(item => '<div><span>' + esc(item.name) + '<small>SKU: ' + esc(item.sku) + '</small></span><strong>' + item.qty + '</strong></div>').join('') + '</div>').join('') + '</div>';
}
menus['side-multi-presets'] = () => ({html: menuOptions(optionsFrom(w.directory.presets), 'side-multi-presets')});
choices['side-multi-presets'] = value => send({operation: 'apply_preset', parts: activeParts().map(part => part.id), preset: value});
menus['items-group'] = () => ({html: menuOptions([['orders', 'Orders'], ['items', 'Items']], 'items-group', ui.section.itemGrouping || 'orders')});
choices['items-group'] = value => { ui.section.itemGrouping = value; };

function shipmentsRail(data, part) {
  const related = values(w.parts).filter(row => row.host === part.host && !['Combined', 'Removed'].includes(row.status))
    .sort((left, right) => left.created_at - right.created_at || left.id.localeCompare(right.id));
  return '<div class="details-rail"><div class="details-icons">' + icon('▤', 'Order Summary', 'detail-section', 'detail-summary-tab', {value: 'summary', css: data.section === 'summary' ? 'current' : ''}) +
    icon('▣', 'Shipments', 'detail-section', 'detail-shipment-tab', {value: 'shipments', css: data.section !== 'summary' ? 'current' : ''}) +
    '<span class="shipment-count">' + related.length + '</span></div><aside class="shipments-rail"><div class="shipments-rail-head"><strong>Shipments</strong>' +
    (['Awaiting Shipment', 'Shipped'].includes(part.status) ? icon('+', 'Create Shipment', 'new-shipment', 'new-shipment', {value: part.id}) : '') + '</div>' +
    related.map((row, i) => '<div class="shipment-rail-row">' +
      btn('Shipment ' + (i + 1), 'detail-switch-part', 'detail-part-' + row.id, {value: row.id, css: row.id === part.id ? 'active' : ''}) +
      (row.split_from && !row.items.length && row.status === 'Awaiting Shipment'
        ? icon('▧', 'Remove Shipment', 'remove-shipment-open', 'rail-remove-' + row.id, {value: row.id}) : '') + '</div>').join('') +
    '</aside></div>';
}
function summaryDetails(part) {
  const order = (detailFrame().summaryOrder && w.orders[detailFrame().summaryOrder]) || orderOf(part);
  return '<section class="details-card order-summary"><h3>Order Summary</h3><h4>Order Details</h4><p>The information listed summarizes the order sent from your ' +
    esc(nameOf(w.directory.stores, order.store)) + ' store.</p><dl><dt>Order #</dt><dd class="summary-number">' + esc(order.number) +
    '</dd><dt>Order Status</dt><dd>' + esc(order.status) + '</dd><dt>Order Date</dt><dd>' + dateTime(order.created_at) + '</dd><dt>Sold To</dt><dd>' + addressBlock(part.address) +
    '</dd><dt>Date Paid</dt><dd>' + dateShort(order.paid_at) + '</dd></dl></section>';
}
function notesPanel(data, part) {
  if (!data.notesOpen) return '<section class="details-card collapsed">' + link('› Notes　' + values(part.notes).filter(Boolean).length, 'detail-toggle', 'detail-notes', {value: 'notesOpen'}) + '</section>';
  const noteKeys = unique([...part.pins, ...Object.keys(w.directory.note_fields)]);
  return '<section class="details-card"><div class="line-heading">' + link('⌄ Notes　' + values(part.notes).filter(Boolean).length, 'detail-toggle', 'detail-notes', {value: 'notesOpen'}) + '</div>' +
    '<div class="notes-list">' + noteKeys.map(key => '<div class="note-row"><span>' + esc(w.directory.note_fields[key]) + '</span>' +
    '<span>' + esc(part.notes[key] || nt) + '</span>' + (openPart(part) ? link('Edit', 'note-open', 'note-' + key, {value: key}) : '') +
    (part.pins.includes(key) ? '<span class="valid" aria-label="Pinned">◆</span>' : '') + '</div>').join('') + '</div></section>';
}
function activityPanel(data, part) {
  const activity = [...part.activity].reverse();
  return '<section class="details-card' + (data.activityOpen ? '' : ' collapsed') + '"><div class="line-heading">' +
    link((data.activityOpen ? '⌄' : '›') + ' Shipment Activity', 'detail-toggle', 'detail-activity', {value: 'activityOpen'}) + '</div>' +
    (data.activityOpen ? '<div class="activity-list">' + activity.slice(0, data.moreActivity ? activity.length : 3).map(entry =>
      '<article><strong>◷ ' + dateTime(entry.at) + ' by ' + esc(entry.actor) + '</strong><div>' + esc(entry.text) + '</div></article>').join('') +
      (activity.length > 3 && !data.moreActivity ? link('Load more', 'detail-toggle', 'load-activity', {value: 'moreActivity'}) : '') + '</div>' : '') + '</section>';
}
function shipmentsItems(part) {
  const rows = part.items.map(item => '<tr><td><strong>' + esc(item.name) + '</strong><div class="muted">SKU: ' + esc(item.sku) + '</div>' +
    (item.order === part.host ? '' : '<div class="item-origin">*from Order # ' +
      link(w.orders[item.order]?.number || item.order, 'origin-summary', 'origin-' + item.id, {value: item.order}) + '</div>') + '</td>' +
    '<td>' + money(item.cents) + '</td><td class="big-count">' + item.qty + '</td><td>' + money(item.cents * item.qty) + '</td></tr>').join('');
  return '<section class="details-card shipment-items"><div class="line-heading"><h3>⌄ Shipment Items</h3><div>' +
    (editablePart(part) ? link('Edit', 'edit-items-open', 'edit-items-open', {value: part.id}) : '') +
    (part.status === 'Awaiting Shipment' && part.items.length ? link('Split Ship', 'split-open', 'detail-split', {value: part.id}) : '') +
    (part.origin ? link('Remove Shipment', 'remove-shipment-open', 'remove-shipment', {value: part.id}) : '') +
    '</div></div>' + (rows ? '<table class="detail-table"><thead><tr><th>Item Name</th><th>Unit Cost</th><th>Quantity</th><th>Total</th></tr></thead><tbody>' +
    rows + '</tbody></table>' : '<p class="muted">There are no items.</p>') + '</section>';
}
function dateItem(label, value, key, editable) {
  return '<div class="date-item"><strong>' + label + '</strong>' +
    (editable ? dropdown(value ? dateText(value) : 'Set Date', key, key, {css: 'link'}) : '<div>' + dateText(value) + '</div>') + '</div>';
}
function shipmentDetailsPanel(data, part) {
  const editable = editablePart(part);
  const amount = orderCell(part, 'total');
  const order = orderOf(part);
  return '<section class="details-card' + (data.detailsOpen ? '' : ' collapsed') + '"><div class="line-heading">' +
    link((data.detailsOpen ? '⌄' : '›') + ' Shipment Details', 'detail-toggle', 'shipment-details-toggle', {value: 'detailsOpen'}) + '</div>' +
    (data.detailsOpen ? '<div class="detail-metadata"><div><div class="line-heading"><strong>Ship To Address</strong>' +
      (editable ? link('Edit', 'edit-address', 'edit-address', {value: part.id}) : '') + '</div>' + addressBlock(part.address) +
      (part.address.phone ? '<div class="contact-line">' + esc(part.address.phone) + '</div>' : '') +
      (part.address.email ? '<div class="contact-line">' + esc(part.address.email) + '</div>' : '') +
      (editable && !/validated/i.test((part.address.validation || '').replace(/^Not /i, '')) ? link('Validate Address', 'validate-detail', 'validate-address') :
        '<div class="validation-text">' + esc(part.address.validation || '') + '</div>' + (editable && part.address.validation === 'Not Validated' ? link('Validate Address', 'validate-detail', 'validate-address') : '')) +
      (part.can_revert ? link('Revert', 'revert-address', 'revert-address') : '') +
      (editable ? checkbox('gift-check', 'This is a gift', part.gift, 'gift-check', {value: part.id}) : (part.gift ? '<div>This is a gift</div>' : '')) + '</div>' +
      '<div class="cost-summary"><strong>Cost Summary</strong><dl><dt>Product</dt><dd>' + money(amount) +
      '</dd><dt>Shipping</dt><dd>$0.00</dd><dt>Tax</dt><dd>$0.00</dd><dt>Total</dt><dd>' + money(amount) +
      '</dd><dt>Total Paid</dt><dd>' + money(order.paid_at ? amount : 0) + '</dd></dl><strong>Tax Information</strong><div>—</div></div>' +
      '<div class="detail-dates">' + dateItem('Ship By', part.ship_by, 'detail-ship-by', editable) +
      dateItem('Hold Until', part.hold_until, 'detail-hold-until', editable && part.status !== 'Awaiting Payment') +
      dateItem('Date Paid', order.paid_at, 'detail-date-paid', false) + '</div><div class="detail-assignment"><strong>Assigned To</strong>' +
      dropdown(nameOf(w.directory.staff, part.assignee, 'None'), 'detail-assign', 'detail-assign', {css: 'link'}) +
      '<strong>Batch</strong>' + (editable ? dropdown(nameOf(w.batches, part.batch, 'Add To Batch'), 'detail-batch-field', 'detail-batch-menu', {css: 'link'}) :
        '<div>' + esc(nameOf(w.batches, part.batch)) + '</div>') + '</div></div>' : '') + '</section>';
}
menus['detail-ship-by'] = () => {
  const part = detailPart();
  return {...calendarMenu('detail-ship-by', part.ship_by || w.clock.today),
    html: monthGrid('detail-ship-by', part.ship_by || w.clock.today) +
      (part.ship_by ? link('Clear Ship By Date', 'clear-ship-by', 'clear-ship-by') : '')};
};
choices['detail-ship-by'] = value => send({operation: 'set_ship_by', parts: [detailPart().id], date: Number(value), days: null});
menus['detail-hold-until'] = () => {
  const part = detailPart();
  return {...calendarMenu('detail-hold-until', part.hold_until || w.clock.today + DAY, w.clock.today + DAY),
    html: monthGrid('detail-hold-until', part.hold_until || w.clock.today + DAY, w.clock.today + DAY) +
      (part.status === 'On Hold' ? link('Remove Hold', 'release-detail', 'release-detail') : '')};
};
choices['detail-hold-until'] = value => send({operation: 'hold', parts: [detailPart().id], until: Number(value)});
menus['detail-assign'] = () => ({html: menuOptions([['', '(Nobody)'], ...optionsFrom(w.directory.staff)], 'detail-assign', detailPart()?.assignee)});
choices['detail-assign'] = value => send({operation: 'assign', parts: [detailPart().id], assignee: value});

function labelCard(part, label) {
  if (!label) return '';
  return '<article class="label-card"><div class="label-card-head"><span class="carrier-dot" data-carrier="' + esc(label.carrier) + '"></span><div><strong>' +
    esc(serviceName(label.service)) + '</strong><div class="tracking">' + esc(label.tracking || nt) + '</div></div>' +
    icon('•••', 'Label actions', 'dropdown', 'label-card-menu', {key: 'label-card-' + label.id}) + '</div><dl>' +
    '<div><dt>Ship Date</dt><dd>' + dateText(label.ship_date) + '</dd></div><div><dt>Delivery</dt><dd>' +
    (label.delivered_at ? dateShort(label.delivered_at) : nt) + '</dd></div><div><dt>Cost</dt><dd>' + money(label.cost) + '</dd></div></dl></article>';
}
menus.patternLabelCard = key => {
  const id = key.slice('label-card-'.length);
  const label = w.labels[id];
  if (!label) return null;
  return {html: btn('Print Label', 'print-label-one', 'card-print-label', {value: id, css: 'menu-item', disabled: label.manual}) +
    btn('Void Label', 'void-one', 'card-void-label', {value: id, css: 'menu-item', disabled: label.manual}) +
    (label.tracking ? btn('Copy Tracking Number', 'copy-tracking', 'copy-tracking', {value: label.tracking, css: 'menu-item'}) : '')};
};
function voidedCards(data, part) {
  const rows = part.voided.map(id => w.labels[id]).filter(Boolean);
  if (!rows.length) return '';
  return '<div class="voided-card">' + btn((data.voidedOpen ? '⌄' : '›') + ' Voided Shipments (' + rows.length + ')', 'detail-toggle', 'detail-voided', {value: 'voidedOpen'}) +
    (data.voidedOpen ? rows.map(label => '<p class="struck">' + esc(serviceName(label.service)) + '<br>' + esc(label.tracking || nt) + '</p>').join('') : '') + '</div>';
}
function orderDialog(data) {
  const part = w.parts[data.part];
  if (!part) return dialogFrame(data, 'Order Details', '<p>This shipment is no longer available.</p>');
  const order = orderOf(part);
  const label = labelOf(part);
  const details = shipmentsRail(data, part);
  const status = '<span class="status-pill" data-status="' + esc(part.status) + '">' + esc(part.status) + '</span>';
  const right = data.section !== 'summary' && openPart(part) ? configuration(part) : '';
  const center = data.section === 'summary' ? summaryDetails(part) : '<div class="details-toolbar">' + status +
    dropdown('Edit Tags', 'detail-tags', 'detail-tags', {css: 'link', disabled: part.status === 'Cancelled'}) +
    (part.status === 'On Hold' ? btn('Remove Hold', 'release-detail', 'remove-hold-detail', {css: 'primary', disabled: !editablePart(part)}) : '') +
    (part.status === 'Cancelled' ? btn('Restore', 'restore-detail', 'restore-detail', {css: 'primary'}) : '') +
    (part.status === 'Shipped' ? btn('Reship', 'new-shipment', 'reship-detail', {value: part.id, css: 'primary'}) : '') +
    dropdown('Shipment Actions', 'detail-actions', 'detail-actions') + '</div>' +
    (part.status === 'Cancelled' ? '<div class="cancelled-card"><strong>This shipment is Cancelled</strong><p>Click Restore to move this shipment into Awaiting Shipment.</p></div>' :
      labelCard(part, label) + shipmentDetailsPanel(data, part) + shipmentsItems(part) + notesPanel(data, part) + activityPanel(data, part) + voidedCards(data, part));
  const title = '<div class="detail-heading"><h2>' + esc(nameOf(w.directory.stores, order.store)) + ': Order # ' + esc(order.number) +
    '</h2><div class="right-tools">' + dropdown('Batch', 'detail-batch', 'detail-batch-menu', {disabled: !openPart(part)}) +
    dropdown('Print', 'detail-print', 'detail-print') + icon('×', 'Close Order Details', 'close-dialog', 'close-order') + '</div></div>';
  return '<section class="dialog detail-order" role="dialog" aria-modal="true" aria-label="Order Details">' + title +
    (data.error ? '<div class="form-error" role="alert">' + esc(data.error) + '</div>' : '') +
    '<div class="detail-layout' + (right ? ' has-config' : '') + '">' + details + '<div class="order-center" data-scroll="order-center">' + center + '</div>' + right + '</div></section>';
}
dialogs.order = orderDialog;
function openOrder(id) {
  show('order', {part: id, section: 'shipments', detailsOpen: true, notesOpen: false, activityOpen: false, moreActivity: false, voidedOpen: true});
}
menus['detail-actions'] = () => {
  const part = detailPart();
  const body = [
    btn('Print　›', 'submenu', 'shipment-print-submenu', {key: 'detail-print', css: 'menu-item'}),
    ...(shippable(part) ? [btn(part.status === 'On Hold' ? 'Remove Hold' : 'Hold', part.status === 'On Hold' ? 'release-detail' : 'hold-detail-open', 'shipment-hold-action', {css: 'menu-item'})] : []),
    ...(openPart(part) ? [btn('Cancel', 'cancel-detail', 'cancel-detail', {css: 'menu-item'})] : []),
    ...(part.status === 'Awaiting Shipment' && part.items.length ? [btn('Split Ship', 'split-open', 'shipment-split-action', {value: part.id, css: 'menu-item'})] : []),
    ...(part.status === 'Awaiting Payment' ? [btn('Mark as Paid', 'pay-detail', 'pay-detail', {css: 'menu-item'})] : []),
    ...(shippable(part) ? [btn('Mark As Shipped', 'mark-detail-open', 'mark-detail-open', {css: 'menu-item'})] : []),
  ];
  return {html: body.join('')};
};

function shipmentDialog(data) {
  const label = w.labels[data.label];
  if (!label) return dialogFrame(data, 'Shipment Details', '<p>This shipment is no longer available.</p>');
  const part = w.parts[label.part];
  const address = label.address || part?.address;
  const shipment = [
    ['Status', label.status], ['Tracking #', label.tracking || nt], ['Service', serviceName(label.service)],
    ['Ship Date', dateText(label.ship_date)], ['Ship From', nameOf(w.directory.locations, label.location)],
    ['Weight', Math.floor(label.ounces / 16) + ' lb ' + label.ounces % 16 + ' oz'], ['Size', label.size.join(' × ') + ' in'],
    ['Package', nameOf(w.directory.packages, label.package)], ['End Of Day Form', label.electronic ? 'Sent Electronically' : w.manifests[label.manifest]?.number || '—'], ['Confirmation', nameOf(w.directory.confirmations, label.confirmation)],
    ['Total Cost', money(label.cost)], ['Shipping Account', nameOf(w.directory.accounts, label.account)],
  ];
  return dialogFrame(data, 'Shipment #' + label.number, '<div class="ship-detail-actions"><span class="status-pill" data-status="' +
    esc(label.status) + '">' + esc(label.status) + '</span><div>' + dropdown('Print', 'shipment-detail-print', 'shipment-detail-print') +
    dropdown('Other Actions', 'shipment-detail-other', 'shipment-detail-other') + '</div></div><div class="print-indicators">' +
    '<span>Packing Slip<br><strong>' + (label.packing_printed_at ? 'Printed' : '—') + '</strong></span><span>Label<br><strong>' +
    (label.printed_at ? 'Printed' : '—') + '</strong></span><span>Notifications<br><strong>' + esc(label.notified || nt) + '</strong></span></div>' +
    '<div class="shipment-record"><div><dl><dt>Order Number</dt><dd>' + (part?.host && part.status !== 'Removed' ? link(partNumber(part), 'order-detail', 'shipment-order-link', {value: part.id}) : nt) +
    '</dd><dt>Ship By</dt><dd>' + dateText(part?.ship_by) + '</dd><dt>Service Requested</dt><dd>' + esc(part && orderOf(part)?.requested || nt) +
    '</dd><dt>Ship To</dt><dd>' + addressBlock(address) + '</dd></dl></div><div><h3>Shipment</h3><dl>' +
    shipment.map(([key, val]) => '<dt>' + esc(key) + '</dt><dd>' + esc(val) + '</dd>').join('') + '</dl></div></div>', '', 'shipment-dialog');
}
dialogs.shipment = shipmentDialog;
menus['shipment-detail-other'] = () => {
  const label = w.labels[current().label];
  return {html: [
    btn('Void Label', 'void-one', 'shipment-detail-void', {value: label.id, css: 'menu-item', disabled: label.manual || label.void_at !== null}),
    btn('Send Notification', 'shipment-notify-one', 'shipment-detail-notify', {value: label.id, css: 'menu-item', disabled: label.void_at !== null || !label.orders.length}),
    btn('Update Tracking', 'shipment-track-one', 'shipment-detail-track', {value: label.id, css: 'menu-item', disabled: !label.tracking || label.void_at !== null}),
  ].join('')};
};

dialogs.address = data => {
  const fields = [
    ['name', 'Full Name', true], ['company', 'Company (Optional)'], ['country', 'Country', true],
    ['street', 'Street Address', true], ['unit', 'Address Line 2'], ['line3', 'Address Line 3'],
    ['city', 'City', true], ['region', 'State', true], ['postal', 'Zip Code', true],
    ['phone', 'Phone (Optional)'], ['email', 'Email (Optional)'],
  ];
  const html = '<div class="shipto-title"><h3>Ship To</h3>' +
    checkbox('address-locked', 'Lock to prevent address updates from store', data.locked, 'address-lock') + '</div>' +
    '<div class="address-form">' + fields.map(([id, label, required]) => field(label,
      input('addr-' + id, data.address[id] || '', {bind: 'address', attrs: 'maxlength="' + (id === 'street' ? 40 : id === 'region' ? 2 : 120) + '"'}),
      {id: 'addr-' + id, required, css: ['street', 'email'].includes(id) ? 'span-two' : ''})).join('') + '</div>' +
    checkbox('address-all', 'Apply to all open shipments', data.all, 'address-all');
  return dialogFrame(data, 'Edit Ship To Address', html, footer('Save', 'address-save', {id: 'address-save', disabled: !validAddress(data.address)}), 'address-dialog');
};
function validAddress(a) {
  return ['name', 'street', 'city', 'region', 'postal', 'country'].every(key => a[key]?.trim()) &&
    /^[A-Za-z]{2}$/.test(a.region) && /^\d{5}(-\d{4})?$/.test(a.postal) && a.country === 'US' &&
    (!a.email || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(a.email));
}

dialogs.note = data => dialogFrame(data, w.directory.note_fields[data.field],
  field(w.directory.note_fields[data.field], '<textarea id="note-text" data-bind="note" maxlength="2000" rows="4">' + esc(data.text) + '</textarea>', {id: 'note-text'}) +
  checkbox('pin-note', 'Pin to top', data.pinned, 'pin-note'), footer('Save', 'save-note', {id: 'save-note'}), 'small-dialog');

dialogs.split = data => {
  const part = w.parts[data.part];
  const existing = values(w.parts).filter(candidate => candidate.host === part.host && candidate.status === 'Awaiting Shipment')
    .sort((a, b) => a.created_at - b.created_at || a.id.localeCompare(b.id));
  const options = existing.map((entry, i) => [entry.id, 'Shipment ' + (i + 1)]);
  options.push(['new', 'Shipment ' + (existing.length + 1) + ' (creates new)']);
  data.options = options;
  return dialogFrame(data, 'Split Ship', '<h3>Order Items</h3><table class="detail-table split-table"><thead><tr><th>Item Name</th><th>Quantity</th><th>Shipment</th><th>Status</th><th></th></tr></thead><tbody>' +
    part.items.map(item => {
      const draft = data.moves[item.id];
      const editing = data.editing === item.id;
      const amount = editing ? data.editQty : (draft?.qty || item.qty);
      const target = editing ? data.editTarget : (draft?.destination || part.id);
      const label = options.find(([id]) => id === target)?.[1] || nt;
      const key = 'split-target-' + item.id;
      return '<tr><td><strong>' + esc(item.name) + '</strong><div class="muted">SKU: ' + esc(item.sku) + '</div>' +
        (item.order !== part.host ? '<div>*from Order # ' + esc(w.orders[item.order]?.number) + '</div>' : '') + '</td><td>' +
        (editing ? input('split-qty', amount, {bind: 'split-qty', attrs: 'inputmode="numeric" aria-label="Quantity to split"'}) :
          '<span class="big-count">' + amount + '</span>') + '</td><td>' + optionButton('split-target-' + item.id, label, key) +
        '</td><td>' + esc(part.status) + '</td><td>' +
        (editing ? link('Cancel', 'split-cancel-edit', 'split-cancel-edit') + link('Apply', 'split-apply', 'split-apply') :
          item.qty > 1 ? link('Split', 'split-edit', 'split-edit-' + item.id, {value: item.id}) : '') + '</td></tr>';
    }).join('') + '</tbody></table>', footer('Save', 'split-save', {id: 'split-save', disabled: !Object.keys(data.moves).length || !!data.editing}), 'split-dialog');
};
menus.patternSplit = key => {
  const data = current();
  const item = key.slice('split-target-'.length);
  const part = partOf(data.part);
  return {html: menuOptions(data.options, key, (data.editing === item ? data.editTarget : data.moves[item]?.destination) || part.id)};
};
function splitChoice(key, value) {
  const data = current();
  const id = key.slice('split-target-'.length);
  const part = partOf(data.part);
  const item = part.items.find(row => row.id === id);
  if (data.editing === id) data.editTarget = value;
  else if (value === part.id) delete data.moves[id];
  else data.moves[id] = {item: id, qty: item.qty, destination: value};
}

dialogs.combine = data => {
  const parts = data.parts.map(partOf).filter(Boolean);
  return dialogFrame(data, 'Combine Shipments', '<div class="combine-cards">' + parts.map(part => {
    const selected = part.id === data.survivor;
    return '<article class="combine-card' + (selected ? ' chosen' : '') + '"><div class="combine-top">' +
      btn((selected ? '● ' : '○ ') + partNumber(part), 'choose-survivor', 'combine-' + part.id, {value: part.id, css: 'combine-radio', attrs: 'role="radio" aria-checked="' + selected + '"'}) +
      '<strong>' + (selected ? 'This will be the surviving shipment information' : orderCell(part, 'quantity') + ' items will be added to the combined shipment') +
      '</strong></div><div class="combine-address"><strong>Ship To</strong>' + addressBlock(part.address) + '</div>' +
      '<div class="combine-address"><strong>Internal Note</strong><span>' + esc(part.notes.internal || nt) + '</span></div></article>';
  }).join('') + '</div>', footer('Combine', 'combine-submit', {id: 'combine-submit', disabled: parts.length < 2,
    prefix: 'Total Item Qty ' + parts.reduce((sum, part) => sum + orderCell(part, 'quantity'), 0)}), 'combine-dialog');
};

function tagChip(tag) {
  return '<span class="tag-chip" style="--tag-color:' + esc(tag.color) + '">' + esc(tag.name) + '</span>';
}
dialogs['tag-manager'] = data => dialogFrame(data, 'Manage Tags',
  '<table class="detail-table tag-table"><thead><tr><th>Name</th><th>Actions</th></tr></thead><tbody>' +
  entries(w.directory.tags).map(([id, tag]) => '<tr><td>' + tagChip(tag) + '</td><td>' +
    link('Edit', 'tag-edit-open', 'tag-edit-' + id, {value: id}) +
    link('Delete', 'tag-delete-open', 'tag-delete-' + id, {value: id, css: 'warn'}) + '</td></tr>').join('') + '</tbody></table>',
  link('Add Tags', 'tag-add-open', 'tag-add-open') +
  '<div class="foot-actions">' + btn('Done', 'close-dialog', 'tags-done', {css: 'primary'}) + '</div>', 'tag-manager-dialog');
dialogs['tag-form'] = data => dialogFrame(data, data.tag ? 'Edit Tag' : 'Add Tags',
  '<div class="tag-form-fields">' + field('Tag Name', input('tag-name', data.text, {bind: 'tag-name', placeholder: 'Tag Name', attrs: 'maxlength="32"'}),
    {id: 'tag-name', required: true}) +
  field('Color', optionButton('tag-color', nameOf(w.directory.tag_colors, data.color, 'Select a color'), 'tag-color'), {id: 'tag-color', required: true}) + '</div>',
  footer(data.tag ? 'Save' : 'Add New Tag', 'tag-save', {id: 'tag-save', disabled: !data.text.trim() || !data.color}), 'small-dialog');
menus['tag-color'] = () => ({html: entries(w.directory.tag_colors).map(([id, color]) =>
  btn(tagChip(color), 'choose', 'opt-tag-color-' + id, {raw: true, css: 'menu-item', value: id, key: 'tag-color'})).join('')});
choices['tag-color'] = value => { current().color = value; };

const emptyItem = () => ({id: null, sku: '', name: '', qty: '1', price: '0.00'});
function itemPayload(lines) {
  return lines.map(item => ({id: item.id, sku: item.sku, name: item.name, qty: Number(item.qty), cents: fromMoney(item.price)}));
}
function validEditor(data) {
  if (data.name === 'new-order' && (!validAddress(data.address) || !data.lines.length)) return false;
  return itemPayload(data.lines).every(item =>
    item.name.trim() && Number.isInteger(item.qty) && item.qty >= 1 && item.qty <= 999 && item.cents >= 0 && item.cents <= 1000000);
}
function itemFields(data) {
  return '<table class="detail-table edit-items-table"><thead><tr><th>SKU</th><th>Item Name</th><th>Quantity</th><th>Price</th><th></th></tr></thead><tbody>' +
    (data.locked || []).map(item => '<tr class="muted"><td>' + esc(item.sku || nt) + '</td><td>' + esc(item.name) +
      '</td><td>' + item.qty + '</td><td>' + money(item.cents) + '</td><td></td></tr>').join('') +
    data.lines.map((item, index) => {
      const last = icon('×', 'Remove Item', 'remove-editor-item', 'remove-editor-item-' + index, {value: index});
      return '<tr>' + [
        ['sku', 'SKU', 40], ['name', 'Item Name', 80], ['qty', 'Quantity', 3], ['price', 'Price', 10],
      ].map(([key, name, limit]) => '<td>' + input('editor-' + key + '-' + index, item[key], {placeholder: name, bind: 'item-editor',
        attrs: 'maxlength="' + limit + '" data-row-index="' + index + '" data-item-field="' + key + '" aria-label="' + esc(name) + '"'}) + '</td>').join('') +
      '<td>' + last + '</td></tr>';
    }).join('') + '</tbody></table>' + link('+ Add Items', 'add-editor-item', 'add-editor-item', {disabled: data.lines.length >= 20});
}
dialogs['edit-items'] = data => dialogFrame(data, 'Add / Edit Items',
  '<div class="info-line">Additional items will not be reflected in any updates made to the marketplace.</div>' +
  itemFields(data), footer('Save', 'save-editor', {id: 'save-editor', disabled: !validEditor(data)}), 'edit-items-dialog');

function newOrderDialog(data) {
  const fields = [
    ['name', 'Full Name', true], ['company', 'Company'], ['country', 'Country', true], ['street', 'Street Address', true],
    ['unit', 'Address Line 2'], ['line3', 'Address Line 3'], ['city', 'City', true], ['region', 'State', true],
    ['postal', 'Zip Code', true], ['phone', 'Phone'], ['email', 'Email'],
  ];
  return dialogFrame(data, 'New Order',
    '<div class="line-heading"><h3>Ship To</h3><span>Manual Orders</span></div><div class="address-form new-order-address">' +
    fields.map(([id, label, required]) => field(label, input('new-order-' + id, data.address[id] || '',
      {bind: 'new-order', attrs: 'maxlength="' + ({street: 40, region: 2, postal: 10}[id] || 120) + '"'}), {id: 'new-order-' + id, required})).join('') + '</div>' +
    checkbox('new-order-paid', 'Order is paid', data.paid, 'new-order-paid') +
    '<h3 class="items-editor-title">Order Items</h3>' + itemFields(data), footer('Save', 'save-editor', {id: 'save-editor', disabled: !validEditor(data)}),
    'new-order-dialog');
}
dialogs['new-order'] = newOrderDialog;

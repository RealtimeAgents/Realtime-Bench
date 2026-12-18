'use strict';

const markup = new Map();
let previousVersion = null;
let previousDay = null;

function mount(id, html) {
  if (markup.get(id) === html) return;
  const node = $(id);
  const focus = node.contains(document.activeElement) ? document.activeElement : null;
  const caretPosition = focus && typeof focus.selectionStart === 'number' ? [focus.selectionStart, focus.selectionEnd] : null;
  const scrolls = new Map([...node.querySelectorAll('[data-scroll]')].map(view => [view.dataset.scroll, view.scrollTop]));
  node.innerHTML = html;
  markup.set(id, html);
  for (const scroll of node.querySelectorAll('[data-scroll]')) {
    scroll.scrollTop = scrolls.get(scroll.dataset.scroll) || 0;
  }
  if (focus?.id && !/^(BUTTON|A)$/.test(focus.tagName)) {
    const replacement = $(focus.id);
    if (replacement && !replacement.disabled) {
      replacement.focus({preventScroll: true});
      if (caretPosition && replacement.setSelectionRange) replacement.setSelectionRange(...caretPosition);
    }
  }
}
function renderWorkspace() {
  if (ui.tab === 'settings') return ui.view === 'Printing Setup' ? printingSetup() :
    '<div class="workspace-head"><h1>Settings</h1></div>';
  if (ui.batch && w.batches[ui.batch]) return orderGrid();
  if (ui.tab === 'orders') return ['Order Alerts', 'Combine Shipments'].includes(ui.view) ? alertsGrid() : orderGrid();
  if (ui.view === 'End of Day') return eodGrid();
  if (ui.view === 'Standard Pickups') return standardPickups();
  if (ui.view === 'Manual Postal Pickups') return manualPickups();
  if (['Open', 'Processed', 'Archived'].includes(ui.view)) return batchList();
  return shipmentGrid();
}
function render() {
  if (!w) return;
  mount('topbar', topbar());
  mount('navigation', rails());
  mount('workspace', renderWorkspace());
  const overlays = ui.stack.map((frame, index) => {
    const content = dialogs[frame.name]?.(frame) || '';
    return '<div class="layer" data-layer="' + index + '"' + (index === ui.stack.length - 1 ? '' : ' inert') + '>' + content + '</div>';
  }).join('');
  mount('overlays', overlays);
  modalInert();
  const announcement = $('announcement');
  announcement.hidden = !w.announcement || over;
  announcement.textContent = w.announcement?.text || '';
  $('feedback').hidden = !ui.feedback || !!ui.stack.length || over;
  $('feedback').textContent = ui.feedback;
  renderMenu();
  renderClock();
}
function renderClock() {
  if (!w) return;
  const time = $('account-clock');
  if (time) time.innerHTML = '<span>' + dateShort(w.clock.today) + '</span><strong>' + timestamp(w.clock.now, true) + '</strong>';
  for (const cell of document.querySelectorAll('[data-age]')) {
    const value = w.clock.ages[cell.dataset.age];
    if (value == null) continue;
    const text = ageText(value);
    if (text !== cell.textContent) cell.textContent = text;
    cell.dataset.band = value < 3600 ? 'minute' : value < 86400 ? 'hour' : 'day';
  }
  for (const trigger of document.querySelectorAll('[data-ship-date]')) {
    const part = partOf(trigger.dataset.shipDate);
    if (!part) continue;
    const date = effectiveDate(part);
    const label = date === w.clock.today ? 'Ship Today' : dateShort(date);
    if (trigger.firstChild.nodeValue !== label) trigger.firstChild.nodeValue = label;
  }
  const cost = current();
  if (cost?.name === 'cost' && !cost.dateTouched && $('cost-date')) {
    const part = partOf(cost.parts[0]);
    if (part) $('cost-date').value = dateText(effectiveDate(part));
  }
  if (cost?.name === 'standalone' && $('standalone-date-trigger')) {
    $('standalone-date-trigger').firstChild.nodeValue = standaloneDateLabel(cost);
  }
  for (const delivery of document.querySelectorAll('[data-delivery]')) {
    const part = partOf(delivery.dataset.delivery);
    const service = w.directory.services[part?.service];
    if (part && service && part.rate !== null) delivery.textContent = dateShort(effectiveDate(part) + service.days * DAY);
  }
}
// The server's refusals that name an inactive carrier account. They are out of date once it is active again.
const ACCOUNT_ERRORS = ['Unable to create shipment. Inactive customer account.', 'The carrier account is inactive.',
  'The carrier account is currently unavailable.', 'The carrier could not authorize the void request.'];
function clearAccountErrors(before) {
  if (!before || !Object.keys(w.connections).some(id => before[id] === 'Inactive' && w.connections[id] === 'Active')) return;
  for (const frame of ui.stack) if (ACCOUNT_ERRORS.includes(frame.error)) frame.error = '';
  if (ACCOUNT_ERRORS.includes(ui.feedback)) feedback('');
}
function stateChanged(state) {
  const before = w?.connections;
  w = state.world;
  clearAccountErrors(before);
  over = state.phase !== 'active' || state.can_act === false;
  $('session-ended').hidden = !over;
  $('session-ended').textContent = state.phase === 'resolved' ? 'Session complete' : 'Session over. The shipping desk is read-only.';
  if (over) {
    runtime?.stop();
    ui.stack.length = 0;
    closeMenu();
  }
  const version = state.version;
  if (version !== previousVersion || w.clock.today !== previousDay || over !== ($('desktop').dataset.over === 'true')) {
    previousVersion = version;
    previousDay = w.clock.today;
    $('desktop').dataset.over = String(over);
    const batchErrors = current();
    if (batchErrors?.name === 'batch-errors' && !batchErrors.editing && batchErrors.parts.length &&
        batchErrors.parts.every(id => w.parts[id] && !w.parts[id].problem && shippable(w.parts[id]))) {
      ui.stack.pop();
      openCost(batchErrors.parts.map(partOf), batchErrors);
      if (current()?.mode === 'batch') current().useAll = batchErrors.useAll;
    }
    const summary = current();
    if (summary?.name === 'batch-status' && summary.printRequested && w.batches[summary.batch]?.status === 'Processed') {
      summary.printRequested = false;
      if (w.batches[summary.batch].labels.length) openBatchPrint(w.batches[summary.batch], 'label');
    }
    render();
  } else renderClock();
}
function findMenu(key) {
  if (menus[key]) return menus[key]();
  if (key.startsWith('label-card-')) return menus.patternLabelCard(key);
  if (key.startsWith('split-target-')) return menus.patternSplit(key);
  if (key.startsWith('grid-note-')) {
    const [, part, field] = /^grid-note-(.+)-(\w+)$/.exec(key);
    const row = partOf(part);
    return {html: '<div class="menu-title">' + esc(w.directory.note_fields[field]) + '</div><p class="note-pop-text">' +
      esc(row.notes[field]) + '</p>' + (openPart(row) ? link('Edit', 'grid-note-edit', 'grid-note-edit', {value: field, key: part}) : '')};
  }
  return null;
}
function renderMenu() {
  const old = $('popup-menu');
  if (!ui.menu || over) { old?.remove(); return; }
  const anchor = $(ui.menu.anchor);
  if (!anchor?.isConnected || anchor.closest('[inert]')) { closeMenu(); return; }
  const definition = findMenu(ui.menu.key);
  if (!definition) { closeMenu(); return; }
  const rect = anchor.getBoundingClientRect();
  if (rect.bottom < 0 || rect.top > innerHeight) { closeMenu(); return; }
  const menu = old || document.createElement('div');
  menu.id = 'popup-menu';
  menu.className = 'popup-menu ' + (definition.css || '');
  menu.setAttribute('role', 'menu');
  if (menu.dataset.html !== definition.html) {
    menu.innerHTML = definition.html;
    menu.dataset.html = definition.html;
  }
  if (!old) {
    const holder = current() ? document.querySelector('.layer:last-child > .dialog') : document.body;
    holder.prepend(menu);
  }
  const margin = 12;
  const width = menu.offsetWidth;
  const height = menu.offsetHeight;
  let left = Math.min(rect.left, innerWidth - width - margin);
  left = Math.max(margin, left);
  let top = rect.bottom + 4;
  if (top + height > innerHeight - margin) {
    const up = rect.top - height - 4;
    top = up > margin ? up : Math.min(innerHeight - height - margin, Math.max(margin, top));
  }
  menu.style.left = left + 'px';
  menu.style.top = top + 'px';
  if (ui.menu.key.includes('time') || ['pickup-ready', 'pickup-close'].includes(ui.menu.key)) {
    if (!ui.menu.scrolled) {
      const selected = menu.querySelector('.chosen');
      if (selected && menu.scrollHeight > menu.clientHeight) menu.scrollTop = Math.max(0, selected.offsetTop - 84);
      ui.menu.scrolled = true;
    }
  }
}
function confirm(command, {title, body, button = 'Continue', danger = false, after = null, id = 'confirm-operation'} = {}) {
  show('confirm', {command, title, body, button, danger, after, id});
}
dialogs.confirm = data => dialogFrame(data, data.title, data.body, footer(data.button, 'confirm-submit',
  {danger: data.danger, id: data.id}), 'confirm-dialog');
dialogs.message = data => dialogFrame(data, data.title, '<p>' + esc(data.text) + '</p>',
  '<div class="foot-actions">' + btn('Done', 'close-dialog', 'message-done', {css: 'primary'}) + '</div>', 'small-dialog');
dialogs.hold = data => {
  const date = data.touched ? parseDate(data.date) : null;
  return dialogFrame(data, 'Hold Until',
    field('Hold Until', calendarField('hold-date', 'hold-date', data.date, {bind: 'hold-date'}), {id: 'hold-date', required: true}) +
    '<p>Order will be placed On Hold until the selected date, after which it will be moved to Awaiting Shipment.</p>',
    footer('Hold', 'hold-submit', {id: 'hold-submit', disabled: data.touched && (!date || date <= w.clock.today)}), 'small-dialog');
};
menus['hold-date'] = () => calendarMenu('hold-date', parseDate(current().date) || w.clock.today + DAY, w.clock.today + DAY);
choices['hold-date'] = value => { current().date = dateText(Number(value)); current().touched = true; };

function openHold(parts) {
  if (!parts.length) return;
  show('hold', {parts: parts.map(part => part.id), date: dateText(w.clock.today + DAY), touched: false});
}
function cancelOrders(parts) {
  if (!parts.length) return;
  confirm({operation: 'cancel', parts: parts.map(part => part.id)}, {
    title: 'Cancel',
    body: '<p>The selected shipments will be moved to the Cancelled status in Labelcrest only. You may need to take further action in your online store.</p><p>To cancel the shipments, choose Continue.</p>',
    id: 'cancel-confirm', after: () => ui.selected.clear(),
  });
}
function openCombine(parts) {
  if (parts.length < 2) return;
  show('combine', {parts: parts.map(part => part.id), survivor: parts[0].id});
}
function openVoid(labels) {
  if (!labels.length) return;
  confirm({operation: 'void_label', labels: labels.map(label => label.id)}, {
    title: 'Void Label', body: '<p>A refund request will be sent to the carrier. Refunds are subject to the postage provider’s rules.</p>' +
      '<p>After voiding, the shipment returns to Awaiting Shipment and can be given a new label.</p>',
    id: 'void-confirm', after: result => {
      ui.selected.clear();
      if (current()?.name === 'print') ui.stack.pop();
      show('message', {title: 'Label Voided', text: result.message});
    },
  });
}
function openCancelBatch(ids) {
  if (!ids.length) return;
  confirm({operation: 'cancel_batch', batches: ids}, {title: 'Cancel Batch', body: '<p>All shipments will be removed from the selected batch. The orders remain available in Orders.</p>',
    id: 'cancel-batch-confirm', after: () => { ui.batch = null; resetGrid(); }});
}
function openArchiveBatch(ids) {
  if (!ids.length) return;
  confirm({operation: 'archive_batch', batches: ids}, {title: 'Archive Batch', body: '<p>Archive the selected batches? Archived batches can be found in Batches / Archived.</p>',
    id: 'archive-batch-confirm', after: () => ui.selected.clear()});
}
function openCancelPickup(id) {
  if (!id) return;
  confirm({operation: 'cancel_pickup', pickup: id}, {title: 'Cancel Pickup', body: '<p>Cancel this pickup request with the carrier?</p>',
    id: 'cancel-pickup-confirm', after: () => ui.selected.clear()});
}
function openContacts(contact = null) {
  const location = current()?.location;
  if (!location) return;
  show('contact', {location, contact: contact?.id || null,
    details: Object.fromEntries(['name', 'email', 'phone', 'extension', 'notes'].map(key => [key, contact?.[key] || '']))});
}

menus.buy = () => ({html: btn('Create Label', 'buy-only', 'create-label', {css: 'menu-item'})});
menus['other-orders'] = () => {
  const parts = activeParts();
  const canShip = !!parts.length && parts.every(p => shippable(p) && editablePart(p));
  const canWait = !!parts.length && parts.every(editablePart);
  const awaiting = !!parts.length && parts.every(part => part.status === 'Awaiting Shipment');
  return {html: [
    ['Cancel', 'cancel-open', 'cancel-orders', !canWait],
    ['Combine Shipments', 'combine-open', 'combine-orders', !awaiting || parts.length < 2],
    ['Show Split Ship Actions', 'split-open', 'split-orders', !awaiting || parts.length !== 1 || !parts[0]?.items.length],
    ['Mark As Shipped', 'mark-open', 'mark-as-shipped', !canShip],
    ['Mark As Shipped Bulk', 'mark-bulk-open', 'mark-as-shipped-bulk', !canShip],
    ['Add to Batch', 'add-to-batch', 'add-to-batch', !canShip],
    ['Validate Address', 'validate-selection', 'menu-validate', !canWait],
  ].map(([label, action, id, disabled]) => btn(label, action, id, {disabled, css: 'menu-item'})).join('')};
};
menus.bulk = () => ({html: '<div class="menu-title">Order</div>' + btn('Ship by Date', 'bulk-date-open', 'bulk-ship-by', {css: 'menu-item'}) +
  '<div class="menu-title">Shipment</div>' + btn('Add Note', 'bulk-note-open', 'bulk-note-open', {css: 'menu-item', disabled: activeParts().length !== 1}) +
  entries(bulkConfigLabels).map(([key, label]) => btn(label, 'bulk-config-open', 'bulk-config-open-' + key, {css: 'menu-item', value: key})).join('')});
for (const key of ['assign', 'assign-labels']) {
  menus[key] = () => ({html: menuOptions([['', '(Nobody)'], ...optionsFrom(w.directory.staff)], key)});
  choices[key] = value => send({operation: 'assign', parts: key === 'assign-labels' ? unique(activeLabels().map(label => label.part)) : activeParts().map(p => p.id), assignee: value});
}
menus.tags = () => {
  const parts = activeParts();
  return {html: btn('Manage Tags', 'manage-tags', 'manage-tags', {css: 'menu-item'}) + entries(w.directory.tags).map(([id, tag]) =>
    checkbox('tag-' + id, tag.name, !!parts.length && parts.every(part => part.tags.includes(id)), 'grid-tag', {value: id, css: 'tag-option'})).join('')};
};
menus['detail-tags'] = () => {
  const data = detailFrame();
  const part = detailPart();
  const staged = data.tagDraft ||= [...part.tags];
  return {html: btn('Manage Tags', 'manage-tags', 'detail-manage-tags', {css: 'menu-item'}) + entries(w.directory.tags).map(([id, tag]) =>
    checkbox('detail-tag-' + id, tag.name, staged.includes(id), 'detail-tag-toggle', {value: id, css: 'tag-option'})).join('') +
    checkbox('tags-all-open', 'All open shipments', !!data.allOpenTags, 'tags-all-open') +
    '<div class="menu-footer">' + link('Clear Tags', 'clear-detail-tags', 'clear-detail-tags') + btn('Apply', 'apply-detail-tags', 'apply-detail-tags', {css: 'primary'}) + '</div>'};
};
menus['group-by'] = () => {
  const first = ui.group[0] || '';
  const second = ui.group[1] || '';
  const choicesList = [['', '(None)'], ...groupFields];
  return {html: '<div class="menu-title">Group By…</div><p>Select fields you want to group orders by</p>' + menuOptions(choicesList, 'group-field', first) +
    (first ? '<div class="menu-title">+ Combine with another field</div>' + menuOptions(choicesList.filter(([id]) => id !== first), 'group-second', second) : ''), css: 'group-menu wide-menu'};
};
choices['group-field'] = value => {
  ui.group = value ? [value, ...ui.group.slice(1).filter(id => id !== value)] : [];
  ui.page = 0;
  return false;
};
choices['group-second'] = value => { ui.group = [ui.group[0], value].filter(Boolean); ui.page = 0; };
dialogs.columns = data => {
  const setting = data.mode === 'order' ? orderColumns : labelColumns;
  const required = data.mode === 'order' ? 'number' : 'shipment';
  return dialogFrame(data, 'Manage Columns', '<div class="columns-toolbar">' + link('Deselect All', 'columns-deselect', 'columns-deselect') +
    '<strong>' + data.selected.size + ' selected</strong></div><div class="column-checklist">' +
    setting.slice().sort((a, b) => cols[a][0].localeCompare(cols[b][0])).map(key =>
      checkbox('column-' + key, cols[key][0], data.selected.has(key), 'column-toggle', {value: key, disabled: key === required})).join('') +
    '</div>', footer('Save Columns', 'columns-save', {id: 'columns-save'}), 'columns-dialog');
};
dialogs['saved-view'] = data => dialogFrame(data, 'Save View', field('View Name', input('saved-view-name', data.title, {bind: 'saved-view', attrs: 'maxlength="32"'}), {id: 'saved-view-name'}),
  footer('Save View', 'save-view-submit', {id: 'save-view-submit', disabled: !data.title.trim()}), 'small-dialog');
dialogs['bulk-date'] = data => dialogFrame(data, 'Bulk Update: Ship by Date',
  '<div class="info-line">This will apply to ' + data.parts.length + ' selected shipment' + (data.parts.length === 1 ? '' : 's') +
  '</div><h3>Set Ship By Date with</h3><div class="bulk-date-fields">' +
  btn((data.mode === 'exact' ? '● ' : '○ ') + 'Exact date', 'bulk-date-mode', 'bulk-exact', {value: 'exact', css: 'radio-choice'}) +
  (data.mode === 'exact' ? calendarField('bulk-date-input', 'bulk-date-input', data.date, {bind: 'bulk-date'}) : '') +
  btn((data.mode === 'days' ? '● ' : '○ ') + 'Days after the order date', 'bulk-date-mode', 'bulk-days', {value: 'days', css: 'radio-choice'}) +
  (data.mode === 'days' ? input('bulk-days-input', data.days, {bind: 'bulk-days', placeholder: 'Number of days', attrs: 'inputmode="numeric" maxlength="3"'}) : '') +
  '</div>', footer('Update Selection', 'bulk-date-submit', {id: 'bulk-date-submit', disabled: !validBulkDate(data)}), 'small-dialog');
function validBulkDate(data) {
  return data.mode === 'exact' ? !!parseDate(data.date) : /^\d+$/.test(data.days) && Number(data.days) <= 365;
}
menus['bulk-date-input'] = () => calendarMenu('bulk-date-input', parseDate(current().date) || w.clock.today);
choices['bulk-date-input'] = value => { current().date = dateText(Number(value)); };

function openMark(parts, bulk = false) {
  show('mark', {parts: parts.map(part => part.id), shipments: {}, bulk});
}
dialogs.mark = data => {
  const keys = ['location', 'carrier', 'date', 'notify', 'customer'];
  const chooser = (id, key, display) => dropdown(display, 'mark-' + id + '-' + key, 'mark-option-' + id + '-' + key);
  const rows = data.parts.map(id => {
    const part = partOf(id);
    const draft = data.shipments[id] || {};
    return '<tr><td>' + esc(partNumber(part)) + '</td><td>' + esc(part.address.name) + '</td><td>' +
      chooser(id, 'location', nameOf(w.directory.locations, draft.location, 'Select One…')) + '</td><td>' +
      chooser(id, 'carrier', nameOf(w.directory.carriers, draft.carrier, 'Select One…')) + '</td><td>' +
      input('mark-track-' + id, draft.tracking || '', {bind: 'mark-track', placeholder: 'Tracking Number', attrs: 'maxlength="48" data-part="' + id + '"'}) +
      '</td><td>' + chooser(id, 'date', draft.date ? dateShort(draft.date) : 'Today') + '</td><td>' +
      checkbox('mark-customer-' + id, 'Notify Customer', draft.customer !== false, 'mark-check', {value: id, key: 'customer', hiddenLabel: true}) +
      '</td><td>' + checkbox('mark-notify-' + id, 'Notify Marketplace', draft.notify !== false, 'mark-check', {value: id, key: 'notify', hiddenLabel: true}) + '</td></tr>';
  }).join('');
  const bulk = '<div class="mark-bulk"><strong>Bulk Update:</strong>' + ['location', 'carrier', 'date'].map(key => chooser('all', key, {location: 'Ship From', carrier: 'Carrier', date: 'Ship Date'}[key])).join('') + '</div>';
  return dialogFrame(data, 'Mark as Shipped', '<p>Orders marked as shipped move to Orders &gt; Shipped. A fulfillment is also created in Shipments &gt; Recent.</p>' +
    bulk + '<table class="detail-table mark-table"><thead><tr><th>Order #</th><th>Recipient</th><th>Ship From</th><th>Carrier</th><th>Tracking Number</th><th>Ship Date</th><th>Notify Customer</th><th>Notify Marketplace</th></tr></thead><tbody>' +
    rows + '</tbody></table>', footer('Mark as Shipped', 'mark-submit', {id: 'mark-submit'}), 'mark-dialog');
};
function markMenu(key) {
  const [, id, attr] = /mark-option-(.+)-([^\-]+)$/.exec(key);
  if (attr === 'date') return calendarMenu(key, current().shipments[id]?.date || w.clock.today);
  return {html: menuOptions([['', 'Select One…'], ...optionsFrom(attr === 'carrier' ? w.directory.carriers : w.directory.locations)], key,
    current().shipments[id]?.[attr] || '')};
}
function markChoice(key, value) {
  const [, id, attr] = /mark-option-(.+)-([^\-]+)$/.exec(key);
  const data = current();
  for (const part of (id === 'all' ? data.parts : [id])) (data.shipments[part] ||= {})[attr] = attr === 'date' ? Number(value) : value;
}
const baseFindMenu = findMenu;
findMenu = key => key.startsWith('mark-option-') ? markMenu(key) : baseFindMenu(key);

function applyAction(element, event) {
  const {action, value = '', key = ''} = element.dataset;
  if (!action || element.disabled || (over && action !== 'close-dialog')) return;
  if (action !== 'dropdown' && action !== 'choose' && action !== 'submenu' && action !== 'calendar-month' && !element.closest('#popup-menu')) closeMenu();
  actions[action]?.(value, key, element, event);
  if (action !== 'copy-tracking') render();
}
actions.dropdown = (value, key, element) => {
  if (ui.menu?.key === key && ui.menu.anchor === element.id) closeMenu();
  else ui.menu = {key, anchor: element.id, monthOffset: 0};
};
actions.submenu = (value, key, element) => {
  if (!ui.menu) return;
  ui.menu = {...ui.menu, key, monthOffset: 0};
};
actions.choose = (value, key) => {
  const handler = key.startsWith('split-target-') ? v => splitChoice(key, v) :
    key.startsWith('mark-option-') ? v => markChoice(key, v) : choices[key];
  const result = handler?.(value);
  if (result !== false) closeMenu();
};
actions['calendar-month'] = value => { if (ui.menu) ui.menu.monthOffset += Number(value); };
actions['close-dialog'] = closeDialog;
actions['top-nav'] = value => {
  if (value === 'rates') { openRates(); return; }
  ui.feedback = '';
  if (value === 'settings') {
    ui.showPrinting = false;
    navigate('settings', 'Settings');
  } else navigate(value, value === 'orders' ? 'Awaiting Shipment' : 'Recent');
};
actions.rail = (value, key, element) => {
  ui.feedback = '';
  if (key === 'settings') {
    if (value === 'Printing') ui.showPrinting = !ui.showPrinting;
    else navigate('settings', 'Printing Setup');
  } else {
    if (['End of Day', 'Standard Pickups', 'Manual Postal Pickups'].includes(value)) {
      ui.date = null;
      ui.section.eod = 'open';
    }
    if (value === 'Awaiting Shipment' && !element.dataset.store && ui.store) navigate(key, value, {keepSearch: true});
    else navigate(key, value, {keepSearch: ORDER_VIEWS.includes(value) || SHIP_VIEWS.includes(value) || value === 'All Search Results', store: element.dataset.store || ''});
  }
};
actions.reload = () => runtime.poll();
actions['clear-search'] = () => {
  ui.query = ui.queryDraft = '';
  ui.searchCriteria = null;
  const defaultView = ui.tab === 'orders' ? 'Awaiting Shipment' : 'Recent';
  navigate(ui.tab, ui.view === 'All Search Results' ? defaultView : ui.view);
};
actions['advanced-search'] = () => { ui.advanced = {...ui.searchCriteria}; };
actions['exit-advanced'] = () => { ui.advanced = null; };
actions['reset-advanced'] = () => { ui.advanced = {}; };
actions['run-advanced'] = () => {
  if (['from', 'to'].some(key => ui.advanced[key] && !parseDate(ui.advanced[key]))) {
    setFieldValidity('adv-from', !ui.advanced.from || !!parseDate(ui.advanced.from), 'Use MM/DD/YYYY.');
    setFieldValidity('adv-to', !ui.advanced.to || !!parseDate(ui.advanced.to), 'Use MM/DD/YYYY.');
    return;
  }
  ui.searchCriteria = {...ui.advanced};
  ui.advanced = null;
  ui.query = ui.queryDraft = '';
  ui.view = ui.searchCriteria.status || (ui.tab === 'orders' ? 'All Search Results' : 'Recent');
  ui.store = '';
  resetGrid();
};
actions.page = value => { ui.page = Math.max(0, ui.page + Number(value)); };
actions['column-band'] = value => { ui.columnSet = Math.max(0, ui.columnSet + Number(value)); };
actions.sort = value => { ui.desc = ui.sort === value ? !ui.desc : false; ui.sort = value; ui.page = 0; };
actions['select-row'] = (value, key, el) => { if (el.checked) ui.selected.add(value); else ui.selected.delete(value); };
actions['select-single-row'] = (value, key, el) => { ui.selected = new Set(el.checked ? [value] : []); };
actions['select-alert'] = (value, key, el) => { if (el.checked) ui.selectedAlerts.add(value); else ui.selectedAlerts.delete(value); };
actions['select-all'] = (value, key, el) => {
  for (const id of value.split(',').filter(Boolean)) if (el.checked) ui.selected.add(id); else ui.selected.delete(id);
};
actions['expand-row'] = value => { if (ui.expanded.has(value)) ui.expanded.delete(value); else ui.expanded.add(value); };
actions['expand-alert'] = actions['expand-row'];
actions['expand-all'] = value => {
  const ids = value.split(',').filter(id => partOf(id) && (partOf(id).items.length > 1 || sourceIDs(partOf(id)).length > 1));
  const already = ids.every(id => ui.expanded.has(id));
  for (const id of ids) if (already) ui.expanded.delete(id); else ui.expanded.add(id);
};
actions['toggle-sidebar'] = (value, key, el) => { ui.sidebar = el.checked; ui.columnSet = 0; };
actions['sidebar-recipient-toggle'] = () => { ui.section.sidebarRecipient = !ui.section.sidebarRecipient; };
actions['apply-filter'] = () => {
  const key = ui.menu.key.slice(7);
  const value = filterDraft();
  if (value) ui.filters[key] = value;
  else delete ui.filters[key];
  ui.page = 0;
  closeMenu();
};
actions['clear-filters'] = () => { ui.filters = {}; ui.page = 0; };
actions['save-view'] = () => show('saved-view', {title: ''});
actions['save-view-submit'] = () => {
  const saved = ui.saved[ui.tab];
  if (saved.length >= 5) saved.shift();
  saved.push({name: current().title.trim(), filters: {...ui.filters}});
  closeDialog();
};
actions['use-saved-view'] = value => { ui.filters = {...ui.saved[ui.tab][Number(value)].filters}; ui.page = 0; };
actions.columns = value => show('columns', {mode: value, selected: new Set(ui.columns[value] || (value === 'order' ? orderDefaults : labelDefaults))});
actions['columns-deselect'] = () => { current().selected = new Set([current().mode === 'order' ? 'number' : 'shipment']); };
actions['column-toggle'] = (value, key, el) => { if (el.checked) current().selected.add(value); else current().selected.delete(value); };
actions['columns-save'] = () => { ui.columns[current().mode] = [...current().selected]; ui.columnSet = 0; closeDialog(); };
actions['order-detail'] = openOrder;
actions['shipment-detail'] = value => show('shipment', {label: value});
actions['detail-section'] = value => { detailFrame().section = value; detailFrame().summaryOrder = null; };
actions['origin-summary'] = value => { detailFrame().summaryOrder = value; detailFrame().section = 'summary'; };
actions['detail-toggle'] = value => { detailFrame()[value] = !detailFrame()[value]; };
actions['detail-switch-part'] = value => { detailFrame().part = value; detailFrame().error = ''; };
actions['clear-ship-date'] = value => { closeMenu(); send({operation: 'set_ship_date', part: value, date: null}); };
actions['clear-ship-by'] = () => { closeMenu(); send({operation: 'set_ship_by', parts: [detailPart().id], date: null, days: null}); };
actions['hold-open'] = () => openHold(activeParts());
actions['hold-detail-open'] = () => openHold(contextParts());
actions['hold-submit'] = () => {
  const data = current();
  send({operation: 'hold', parts: data.parts, until: data.touched ? parseDate(data.date) : null}, () => { ui.selected.clear(); closeDialog(); });
};
for (const [action, operation, scope] of [
  ['restore', 'restore', activeParts], ['restore-detail', 'restore', contextParts],
  ['mark-paid', 'mark_paid', activeParts], ['pay-detail', 'mark_paid', contextParts],
]) {
  actions[action] = () => { closeMenu(); send({operation, parts: scope().map(p => p.id)}, () => ui.selected.clear()); };
}
function removeHold(parts, detail = false) {
  const selected = parts.length + (parts.length === 1 ? ' order' : ' orders');
  confirm({operation: 'release', parts: parts.map(part => part.id)}, {
    title: 'Remove Hold', id: 'release-hold-confirm', button: detail ? 'Remove Hold' : 'Yes, Remove Hold',
    body: '<p>' + (detail ? 'This order' : selected) +
      ' will be moved to the Awaiting Shipment status. This will only affect the order status in Labelcrest. You may need to take further action in your online marketplace.</p>',
    after: () => ui.selected.clear(),
  });
}
actions['release'] = () => removeHold(activeParts());
actions['release-detail'] = () => removeHold(contextParts(), true);
actions['cancel-open'] = () => cancelOrders(activeParts());
actions['cancel-detail'] = () => cancelOrders(contextParts());
actions['confirm-submit'] = () => {
  const data = current();
  send(data.command, result => { ui.stack.pop(); if (data.after) data.after(result); });
};
actions['combine-open'] = () => openCombine(activeParts());
actions['combine-alert'] = () => {
  const alert = w.alerts.find(a => ui.selectedAlerts.has(a.id));
  if (alert) openCombine(alert.parts.map(partOf).filter(Boolean));
};
actions['dismiss-alert'] = () => {
  const alert = w.alerts.find(a => ui.selectedAlerts.has(a.id));
  if (alert) send({operation: 'dismiss_alert', parts: alert.parts}, () => ui.selectedAlerts.clear());
};
actions['choose-survivor'] = value => { current().survivor = value; };
actions['combine-submit'] = () => {
  const data = current();
  send({operation: 'combine', parts: data.parts, survivor: data.survivor}, () => { ui.selected.clear(); closeDialog(); });
};
actions['split-open'] = value => {
  const part = value ? partOf(value) : contextParts()[0];
  if (part?.items.length) show('split', {part: part.id, moves: {}, editing: '', editTarget: part.id, editQty: ''});
};
actions['split-edit'] = value => {
  const data = current();
  data.editing = value;
  data.editQty = data.moves[value]?.qty || '1';
  data.editTarget = data.moves[value]?.destination || partOf(data.part).id;
};
actions['split-cancel-edit'] = () => { current().editing = ''; };
actions['split-apply'] = () => {
  const data = current();
  const part = partOf(data.part);
  const item = part.items.find(row => row.id === data.editing);
  const qty = Number(data.editQty);
  if (!Number.isInteger(qty) || qty < 1 || qty >= item.qty || data.editTarget === part.id) {
    data.error = 'Enter a partial quantity and choose a different shipment.';
    return;
  }
  data.moves[item.id] = {item: item.id, qty, destination: data.editTarget};
  data.editing = '';
  data.error = '';
};
actions['split-save'] = () => {
  const data = current();
  send({operation: 'split', part: data.part, moves: values(data.moves)}, closeDialog);
};
actions['new-order-open'] = () => show('new-order', {
  address: {name: '', company: '', street: '', unit: '', line3: '', city: '', region: '', postal: '', country: 'US', phone: '', email: ''},
  lines: [emptyItem()], paid: true,
});
actions['new-order-paid'] = (value, key, el) => { current().paid = el.checked; };
actions['edit-items-open'] = value => {
  const part = partOf(value);
  const locked = [];
  const lines = [];
  for (const item of part.items) {
    if (item.added || w.orders[item.order]?.store === 'manual') lines.push({...item, qty: String(item.qty), price: (item.cents / 100).toFixed(2)});
    else locked.push(item);
  }
  show('edit-items', {part: value, locked, lines});
};
actions['add-editor-item'] = () => current().lines.push(emptyItem());
actions['remove-editor-item'] = value => current().lines.splice(Number(value), 1);
actions['save-editor'] = () => {
  const frame = current();
  const items = itemPayload(frame.lines);
  const command = frame.name === 'new-order'
    ? {operation: 'create_order', address: frame.address, items, paid: frame.paid}
    : {operation: 'edit_items', part: frame.part, items};
  send(command, closeDialog);
};
actions['new-shipment'] = value => {
  const part = partOf(value);
  const before = new Set(Object.keys(w.parts));
  const frame = detailFrame();
  closeMenu();
  send({operation: 'create_shipment', part: part.id}, () => {
    const newPart = values(w.parts).find(p => !before.has(p.id) && p.host === part.host);
    if (newPart && frame) frame.part = newPart.id;
    else if (newPart) openOrder(newPart.id);
  });
};
actions['reship-selected'] = () => actions['new-shipment'](activeParts()[0].id);
actions['remove-shipment-open'] = value => {
  const part = partOf(value);
  const origin = partOf(part.origin);
  const order = origin ? partNumber(origin) : '';
  confirm({operation: 'remove_shipment', part: value}, {
    title: 'Remove shipment', button: 'Remove shipment', id: 'remove-shipment-confirm', danger: true,
    body: origin ? '<p>The shipment will be removed from the current order (<strong>Order: ' +
      esc(partNumber(part)) + '</strong>) and will remain a shipment in the original order (<strong>Order: ' + esc(order) + '</strong>).</p>' :
      '<p>The empty shipment will be removed from this order.</p>',
    after: () => { const frame = detailFrame(); if (frame && frame.part === value) frame.part = part.split_from; },
  });
};
actions['edit-address'] = value => {
  const part = partOf(value);
  show('address', {part: value, address: {...part.address}, original: {...part.address}, locked: part.address_locked, all: false});
};
actions['address-lock'] = (value, key, el) => { current().locked = el.checked; };
actions['address-all'] = (value, key, el) => { current().all = el.checked; };
actions['address-save'] = () => {
  const data = current();
  const changes = Object.fromEntries(entries(data.address).filter(([key, value]) => value !== (data.original[key] || '') && key !== 'validation'));
  send({operation: 'save_address', part: data.part, changes, locked: data.locked, all_open: data.all}, closeDialog);
};
for (const [action, scope, revert] of [
  ['validate-detail', contextParts, false], ['validate-selection', activeParts, false], ['revert-address', contextParts, true],
]) {
  actions[action] = () => { closeMenu(); send({operation: 'validate_address', parts: scope().map(p => p.id), revert}); };
}
actions['gift-check'] = (value, key, el) => send({operation: 'set_gift', part: value, gift: el.checked});
function openNote(part, fieldName) {
  show('note', {part: part.id, field: fieldName, text: part.notes[fieldName] || '', pinned: part.pins.includes(fieldName)});
}
actions['note-open'] = value => openNote(detailPart(), value);
actions['grid-note-edit'] = (value, id) => openNote(partOf(id), value);
actions['bulk-note-open'] = () => openNote(activeParts()[0], 'internal');
actions['pin-note'] = (value, key, el) => { current().pinned = el.checked; };
actions['save-note'] = () => {
  const frame = current();
  send({operation: 'set_note', part: frame.part, field: frame.field, text: frame.text, pinned: frame.pinned}, closeDialog);
};
actions['manage-tags'] = () => show('tag-manager');
actions['tag-add-open'] = () => show('tag-form', {tag: null, text: '', color: ''});
actions['tag-edit-open'] = value => {
  const tag = w.directory.tags[value];
  const color = entries(w.directory.tag_colors).find(([, entry]) => entry.color === tag.color)?.[0];
  show('tag-form', {tag: value, text: tag.name, color});
};
actions['tag-delete-open'] = value => confirm({operation: 'delete_tag', tag: value}, {
  title: 'Delete Tag', body: '<p>Delete “' + esc(nameOf(w.directory.tags, value)) + '” and remove it from shipments?</p>',
  button: 'Delete', danger: true, id: 'delete-tag-confirm',
});
actions['tag-save'] = () => {
  const data = current();
  send({operation: 'save_tag', tag: data.tag, name: data.text, color: data.color}, closeDialog);
};
actions['grid-tag'] = (value, key, el) => send({operation: 'set_tags', parts: activeParts().map(p => p.id), add: el.checked ? [value] : [], remove: el.checked ? [] : [value]});
actions['detail-tag-toggle'] = (value, key, el) => {
  const frame = detailFrame();
  frame.tagDraft = el.checked ? unique([...frame.tagDraft, value]) : frame.tagDraft.filter(tag => tag !== value);
};
actions['tags-all-open'] = (value, key, el) => { detailFrame().allOpenTags = el.checked; };
actions['clear-detail-tags'] = () => { detailFrame().tagDraft = []; };
actions['apply-detail-tags'] = () => {
  const data = detailFrame();
  const part = detailPart();
  const targets = data.allOpenTags ? values(w.parts).filter(row => row.host === part.host && openPart(row)) : [part];
  const remove = Object.keys(w.directory.tags).filter(tag => !data.tagDraft.includes(tag) && targets.some(p => p.tags.includes(tag)));
  const add = data.tagDraft.filter(tag => targets.some(p => !p.tags.includes(tag)));
  closeMenu();
  send({operation: 'set_tags', parts: targets.map(p => p.id), add, remove}, () => { data.tagDraft = null; data.allOpenTags = false; });
};
actions['bulk-config-open'] = value => show('bulk-config', {field: value, value: '', parts: activeParts().map(part => part.id)});
actions['bulk-config-save'] = () => {
  const data = current();
  send({operation: 'bulk_configure', parts: data.parts, field: data.field, value: bulkConfigValue(data)}, closeDialog);
};
actions['bulk-date-open'] = () => show('bulk-date', {parts: activeParts().map(p => p.id), mode: 'exact', date: '', days: ''});
actions['bulk-date-mode'] = value => { current().mode = value; };
actions['bulk-date-submit'] = () => {
  const data = current();
  send({operation: 'set_ship_by', parts: data.parts, date: data.mode === 'exact' ? parseDate(data.date) : null,
    days: data.mode === 'days' ? Number(data.days) : null}, closeDialog);
};
actions['mark-open'] = () => openMark(activeParts());
actions['mark-bulk-open'] = () => openMark(activeParts(), true);
actions['mark-detail-open'] = () => openMark(contextParts());
actions['mark-check'] = (value, key, el) => { (current().shipments[value] ||= {})[key] = el.checked; };
actions['mark-submit'] = () => {
  const data = current();
  send({operation: 'mark_shipped', parts: data.parts, shipments: data.shipments}, () => { ui.selected.clear(); closeDialog(); });
};

actions['create-batch'] = () => {
  const before = new Set(Object.keys(w.batches));
  send({operation: 'create_batch'}, () => {
    const batch = values(w.batches).find(record => !before.has(record.id));
    if (batch) browseBatch(batch.id);
  });
};
actions['new-batch-in-dialog'] = () => {
  const data = current();
  const before = new Set(Object.keys(w.batches));
  send({operation: 'create_batch'}, () => {
    data.batch = values(w.batches).find(batch => !before.has(batch.id))?.id || '';
  });
};
actions['open-batch'] = value => { closeMenu(); browseBatch(value); };
actions['back-batch'] = () => {
  const back = ui.batchReturn || {tab: ui.tab, view: 'Open'};
  navigate(back.tab, back.view);
};
actions['add-to-batch'] = () => {
  const parts = contextParts();
  show('add-to-batch', {parts: parts.map(p => p.id), batch: ''});
};
actions['pick-batch'] = value => { current().batch = value; };
function moveBatch(parts, batch, after) {
  const command = {operation: 'add_to_batch', parts, batch};
  const others = parts.filter(id => partOf(id)?.batch && partOf(id).batch !== batch);
  if (!others.length) { send(command, after); return; }
  show('move-batch-confirm', {command, others, after});
}
dialogs['move-batch-confirm'] = data => dialogFrame(data, 'Move to Batch', '<p>' + data.others.length +
  ' selected shipment(s) are already in another batch. Move them to the selected batch, or exclude them.</p>',
  '<div class="foot-actions">' + btn('Cancel', 'close-dialog', 'cancel-move-batch') +
  btn('Exclude', 'exclude-batch-orders', 'exclude-batch-orders') +
  btn('Move to Batch', 'confirm-move-batch', 'confirm-move-batch', {css: 'primary'}) + '</div>', 'small-dialog');
actions['confirm-move-batch'] = () => {
  const data = current();
  send(data.command, result => { closeDialog(); if (data.after) data.after(result); });
};
actions['exclude-batch-orders'] = () => {
  const data = current();
  const remaining = data.command.parts.filter(id => !data.others.includes(id));
  if (remaining.length) send({...data.command, parts: remaining}, result => { closeDialog(); if (data.after) data.after(result); });
  else closeDialog();
};
actions['move-to-batch'] = () => moveBatch(current().parts, current().batch, closeDialog);
actions['quick-add-batch'] = value => moveBatch(activeParts().map(p => p.id), value, () => ui.selected.clear());
actions['remove-batch-members'] = () => send({operation: 'remove_from_batch', parts: activeParts().map(p => p.id), batch: ui.batch}, () => ui.selected.clear());
actions['open-batch-note'] = value => show('batch-note', {batch: value, text: w.batches[value].note});
actions['batch-note-save'] = () => send({operation: 'edit_batch', batch: current().batch, field: 'note', text: current().text}, closeDialog);
actions['assign-batch-open'] = () => {
  const batches = [...ui.selected].filter(id => !!w.batches[id]);
  show('batch-assignment', {batches, assignee: w.batches[batches[0]]?.assignee || ''});
};
actions['batch-assignment-save'] = () => send({operation: 'assign_batch', batches: current().batches, assignee: current().assignee}, closeDialog);
actions['cancel-batch-open'] = () => openCancelBatch([ui.batch]);
actions['cancel-batch-list'] = () => openCancelBatch([...ui.selected]);
actions['archive-batch-open'] = () => openArchiveBatch([...ui.selected]);
actions['archive-from-status'] = () => openArchiveBatch([current().batch]);
actions['process-open'] = () => prepareBatch();
actions['process-and-print'] = () => prepareBatch(true);
actions['batch-toggle-errors'] = () => { current().errorsOpen = !current().errorsOpen; };
actions['retry-batch'] = () => send({operation: 'retry_batch', batch: current().batch});
actions['mark-batch-printed'] = (value, key, el) => send({operation: 'mark_batch_printed', batch: current().batch, printed: el.checked});
actions['print-batch'] = value => openBatchPrint(w.batches[current().batch], value);
actions['open-batch-print-grid'] = value => openBatchPrint(w.batches[[...ui.selected][0]], value);
actions['error-select'] = (value, key, el) => { if (el.checked) current().errors.add(value); else current().errors.delete(value); };
function removeErrors(ids) {
  const data = current();
  const remove = () => {
    data.parts = data.parts.filter(id => !ids.includes(id));
    for (const id of ids) data.errors.delete(id);
    if (data.parts.length && data.parts.every(id => !partOf(id)?.problem && shippable(partOf(id)))) {
      closeDialog();
      openCost(data.parts.map(partOf), data);
      if (current()?.mode === 'batch') current().useAll = data.useAll;
    } else if (!data.parts.length) closeDialog();
  };
  if (data.mode === 'batch') send({operation: 'remove_from_batch', batch: data.batch, parts: ids}, remove);
  else remove();
}
actions['remove-error'] = value => removeErrors([value]);
actions['remove-error-selected'] = () => removeErrors([...current().errors]);
actions['review-corrected'] = () => {
  const data = current();
  closeDialog();
  openCost(data.parts.map(partOf), data);
  if (current()?.mode === 'batch') current().useAll = data.useAll;
};
actions['cost-submit'] = () => executePurchase(current());
actions['buy-print'] = () => openCost(activeParts());
actions['buy-only'] = () => openCost(activeParts(), {print: false});
actions['detail-buy-print'] = (value, key, el) => openCost(el.id.startsWith('side-') ? activeParts() : contextParts());
actions['detail-buy-only'] = value => openCost([partOf(value)], {print: false});
actions['get-rate'] = () => openRates(activeParts()[0]);
actions['browse-rates'] = value => openRates(partOf(value));
actions['rate-quote'] = () => { current().quoted = true; current().chosenService = ''; };
actions['rate-service'] = value => { current().chosenService = value; };
actions['rate-account'] = value => { current().account = value; current().chosenService = ''; };
actions['rate-residential'] = (value, key, el) => { current().residential = el.checked; };
actions['rate-configure'] = () => {
  const data = current();
  const rate = ratedConfig(data);
  if (!data.part) openStandalone(data);
  else send({operation: 'apply_rate', part: data.part, configuration: rate}, closeDialog);
};
actions['standalone-buy'] = () => purchaseStandalone(current(), true);
actions['standalone-buy-only'] = () => purchaseStandalone(current(), false);
actions['standalone-cost-submit'] = () => purchaseStandalone(current().draft, current().print, fromMoney(current().funds));
actions['standalone-validate'] = () => {
  const data = current();
  if (validAddress(data.address)) {
    data.addressSuggestion = {...data.address, region: data.address.region.toUpperCase()};
    data.error = '';
  } else data.error = 'Enter a complete Ship To address before validating.';
};
actions['standalone-use-address'] = () => {
  const data = current();
  data.address = data.addressSuggestion;
  data.addressSuggestion = null;
};

actions['reprint-confirm'] = () => {
  const data = current().preview;
  ui.stack.pop();
  show('print', data);
};
actions['print-label-one'] = value => showPrint({kind: 'label', labels: [value], parts: [], batch: null, manifest: null});
actions['preview-toggle'] = () => { current().thumbnails = !current().thumbnails; };
actions['preview-page'] = value => { current().page += Number(value); };
actions['preview-slide'] = value => { current().page = Number(value); };
actions['preview-zoom'] = value => { current().zoom = Math.max(70, Math.min(130, current().zoom + Number(value))); };
function printPreview(method) {
  const data = current();
  send({operation: 'print_document', kind: data.kind, labels: data.labels, parts: data.parts, batch: data.batch, manifest: data.manifest, method}, result => {
    if (method === 'download') savePdf(data);
    data.error = '';
    ui.stack.pop();
    feedback(result.message);
  });
}
actions['print-browser'] = () => printPreview('browser');
actions['print-download'] = () => printPreview('download');
actions['void-one'] = value => { if (w.labels[value]) openVoid([w.labels[value]]); };
actions['void-selected'] = () => openVoid(activeLabels());
actions['copy-tracking'] = value => {
  navigator.clipboard?.writeText(value).then(() => feedback('Tracking number copied.')).catch(() => feedback(value));
  closeMenu();
};
actions['tracking-update'] = () => send({operation: 'update_tracking', labels: activeLabels().map(l => l.id)});
actions['notify-selected'] = () => send({operation: 'notify_marketplace', labels: activeLabels().map(l => l.id)});
actions['shipment-notify-one'] = value => { closeMenu(); send({operation: 'notify_marketplace', labels: [value]}); };
actions['shipment-track-one'] = value => { closeMenu(); send({operation: 'update_tracking', labels: [value]}); };
actions['eod-tab'] = value => { ui.section.eod = value; resetGrid(); };
actions['close-shipments-open'] = () => {
  const labels = activeDispatch().filter(eodEligible);
  confirm({operation: 'close_shipments', labels: labels.map(l => l.id)}, {title: 'Close Shipments',
    body: '<p>Close ' + labels.length + ' selected shipments and create the End Of Day form?</p>' +
      '<p>After closing a shipment, its label can no longer be voided.</p>',
    id: 'close-shipments-confirm', after: () => {
      ui.section.eod = 'closed';
      resetGrid();
    }});
};
actions['form-details'] = value => show('form-details', {manifest: value});
actions['open-form-preview'] = value => {
  const manifest = value || current()?.manifest;
  if (manifest && w.manifests[manifest]) showPrint({kind: 'manifest', labels: [], parts: [], batch: null, manifest}, true);
};
actions['print-selected-form'] = () => actions['open-form-preview']([...ui.selected][0]);

actions['document-options'] = () => show('options', {options: structuredClone(w.options)});
actions['doc-packing'] = value => { current().options.packing_slip = value === 'yes'; };
actions['doc-format'] = value => { current().options.format = value; };
actions['doc-branding'] = (value, key, el) => { current().options.branding = el.checked; };
actions['shipping-cutoff-check'] = (value, key, el) => { current().options.cutoff_on = el.checked; };
actions['save-settings'] = () => {
  const draft = current().options;
  const changes = Object.fromEntries(entries(draft).filter(([key, value]) => JSON.stringify(w.options[key]) !== JSON.stringify(value)));
  send({operation: 'save_label_settings', changes}, closeDialog);
};
actions['preview-settings'] = () => show('print', {kind: 'sample', format: current().options.format, labels: [], parts: [], page: 0, zoom: 100, thumbnails: false});
actions['pickup-open'] = openPickup;
actions['pickup-record'] = value => show('pickup-record', {pickup: value});
actions['cancel-pickup-open'] = () => openCancelPickup([...ui.selected][0]);
actions['cancel-pickup-from-record'] = () => openCancelPickup(current().pickup);
actions['manage-contacts'] = () => show('contacts', {location: current().location});
actions['add-contact-open'] = () => openContacts();
actions['edit-contact-open'] = value => openContacts(w.contacts[value]);
actions['delete-contact'] = value => {
  const location = current().location;
  send({operation: 'delete_pickup_contact', contact: value, location}, () => {
    const form = ui.stack.findLast(item => item.name === 'pickup-form');
    if (form?.contact === value) form.contact = '';
  });
};
actions['save-contact'] = () => {
  const data = current();
  const before = new Set(Object.keys(w.contacts));
  send({operation: 'save_pickup_contact', contact: data.contact, location: data.location, details: data.details}, () => {
    const form = ui.stack.findLast(item => item.name === 'pickup-form');
    const id = data.contact || Object.keys(w.contacts).find(id => !before.has(id));
    if (form && id) form.contact = id;
    closeDialog();
  });
};
actions['schedule-pickup'] = () => {
  const data = current();
  send({operation: 'schedule_pickup', account: data.account, location: data.location, contact: data.contact, service: data.service,
    date: parseDate(data.date), ready: data.ready, close: data.close}, result => {
    closeDialog();
    show('message', {title: 'Pickup Scheduled', text: result.message});
  });
};
actions['manual-location'] = value => { ui.location = value; ui.manual = manualDefault(); };
actions['request-manual'] = () => {
  const data = ui.manual;
  send({operation: 'request_manual_pickup', location: ui.location, counts: Object.fromEntries(entries(data.counts).map(([key, value]) => [key, Number(value)])),
    ounces: Number(data.pounds) * 16 + Number(data.ounces), place: data.place, instructions: data.instructions, first: data.first, last: data.last}, result => {
    ui.manual = manualDefault();
    show('message', {title: 'Pickup Requested', text: result.message});
  });
};

function draftInput(el) {
  const {bind} = el.dataset;
  const data = current();
  if (!bind) return;
  const val = el.value;
  if (bind === 'query') ui.queryDraft = val;
  else if (bind === 'advanced') ui.advanced[el.id.slice(4)] = val;
  else if (bind === 'hold-date') {
    data.date = val;
    data.touched = true;
    const okay = parseDate(val) > w.clock.today;
    setFieldValidity(el.id, okay, 'Choose a future Hold Until date.');
    $('hold-submit').disabled = !okay;
  } else if (bind === 'address') {
    data.address[el.id.slice(5)] = val;
    $('address-save').disabled = !validAddress(data.address);
  } else if (bind === 'note' || bind === 'batch-note') data.text = val;
  else if (bind === 'split-qty') data.editQty = val;
  else if (bind === 'saved-view') { data.title = val; $('save-view-submit').disabled = !val.trim(); }
  else if (bind === 'bulk-date' || bind === 'bulk-days') {
    data[bind === 'bulk-date' ? 'date' : 'days'] = val;
    $('bulk-date-submit').disabled = !validBulkDate(data);
    setFieldValidity(el.id, validBulkDate(data), 'Enter a valid date or number of days.');
  } else if (bind === 'cost-date' || bind === 'cost-funds') {
    if (bind === 'cost-date') { data.dateDraft = val; data.dateTouched = true; }
    else data.funds = val;
    const summary = costSummary(data);
    $('cost-submit').disabled = !summary.valid;
    if ($('cost-funds-total')) $('cost-funds-total').textContent = money(Math.max(0, summary.funds));
    setFieldValidity(el.id, bind === 'cost-date' ? !!parseDate(val) : summary.funds >= 0, 'Check this value.');
  } else if (bind === 'new-order' || bind === 'item-editor') {
    if (bind === 'new-order') data.address[el.id.slice('new-order-'.length)] = val;
    else data.lines[Number(el.dataset.rowIndex)][el.dataset.itemField] = val;
    $('save-editor').disabled = !validEditor(data);
  } else if (bind === 'bulk-config') {
    data[el.id.slice('bulk-config-'.length)] = val;
    $('bulk-config-save').disabled = !validBulkConfig(data);
  } else if (bind === 'tag-name') {
    data.text = val;
    $('tag-save').disabled = !val.trim() || !data.color;
  } else if (bind === 'contact') {
    data.details[el.id.slice(8)] = val;
    $('save-contact').disabled = !validContact(data.details);
  } else if (bind === 'label-message') {
    data.options.messages[Number(el.id.at(-1))] = val;
    $('save-settings').disabled = JSON.stringify(data.options) === JSON.stringify(w.options);
  } else if (bind === 'pickup-date') {
    data.date = val;
    const parsed = parseDate(val);
    const count = bookingCounts(data);
    $('pickup-count-shipments').textContent = count.count;
    $('pickup-count-packages').textContent = count.count;
    $('pickup-count-weight').textContent = (count.ounces / 16).toFixed(count.ounces % 16 ? 1 : 0);
    $('pickup-closed-message').hidden = !count.closed;
    $('schedule-pickup').disabled = !w.contacts[data.contact] || !parsed || !count.count || count.closed || data.close - data.ready < 60;
    setFieldValidity(el.id, !!parsed, 'Use MM/DD/YYYY.');
  } else if (bind === 'rate') {
    data[el.id.slice(5)] = val;
    data.quoted = false;
    data.chosenService = '';
    $('rate-configure').disabled = true;
  } else if (bind === 'standalone-address' || bind === 'standalone-config') {
    if (bind === 'standalone-address') {
      data.address[el.id.slice('standalone-addr-'.length)] = val;
      data.addressSuggestion = null;
      $('standalone-suggestion')?.remove();
    } else {
      data.measures[el.id.slice('standalone-'.length)] = val;
    }
    const amount = standaloneRate(data);
    const ready = readyStandalone(data, amount);
    $('standalone-rate').textContent = money(amount);
    $('standalone-buy').disabled = !ready;
    $('standalone-buy-menu').disabled = !ready;
  } else if (bind === 'standalone-funds') {
    data.funds = val;
    $('standalone-cost-submit').disabled = fromMoney(val) < Math.max(1000, data.deficit);
  } else if (bind === 'manual') {
    const key = el.id.slice(7);
    const draft = ui.manual;
    if (manualServices.some(([id]) => id === key)) draft.counts[key] = val;
    else draft[{'first-name': 'first', 'last-name': 'last'}[key] || key] = val;
    $('request-manual').disabled = !validManual(draft);
  } else if (bind === 'mark-track') {
    (data.shipments[el.dataset.part] ||= {}).tracking = val;
  }
}
function commitInput(el) {
  if (el.dataset.commit === 'batch-name' && ui.batch && el.value !== w.batches[ui.batch]?.name) {
    send({operation: 'edit_batch', batch: ui.batch, field: 'name', text: el.value});
  } else if (el.dataset.commit === 'config') {
    const part = configPart(el.dataset.scope);
    const fieldName = el.dataset.field;
    const val = fieldName === 'insurance' ? fromMoney(el.value) : /^\d+$/.test(el.value) ? Number(el.value) : -1;
    const original = fieldName === 'insurance' ? part.insurance :
      fieldName === 'weight_lb' ? Math.floor(part.ounces / 16) : fieldName === 'weight_oz' ? part.ounces % 16 :
        part.size[['length', 'width', 'height'].indexOf(fieldName)];
    if (original !== val) send({operation: 'configure', part: part.id, field: fieldName, value: val});
  }
}
document.addEventListener('click', event => {
  const button = event.target.closest('button[data-action]');
  if (button) applyAction(button, event);
  else if (!event.target.closest('#popup-menu') && !event.target.matches('input[type=checkbox]') && !event.target.closest('label.check')) {
    if (ui.menu) { closeMenu(); render(); }
  }
});
document.addEventListener('change', event => {
  const el = event.target;
  if (el.matches('input[type=checkbox][data-action]')) applyAction(el, event);
  if (el.dataset.commit) commitInput(el);
});
document.addEventListener('input', event => draftInput(event.target));
document.addEventListener('submit', event => {
  if (event.target.id !== 'quick-search') return;
  event.preventDefault();
  if (!ui.queryDraft.trim()) { actions['clear-search'](); return; }
  ui.query = ui.queryDraft.trim();
  ui.searchCriteria = null;
  ui.view = ui.tab === 'orders' ? 'All Search Results' : ui.view;
  ui.batch = null;
  ui.store = '';
  ui.filters = {};
  resetGrid();
  render();
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    if (ui.menu) { closeMenu(); render(); }
    else if (ui.stack.length) closeDialog();
  }
  if (event.key === 'Enter' && event.target.dataset.commit) {
    event.preventDefault();
    event.target.blur();
  }
});
document.addEventListener('scroll', event => {
  if (ui.menu && !event.target.closest?.('#popup-menu')) renderMenu();
}, true);

runtime = new RealtimeRuntime({
  scenario: window.__taskBootstrap.v0,
  episode: window.__taskBootstrap.v1,
  onState: stateChanged,
}).start();

window.addEventListener('pagehide', () => runtime.stop());

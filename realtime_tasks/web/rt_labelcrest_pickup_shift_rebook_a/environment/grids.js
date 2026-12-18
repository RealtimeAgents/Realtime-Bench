'use strict';

const ORDER_VIEWS = ['Awaiting Payment', 'On Hold', 'Awaiting Shipment', 'Shipped', 'Cancelled'];
const SHIP_VIEWS = ['Recent', 'In Transit', 'Delivered', 'Delivery Exceptions', 'Voided'];
const PAGE_SIZE = 8;
const orderDefaults = ['number', 'age', 'created', 'notes', 'sku', 'item', 'batch', 'recipient'];
const labelDefaults = ['shipment', 'number', 'tracking', 'service', 'recipient', 'date'];
const cols = {
  number: ['Order #', 196], shipment: ['Shipment #', 174], status: ['Status', 188],
  age: ['Age', 113], created: ['Order Date', 141], notes: ['Notes', 96], gift: ['Gift', 75],
  tags: ['Tags', 105], sku: ['Item SKU', 162], item: ['Item Name', 225], batch: ['Batch', 170],
  recipient: ['Recipient', 190], quantity: ['Quantity', 106], total: ['Order Total', 144], store: ['Store', 187],
  ship_by: ['Ship By Date', 159], hold_until: ['Hold Until', 147], date: ['Ship Date', 135], account: ['Shipping Account', 260],
  tracking: ['Tracking #', 192], service: ['Service', 250], location: ['Ship From', 229],
  carrier: ['Carrier', 150], printed: ['Label Printed', 145], packing: ['Packing Slip Printed', 192],
  label_created: ['Label Created', 162], notified: ['Marketplace Notified', 195], manifest: ['End Of Day Form', 190],
  assigned: ['Assigned To', 144], country: ['Country', 113], requested: ['Requested Service', 192],
  company: ['Company', 166], email: ['Buyer Email', 232], buyer: ['Buyer ID', 148], weight: ['Weight', 104],
};
const orderColumns = ['number', 'status', 'age', 'created', 'notes', 'gift', 'tags', 'sku', 'item', 'batch', 'recipient', 'quantity',
  'total', 'store', 'ship_by', 'hold_until', 'assigned', 'country', 'requested', 'company', 'email', 'buyer', 'weight'];
const labelColumns = ['shipment', 'number', 'tracking', 'service', 'recipient', 'date', 'status', 'label_created', 'printed',
  'packing', 'notified', 'manifest', 'store', 'carrier', 'location', 'country', 'account', 'ship_by'];
const filterNames = {
  store: 'Store', country: 'Destination', assigned: 'Assignee', tag: 'Tag', created: 'Order Date',
  carrier: 'Carrier', location: 'Ship From', date: 'Ship Date', account: 'Shipping Account',
  ship_by: 'Ship By Date', other: 'Other', allocation: 'Allocation Status', processed: 'Processed Date',
};
const groupFields = [['store', 'Store'], ['line_count', 'Number of Line Items'], ['item', 'Item Name'],
  ['quantity', 'Total Quantity'], ['sku', 'Item SKU'], ['requested', 'Requested Service'], ['country', 'Country']];

function topbar() {
  const list = ['Home', 'Insights', 'Orders', 'Shipments', 'Products', 'Customers', 'Scan', 'Add-Ons', 'Rates'];
  return '<div class="brand"><span class="brand-icon" aria-hidden="true"><i></i></span><strong>Labelcrest</strong></div>' +
    '<nav class="top-links" aria-label="Main tabs">' + list.map(label => {
      const id = safeId(label);
      if (['orders', 'shipments', 'rates'].includes(id)) {
        return btn(label, 'top-nav', 'tab-' + id, {value: id, css: 'top-tab' + (ui.tab === id ? ' active' : '')});
      }
      return '<span class="top-static">' + esc(label) + '</span>';
    }).join('') + '</nav><div class="top-utility"><span class="account-clock" id="account-clock"></span>' +
    icon('↻', 'Reload', 'reload', 'top-reload') + '<span class="utility-symbol" aria-hidden="true">▣</span>' +
    icon('⚙', 'Settings', 'top-nav', 'tab-settings', {value: 'settings'}) +
    '<span class="utility-symbol" aria-hidden="true">ⓘ</span><span class="staff-avatar" title="' + esc(nameOf(w.directory.staff, w.actor)) + '">' +
    esc(nameOf(w.directory.staff, w.actor).split(' ').map(word => word[0]).join('')) +
    (w.alerts.length ? '<span class="profile-count">' + w.alerts.length + '</span>' : '') + '</span></div>';
}

function railEntry(label, tab, view, {count, iconText = '›', active = false, css = '', store = ''} = {}) {
  return btn('<span class="rail-indicator" aria-hidden="true">' + esc(iconText) + '</span><span class="rail-label">' + esc(label) + '</span>' +
    (count === undefined ? '' : '<span class="rail-count">' + count + '</span>'), 'rail', 'nav-' + safeId(store || label), {
    key: tab, value: view, css: 'rail-entry ' + (active ? 'active ' : '') + css, raw: true,
    attrs: store ? 'data-store="' + esc(store) + '"' : '',
  });
}

function searchRail() {
  if (ui.advanced) return advancedSearch();
  const label = ui.tab === 'orders' ? 'Orders' : 'Shipments';
  return '<div class="rail-search"><form id="quick-search" class="search-form">' +
    input('search-input', ui.queryDraft, {placeholder: 'Search ' + label + '…', bind: 'query', attrs: 'aria-label="Search ' + label + '" maxlength="2000"'}) +
    '<button class="icon" id="search-submit" type="submit" aria-label="Search"><span class="magnify" aria-hidden="true"></span></button>' +
    '</form>' + (ui.query ? link('Clear', 'clear-search', 'clear-search') : '') + link('Advanced Search', 'advanced-search', 'advanced-search') + '</div>';
}

function rails() {
  if (ui.tab === 'settings') {
    const items = ['Account', 'Selling Channels', 'Branded Customer Pages', 'Templates', 'Automation', 'Shipping', 'Printing', 'Inventory Management', 'Warehouse', 'Add-Ons', 'Integration Partners'];
    return '<div class="rail-section settings-rail"><div class="rail-heading">Settings</div>' + items.map(label => label === 'Printing'
      ? railEntry(label, 'settings', 'Printing', {active: true, iconText: ui.showPrinting ? '⌄' : '›'}) +
        (ui.showPrinting ? railEntry('Printing Setup', 'settings', 'Printing Setup', {active: ui.view === 'Printing Setup', iconText: '', css: 'sub'}) +
          '<div class="rail-static sub">Labelcrest Connect</div>' : '')
      : '<div class="rail-static">' + esc(label) + '</div>').join('') + '</div>';
  }
  const scope = ui.tab === 'orders' ? 'orders' : 'shipments';
  let html = searchRail();
  if (ui.advanced) return html;
  if (scope === 'orders') {
    html += '<div class="rail-section statuses">';
    if (ui.query || ui.searchCriteria) {
      html += railEntry('All Search Results', 'orders', 'All Search Results', {active: ui.view === 'All Search Results', count: orderMatches(true).length, iconText: '⌄'});
    }
    for (const status of ORDER_VIEWS) {
      const active = status === ui.view && !ui.batch;
      let count = w.counts.parts[status] || 0;
      if (ui.query || ui.searchCriteria) count = orderMatches(true).filter(p => p.status === status).length;
      html += railEntry(status, 'orders', status, {active: active && !ui.store, count, iconText: active ? '⌄' : '›'});
      if (active && (status === 'Awaiting Shipment' || ui.store)) {
        const candidates = orderMatches(true).filter(part => part.status === status);
        for (const [store, record] of entries(w.directory.stores)) {
          const visible = candidates.filter(p => orderOf(p)?.store === store).length;
          if (visible) html += railEntry(record.name, 'orders', status, {store, count: visible, active: ui.store === store, iconText: '•', css: 'sub store'});
        }
      }
    }
    const alertView = ['Order Alerts', 'Combine Shipments'].includes(ui.view);
    html += railEntry('Order Alerts', 'orders', 'Order Alerts', {active: ui.view === 'Order Alerts', iconText: alertView ? '⌄' : '›', count: w.alerts.length}) +
      (alertView ? railEntry('Combine Shipments', 'orders', 'Combine Shipments', {active: ui.view === 'Combine Shipments', css: 'sub', iconText: '', count: w.alerts.length}) : '') + '</div>';
    const batches = values(w.batches).filter(batch => batch.status === 'Open');
    html += '<div class="open-batches"><div class="rail-heading"><span aria-hidden="true">⌄</span> Open Batches</div>' +
      '<div class="rail-batches" data-scroll="rail-batches">' + batches.map(batch =>
        '<div class="rail-batch' + (ui.batch === batch.id ? ' active' : '') + '">' +
        btn('<span>' + esc(batch.name) + '</span><span class="rail-count">' + batch.parts.length + '</span>', 'open-batch', 'open-' + batch.id, {raw: true, value: batch.id, css: 'rail-entry sub'}) +
        (ui.selected.size && ownsBatch(batch) && activeParts().every(p => shippable(p) && editablePart(p)) ? icon('+', 'Add selected shipments to ' + batch.name, 'quick-add-batch', 'add-' + batch.id, {value: batch.id}) : '') + '</div>').join('') +
      '</div>' + link('+ Create New Batch', 'create-batch', 'create-batch') + '</div>';
    return html;
  }

  const shipOpen = SHIP_VIEWS.includes(ui.view);
  const pickupOpen = ['Standard Pickups', 'Manual Postal Pickups'].includes(ui.view);
  const batchOpen = ['Open', 'Processed', 'Archived'].includes(ui.view) || ui.batch;
  return html + '<div class="rail-section statuses">' + railEntry('Shipped', 'shipments', 'Recent', {iconText: shipOpen ? '⌄' : '›'}) +
    (shipOpen ? SHIP_VIEWS.map(view => railEntry(view, 'shipments', view, {active: view === ui.view, css: 'sub', iconText: ''})).join('') : '') +
    '<div class="rail-static">›　Fulfillments</div><div class="rail-static">›　Returns</div>' +
    railEntry('End of Day', 'shipments', 'End of Day', {active: ui.view === 'End of Day', iconText: '›'}) +
    railEntry('Carrier Pickups', 'shipments', 'Standard Pickups', {iconText: pickupOpen ? '⌄' : '›'}) +
    (pickupOpen ? railEntry('Standard Pickups', 'shipments', 'Standard Pickups', {active: ui.view === 'Standard Pickups', css: 'sub', iconText: ''}) +
      railEntry('Manual Postal Pickups', 'shipments', 'Manual Postal Pickups', {active: ui.view === 'Manual Postal Pickups', css: 'sub', iconText: ''}) : '') +
    railEntry('Batches', 'shipments', 'Open', {iconText: batchOpen ? '⌄' : '›'}) +
    (batchOpen ? ['Open', 'Processed', 'Archived'].map(view => railEntry(view, 'shipments', view, {active: ui.view === view && !ui.batch, css: 'sub', iconText: ''})).join('') : '') + '</div>';
}

function advancedSearch() {
  const draft = ui.advanced;
  const statuses = ui.tab === 'orders' ? ORDER_VIEWS : SHIP_VIEWS;
  const fields = ui.tab === 'orders'
    ? [['number', 'Order #'], ['recipient', 'Recipient Name'], ['email', 'Email'], ['item', 'Item Name'], ['sku', 'Item SKU'], ['option', 'Item Option']]
    : [['number', 'Order #'], ['shipment', 'Shipment #'], ['tracking', 'Tracking #'], ['recipient', 'Recipient Name']];
  return '<div class="advanced" data-scroll="advanced">' + link('‹ Exit Advanced Search', 'exit-advanced', 'advanced-exit') +
    field(ui.tab === 'orders' ? 'Order Status' : 'Shipment Status', optionButton('adv-status', draft.status || '(Any)', 'adv-status')) +
    field('Store', optionButton('adv-store', nameOf(w.directory.stores, draft.store, '(Any)'), 'adv-store')) +
    fields.map(([id, label]) => field(label, input('adv-' + id, draft[id] || '', {bind: 'advanced', attrs: 'maxlength="2000"'}), {id: 'adv-' + id})).join('') +
    field(ui.tab === 'orders' ? 'Order Date' : 'Ship Date', calendarField('adv-from', 'adv-from', draft.from || '', {bind: 'advanced'}), {id: 'adv-from'}) +
    field('To', calendarField('adv-to', 'adv-to', draft.to || '', {bind: 'advanced'}), {id: 'adv-to'}) +
    '<div class="actions-row">' + btn('Reset', 'reset-advanced', 'advanced-reset') + btn('Search', 'run-advanced', 'advanced-submit', {css: 'primary'}) + '</div></div>';
}
for (const key of ['status', 'store']) {
  menus['adv-' + key] = () => {
    const data = key === 'store' ? optionsFrom(w.directory.stores) : (ui.tab === 'orders' ? ORDER_VIEWS : SHIP_VIEWS).map(status => [status, status]);
    return {html: menuOptions([['', '(Any)'], ...data], 'adv-' + key, ui.advanced?.[key] || '')};
  };
  choices['adv-' + key] = value => { ui.advanced[key] = value; };
}
for (const key of ['from', 'to']) {
  menus['adv-' + key] = () => calendarMenu('adv-' + key, parseDate(ui.advanced?.[key] || '') || w.clock.today);
  choices['adv-' + key] = value => { ui.advanced[key] = dateText(Number(value)); };
}

function quickMatch(fields, text) {
  const query = text.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  const words = fields.join(' ').toLowerCase().split(/[^\p{L}\p{N}]+/u);
  return query.every(token => words.some(word => word.startsWith(token)));
}
const lower = text => String(text ?? '').toLocaleLowerCase('en-US');
const contains = (text, query) => lower(text).includes(lower(query));
function orderCell(part, key) {
  const record = orderOf(part);
  switch (key) {
    case 'number': return sourceIDs(part).length > 1 ? '(Multiple)' : record?.number;
    case 'sku': return part.items.length > 1 ? '(' + part.items.length + ' Items)' : part.items[0]?.sku;
    case 'item': return part.items.length > 1 ? '(' + part.items.length + ' Items)' : part.items[0]?.name;
    case 'line_count': return part.items.length;
    case 'quantity': return part.items.reduce((total, item) => total + item.qty, 0);
    case 'total': return part.items.reduce((total, item) => total + item.qty * item.cents, 0);
    case 'notes': return values(part.notes).filter(Boolean).join(' ');
    case 'recipient': return part.address.name;
    case 'country': return part.address.country;
    case 'company': return part.address.company;
    case 'email': return part.address.email;
    case 'weight': return part.ounces;
    case 'buyer': return record?.buyer_id;
    case 'store': return record?.store;
    case 'requested': return record?.requested;
    case 'assigned': return part.assignee;
    case 'created': return record?.created_at;
    case 'age': return w.clock.ages[part.id];
    case 'batch': return w.batches[part.batch]?.name;
    case 'tags': return part.tags.map(id => nameOf(w.directory.tags, id)).join(', ');
    default: return part[key];
  }
}
function labelCell(label, key) {
  const part = w.parts[label.part];
  const order = w.orders[label.orders[0]];
  switch (key) {
    case 'shipment': return label.number;
    case 'number': return order?.number;
    case 'store': return order?.store;
    case 'recipient': return label.recipient;
    case 'country': return (label.address || part?.address)?.country;
    case 'title': return w.directory.services[label.service]?.name;
    case 'service': return serviceName(label.service);
    case 'date': return label.ship_date;
    case 'ship_by': return part?.ship_by;
    case 'manifest': return label.electronic ? 'Sent Electronically' : w.manifests[label.manifest]?.number || '';
    case 'printed': return label.printed_at;
    case 'packing': return label.packing_printed_at;
    case 'label_created': return label.created_at;
    case 'assigned': return part?.assignee;
    default: return label[key];
  }
}
function criteriaMatch(row, get, status) {
  const a = ui.searchCriteria;
  if (!a) return true;
  if ((a.store && a.store !== get(row, 'store')) || (a.status && a.status !== status)) return false;
  for (const key of ['number', 'recipient', 'email', 'item', 'sku', 'option', 'shipment', 'tracking']) {
    if (!a[key]) continue;
    if (['item', 'sku', 'option'].includes(key) && row.items) {
      const name = key === 'item' ? 'name' : key;
      if (!row.items.some(item => contains(item[name], a[key]))) return false;
    } else if (!contains(get(row, key), a[key])) return false;
  }
  const date = get(row, ui.tab === 'orders' ? 'created' : 'date');
  const low = parseDate(a.from || '') || w.clock.today - 92 * DAY;
  const high = parseDate(a.to || '');
  return date >= low && (!high || date < high + DAY);
}
function filterMatch(row, get) {
  return entries(ui.filters).every(([key, selected]) => {
    if (!selected || key === 'allocation') return true;
    if (key === 'tag') return row.tags?.includes(selected);
    if (key === 'other') {
      if (selected === 'multiple') return row.items?.length > 1;
      if (selected === 'gift') return row.gift;
      if (selected === 'no_tracking') return !row.tracking;
      if (selected === 'unprinted') return !row.printed_at;
      return true;
    }
    const value = get(row, key);
    if (key === 'country') return selected === 'international' ? value && value !== 'US' : value === 'US';
    if (['created', 'ship_by', 'date', 'processed'].includes(key)) {
      if (selected === 'none') return !value;
      if (selected === 'overdue') return value && value < w.clock.today;
      if (selected === 'today') return value && midnight(value) === w.clock.today;
      if (selected === 'tomorrow') return value && midnight(value) === w.clock.today + DAY;
      if (selected === 'future') return value && value >= w.clock.today;
      return value && value >= w.clock.today - 7 * DAY && value < w.clock.today + DAY;
    }
    return value === selected;
  });
}
function orderMatches(ignoreView = false) {
  return values(w.parts).filter(part => {
    if (['Combined', 'Removed'].includes(part.status) || !part.host) return false;
    if (!ignoreView && ui.batch && !w.batches[ui.batch]?.parts.includes(part.id)) return false;
    if (!ignoreView && !ui.batch && ui.view !== 'All Search Results' && ORDER_VIEWS.includes(ui.view) && part.status !== ui.view) return false;
    if (!ignoreView && ui.store && orderOf(part)?.store !== ui.store) return false;
    if (ui.query) {
      const o = orderOf(part);
      const a = part.address;
      const match = quickMatch([o?.number, o?.buyer_id, a.name, a.company, a.email, a.city, a.region, a.street, labelOf(part)?.tracking, ...part.items.flatMap(item => [item.name, item.sku, item.option])], ui.query);
      if (!match) return false;
    }
    return criteriaMatch(part, orderCell, part.status) && (ignoreView || filterMatch(part, orderCell));
  });
}
function shipmentMatches() {
  return values(w.labels).filter(label => {
    const inView = ui.view === 'Recent' ? label.status !== 'Voided' && label.ship_date >= w.clock.today - 13 * DAY :
      label.status === ui.view && (ui.view === 'Voided' || label.ship_date >= w.clock.today - 29 * DAY);
    if (!inView && !ui.query && !ui.searchCriteria) return false;
    if (ui.query && !quickMatch([label.number, label.tracking, label.recipient, w.orders[label.orders[0]]?.number], ui.query)) return false;
    return criteriaMatch(label, labelCell, label.status) && filterMatch(label, labelCell);
  });
}
function sorted(rows, type, get, key) {
  if (!ui.ranks[type]) ui.ranks[type] = new Map();
  const ranks = ui.ranks[type];
  const primary = ui.sort || key;
  const compare = (a, b) => {
    const l = get(a, primary);
    const r = get(b, primary);
    if (l === r) return 0;
    if (l === null || l === undefined || l === '') return 1;
    if (r === null || r === undefined || r === '') return -1;
    const result = typeof l === 'number' && typeof r === 'number' ? l - r : String(l).localeCompare(String(r), undefined, {numeric: true});
    return result * (ui.desc ? -1 : 1);
  };
  if (ui.sort) return rows.slice().sort(compare);
  for (const row of rows.filter(row => !ranks.has(row.id)).sort(compare)) ranks.set(row.id, ranks.size);
  return rows.slice().sort((a, b) => ranks.get(a.id) - ranks.get(b.id));
}
function pager(rows, total = rows.length, size = PAGE_SIZE) {
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const page = Math.min(Math.max(0, ui.page), pages - 1);
  const start = page * size;
  return {
    rows: rows.slice(start, start + size),
    html: '<div class="grid-footer"><span>Viewing <strong>' + (rows.length ? start + 1 : 0) + '–' + Math.min(start + size, rows.length) +
      '</strong> of <strong>' + rows.length + '</strong></span>' +
      (total > rows.length ? '<span class="volume">' + total + ' records</span>' : '') +
      '<span class="selected-count">' + (ui.selected.size ? ui.selected.size + ' Selected' : '') + '</span>' +
      '<div class="pagination">' + icon('‹', 'Previous page', 'page', 'page-prev', {value: -1, disabled: page === 0}) +
      '<span>Page ' + (page + 1) + ' of ' + pages + '</span>' +
      icon('›', 'Next page', 'page', 'page-next', {value: 1, disabled: page >= pages - 1}) + '</div></div>',
  };
}

function gridBands(mode, sidebar) {
  const mandatory = mode === 'order' ? 'number' : 'shipment';
  let preferred = (ui.columns[mode] || (mode === 'order' ? orderDefaults : labelDefaults)).filter(key => key !== mandatory);
  if (mode === 'order' && (ui.query || ui.searchCriteria) && !preferred.includes('status')) preferred = ['status', ...preferred];
  if (sidebar && mode === 'order' && !ui.columns[mode]) preferred = ['age', 'created', 'sku', 'item', 'batch', 'recipient'];
  const limit = sidebar ? 1050 : 1490;
  let width = cols[mandatory][1];
  const groups = [[mandatory]];
  for (const key of preferred) {
    const nextWidth = cols[key][1];
    if (width + nextWidth > limit) {
      groups.push([mandatory]);
      width = cols[mandatory][1];
    }
    groups.at(-1).push(key);
    width += nextWidth;
  }
  return groups;
}
function columnNav(mode, groups) {
  if (groups.length < 2) return '';
  const active = Math.min(ui.columnSet, groups.length - 1);
  return '<div class="column-nav">' + icon('‹', 'Previous columns', 'column-band', 'columns-prev', {value: -1, disabled: active === 0}) +
    '<span>Columns ' + (active + 1) + ' of ' + groups.length + '</span>' + icon('›', 'Next columns', 'column-band', 'columns-next', {value: 1, disabled: active === groups.length - 1}) + '</div>';
}
function tableHeader(keys, viewIds, {expand = false} = {}) {
  const idlist = viewIds.join(',');
  return '<thead><tr><th class="select-cell">' + (expand ? icon('›', 'Expand visible rows', 'expand-all', 'row-expand-all', {value: idlist}) : '') +
    checkbox('select-all', 'Select all visible rows', !!viewIds.length && viewIds.every(id => ui.selected.has(id)), 'select-all', {value: idlist, hiddenLabel: true}) +
    '</th>' + keys.map(key => '<th class="' + (ui.sort === key ? 'sorted' : '') + '">' +
    btn(esc(cols[key][0]) + (ui.sort === key ? '<span class="sort-arrow">' + (ui.desc ? '▼' : '▲') + '</span>' : ''), 'sort', 'sort-' + key,
      {value: key, css: 'heading-button', raw: true}) + '</th>').join('') + '</tr></thead>';
}
function textCell(value, css = '') {
  return '<td class="' + css + '">' + esc(value === '' || value == null ? nt : value) + '</td>';
}
function orderTable(rows, keys) {
  const grid = rows.map((part, index) => {
    const order = orderOf(part);
    const siblings = values(w.parts).filter(p => p.host === part.host && !['Combined', 'Removed'].includes(p.status)).sort((a, b) => a.created_at - b.created_at || a.id.localeCompare(b.id));
    const suffix = siblings.length > 1 ? ' (' + (siblings.findIndex(p => p.id === part.id) + 1) + ' of ' + siblings.length + ')' : '';
    const expandable = part.items.length > 1 || sourceIDs(part).length > 1;
    let row = '<tr class="' + (ui.selected.has(part.id) ? 'selected' : '') + '" data-row="' + esc(part.id) + '"><td class="select-cell">' +
      (expandable ? icon(ui.expanded.has(part.id) ? '⌄' : '›', 'Expand order items', 'expand-row', 'expand-' + part.id, {value: part.id}) : '<span class="expander-space"></span>') +
      checkbox('select-' + part.id, 'Select ' + order.number, ui.selected.has(part.id), 'select-row', {value: part.id, hiddenLabel: true}) + '</td>';
    for (const key of keys) {
      const val = orderCell(part, key);
      if (key === 'number') {
        row += '<td class="number-cell">' + link(val, 'order-detail', 'order-' + part.id, {value: part.id}) + (suffix ? '<span class="suffix">' + suffix + '</span>' : '') + '</td>';
      } else if (key === 'age') {
        row += '<td class="age-cell" data-age="' + esc(part.id) + '"></td>';
      } else if (['created', 'ship_by', 'hold_until'].includes(key)) {
        row += textCell(sourceIDs(part).length > 1 && key === 'created' ? '(Multiple)' : dateShort(val), key === 'ship_by' && val === w.clock.today ? 'due' : '');
      } else if (key === 'notes') {
        row += '<td class="notes-icons">' + ['from_buyer', 'to_buyer', 'internal'].map((field, i) => {
          const character = ['♙', '▤', '✎'][i];
          return part.notes[field] ? icon(character, w.directory.note_fields[field], 'dropdown', 'grid-note-' + part.id + '-' + field,
            {key: 'grid-note-' + part.id + '-' + field, css: 'pop-note', attrs: 'title="' + esc(part.notes[field]) + '"'}) :
            '<span class="note-empty">' + character + '</span>';
        }).join(' ') + '</td>';
      } else if (key === 'gift') {
        row += '<td class="gift-cell">' + (part.gift ? '<span title="Gift">◆</span>' : '') + '</td>';
      } else if (key === 'tags') {
        row += '<td>' + part.tags.map(id => '<span class="tag-bar" title="' + esc(nameOf(w.directory.tags, id)) + '" style="--tag:' + esc(w.directory.tags[id]?.color) + '"></span>').join('') + '</td>';
      } else if (key === 'total') row += textCell(money(val));
      else if (key === 'store') row += textCell(nameOf(w.directory.stores, val));
      else if (key === 'assigned') row += textCell(nameOf(w.directory.staff, val));
      else if (key === 'recipient') {
        const warning = /invalid/i.test(part.address.validation || '');
        row += '<td class="recipient"><span class="' + (warning ? 'warn' : 'valid') + '" title="' + esc(part.address.validation) + '">' + (warning ? '▲' : '▪') + '</span> ' + esc(val || nt) + '</td>';
      } else row += textCell(val);
    }
    row += '</tr>';
    if (ui.expanded.has(part.id)) {
      row += part.items.map(item => '<tr class="expanded-row"><td></td>' + keys.map(key => {
        if (key === 'number') return textCell(w.orders[item.order]?.number);
        if (key === 'sku') return textCell(item.sku);
        if (key === 'item') return textCell(item.name);
        if (key === 'quantity') return textCell(item.qty);
        return '<td></td>';
      }).join('') + '</tr>').join('');
    }
    if (ui.group.length) {
      const group = rowGroup(part);
      const last = index ? rowGroup(rows[index - 1]) : '';
      if (group !== last) row = '<tr class="group-row"><td colspan="' + (keys.length + 1) + '">' + esc(group) + '</td></tr>' + row;
    }
    return row;
  }).join('');
  return '<table class="grid order-grid"><colgroup><col class="selection-col">' + keys.map(key => '<col style="width:' + cols[key][1] + 'px">').join('') +
    '</colgroup>' + tableHeader(keys, rows.map(row => row.id), {expand: true}) + '<tbody>' + grid + '</tbody></table>';
}
function rowGroup(part) {
  return ui.group.map(key => {
    let value = orderCell(part, key);
    if (key === 'store') value = nameOf(w.directory.stores, value);
    return (groupFields.find(([id]) => id === key)?.[1] || key) + ': ' + (value ?? nt);
  }).join('　 /　 ');
}
function shipmentsTable(rows, keys) {
  return '<table class="grid shipment-grid"><colgroup><col class="selection-col">' + keys.map(key => '<col style="width:' + cols[key][1] + 'px">').join('') +
    '</colgroup>' + tableHeader(keys, rows.map(row => row.id)) + '<tbody>' + rows.map(label => '<tr class="' + (ui.selected.has(label.id) ? 'selected' : '') +
    '"><td class="select-cell">' + checkbox('select-' + label.id, 'Select shipment ' + label.number, ui.selected.has(label.id), 'select-row', {value: label.id, hiddenLabel: true}) +
    '</td>' + keys.map(key => {
      const val = labelCell(label, key);
      if (key === 'shipment') return '<td>' + link(val, 'shipment-detail', 'shipment-' + label.id, {value: label.id}) + '</td>';
      if (key === 'number' && w.parts[label.part]?.host && w.parts[label.part].status !== 'Removed') return '<td>' + link(val || nt, 'order-detail', 'ship-order-' + label.id, {value: label.part}) + '</td>';
      if (key === 'tracking') return '<td class="tracking ' + (label.void_at !== null ? 'struck' : '') + '">' + esc(val || nt) + '</td>';
      if (['date', 'ship_by'].includes(key)) return textCell(dateShort(val));
      if (key === 'label_created') return textCell(dateTime(val));
      if (key === 'printed' || key === 'packing') return textCell(val === null ? nt : 'Printed');
      if (['location', 'account', 'store', 'carrier'].includes(key)) return textCell(nameOf(w.directory[{location:'locations', account:'accounts', store:'stores', carrier:'carriers'}[key]], val));
      if (key === 'service') return '<td class="service"><span class="carrier-dot" data-carrier="' + esc(label.carrier) + '"></span>' + esc(val) + '</td>';
      return textCell(val);
    }).join('') + '</tr>').join('') + '</tbody></table>';
}

function gridTitle(label, right = '') {
  return '<div class="workspace-head"><h1>' + esc(label) + '</h1>' + link('↻ Reload', 'reload', 'workspace-reload') + '<div class="head-end">' + right + '</div></div>';
}
function toolbar(buttons) {
  return '<div class="toolbar">' + buttons + '</div>';
}
function splitButton(title, action, id, key, disabled = false) {
  return '<div class="split-button">' + btn(title, action, id, {css: 'primary', disabled}) +
    btn(caret, 'dropdown', id + '-menu', {key, css: 'primary split-caret', raw: true, disabled, attrs: 'aria-label="' + esc(title + ' options') + '"'}) + '</div>';
}

function orderToolbar(parts) {
  const some = !!parts.length;
  const canBuy = some && parts.every(p => shippable(p) && editablePart(p));
  const canEdit = some && parts.every(editablePart);
  let html = '';
  if (ui.batch) {
    const readOnly = !ownsBatch(w.batches[ui.batch]);
    html += splitButton('Process Shipments', 'process-open', 'process-shipments', 'process-menu', readOnly);
    html += dropdown('Print', 'order-print', 'order-print', {disabled: readOnly || (!some && !w.batches[ui.batch]?.parts.length)}) +
      dropdown('Tag', 'tag-menu', 'tags', {disabled: !some}) +
      dropdown('Bulk Update', 'bulk-menu', 'bulk', {disabled: !canEdit}) +
      btn('Remove from Batch', 'remove-batch-members', 'remove-batch-members', {disabled: !some || readOnly}) +
      btn('Cancel Batch', 'cancel-batch-open', 'cancel-batch-open', {disabled: readOnly});
    return toolbar(html);
  }
  if (ui.view === 'Shipped') html += btn('Reship', 'reship-selected', 'reship-selected', {css: 'primary', disabled: parts.length !== 1});
  else if (!['Cancelled', 'Awaiting Payment'].includes(ui.view)) {
    html += splitButton(parts.length === 1 ? 'Create + Print Label' : 'Create + Print Labels', 'buy-print', 'create-print-label', 'buy', !canBuy) +
      btn('Get Rate', 'get-rate', 'get-rate', {disabled: parts.length !== 1 || !canEdit});
  }
  html += dropdown('Print', 'order-print', 'order-print', {disabled: !some});
  if (!['Cancelled', 'On Hold', 'Shipped', 'Awaiting Payment'].includes(ui.view)) html += btn('Hold', 'hold-open', 'open-hold', {disabled: !canBuy});
  html += dropdown('Assign To', 'assign-menu', 'assign', {disabled: !some}) +
    dropdown('Tag', 'tag-menu', 'tags') + btn('New Order', 'new-order-open', 'new-order');
  if (ui.view === 'On Hold') html += btn('Remove Hold', 'release', 'release-hold', {disabled: !some || parts.some(p => p.status !== 'On Hold')});
  if (ui.view === 'Cancelled') html += btn('Restore', 'restore', 'restore-orders', {disabled: !some, css: 'primary'});
  if (ui.view === 'Awaiting Payment') html += btn('Mark as Paid', 'mark-paid', 'mark-paid', {disabled: !some, css: 'primary'});
  html += dropdown('Bulk Update', 'bulk-menu', 'bulk', {disabled: !canEdit});
  if (ui.view !== 'Cancelled') html += dropdown('Other Actions', 'other-actions', 'other-orders');
  return toolbar(html);
}
function filterValues(key) {
  if (['created', 'ship_by', 'date', 'processed'].includes(key)) {
    const list = [['today', 'Today'], ['tomorrow', 'Tomorrow'], ['week', 'Last 7 days']];
    if (key === 'ship_by') list.push(['overdue', 'Overdue'], ['future', 'Today and later'], ['none', 'No Ship By date']);
    return list;
  }
  if (key === 'country') return [['domestic', 'Domestic'], ['international', 'International']];
  if (key === 'other') return ui.tab === 'orders'
    ? [['multiple', 'Multi-item Orders'], ['gift', 'Gift Orders']]
    : [['no_tracking', 'No Tracking Number'], ['unprinted', 'Label Not Printed']];
  if (key === 'allocation') return [];
  return optionsFrom(w.directory[{store: 'stores', assigned: 'staff', tag: 'tags', carrier: 'carriers', location: 'locations', account: 'accounts'}[key]]);
}
const filterDraft = () => ui.menu?.draft ?? ui.filters[ui.menu?.key?.slice(7)] ?? '';
function filterBar(keys, sidebar = false) {
  return '<div class="filter-bar"><span class="filter-label">Filter By:</span>' + keys.map(key => {
    const current = ui.filters[key];
    const label = current ? filterValues(key).find(([id]) => id === current)?.[1] || current : filterNames[key];
    return dropdown(label, 'filter-' + key, 'filter-' + key, {css: current ? 'filter active-filter' : 'filter', disabled: key === 'allocation'});
  }).join('') + (Object.keys(ui.filters).length ? link('× Clear Filters', 'clear-filters', 'clear-filters') : '') +
    (sidebar ? checkbox('show-sidebar', 'Show Sidebar', ui.sidebar, 'toggle-sidebar', {css: 'show-sidebar'}) : '') + '</div>';
}
for (const key of Object.keys(filterNames)) {
  menus['filter-' + key] = () => ({
    html: '<div class="menu-title">' + esc(filterNames[key]) + '</div>' + menuOptions([['', '(Any)'], ...filterValues(key)], 'filter-' + key, filterDraft()) +
      '<div class="menu-footer">' + btn('Apply', 'apply-filter', 'apply-filter', {css: 'primary'}) + '</div>',
    css: 'filter-options',
  });
  choices['filter-' + key] = value => { ui.menu.draft = value; return false; };
}
function tabs() {
  const saved = ui.saved[ui.tab] || [];
  const has = Object.keys(ui.filters).length > 0;
  return '<div class="view-tabs">' + btn('All', 'clear-filters', 'view-all', {css: has ? '' : 'tab-active'}) +
    saved.map((item, i) => btn(item.name, 'use-saved-view', 'saved-view-' + i, {value: i, css: JSON.stringify(ui.filters) === JSON.stringify(item.filters) ? 'tab-active' : ''})).join('') +
    (has ? link('Custom View - Click to Save', 'save-view', 'save-filter-view') : '') + '</div>';
}
function batchedTitle(batch) {
  return '<div class="workspace-head batch-head">' + icon('‹', 'Back to batches', 'back-batch', 'back-batch') +
    '<label for="batch-name">Label Batch:</label>' + input('batch-name', batch.name, {attrs: 'maxlength="64" data-commit="batch-name"' + disable(!ownsBatch(batch))}) +
    '<span class="batch-note-label">Batch Notes:</span>' + link(batch.note.length > 80 ? 'View note' : batch.note || 'Add a note', 'open-batch-note', 'open-batch-note', {value: batch.id}) + '</div>';
}
function orderGrid() {
  const batch = w.batches[ui.batch];
  let rows = sorted(orderMatches(), 'orders', orderCell, 'created');
  if (ui.group.length) rows = rows.slice().sort((a, b) => rowGroup(a).localeCompare(rowGroup(b)));
  const parts = activeParts();
  const sidebar = ui.sidebar && parts.length > 0;
  const show = pager(rows, !ui.batch && !ui.query && !ui.searchCriteria && !ui.store && !Object.keys(ui.filters).length ? w.counts.parts[ui.view] : rows.length);
  const title = batch ? batchedTitle(batch) : gridTitle(ui.query
    ? (ui.view === 'All Search Results' ? 'All Search Results' : 'Search Results in ' + ui.view) + ' for “' + ui.query + '”' : ui.view,
  (ui.view === 'Awaiting Shipment' ? dropdown('Group By' + (ui.group.length ? ' · ' + ui.group.length + ' Fields' : '…'), 'group-by', 'group-by', {css: 'link'}) : '') +
    link('Columns', 'columns', 'columns-orders', {value: 'order'}));
  const groups = gridBands('order', sidebar);
  const keys = groups[Math.min(ui.columnSet, groups.length - 1)];
  return title + orderToolbar(parts) + tabs() + filterBar(['store', 'country', 'assigned', 'tag', 'allocation', 'created', 'other', 'ship_by'], true) +
    '<div class="grid-and-panel' + (sidebar ? ' has-sidebar' : '') + '"><div class="grid-scroll" data-scroll="orders-grid">' +
    orderTable(show.rows, keys) + (show.rows.length ? '' : '<div class="empty">No orders match this view.</div>') +
    '</div>' + (sidebar ? shippingSidebar(parts) : '') + '</div>' +
    '<div class="footer-wrap">' + show.html + columnNav('order', groups) + '</div>';
}
function shipmentGrid() {
  const selected = activeLabels();
  const some = selected.length > 0;
  const rows = sorted(shipmentMatches(), 'labels', labelCell, 'date');
  const show = pager(rows);
  const groups = gridBands('label', false);
  const keys = groups[Math.min(ui.columnSet, groups.length - 1)];
  return gridTitle(ui.query ? 'Shipment search for “' + ui.query + '”' : 'Shipped / ' + ui.view, link('Columns', 'columns', 'columns-shipments', {value: 'label'})) +
    toolbar(dropdown('Print', 'ship-print', 'ship-print', {disabled: !some}) +
      btn('Void Label', 'void-selected', 'void-selected', {disabled: !some || selected.every(l => l.status === 'Voided')}) +
      btn('Update Tracking', 'tracking-update', 'tracking-update', {disabled: !some || selected.every(l => !l.tracking || l.void_at !== null)}) +
      btn('Notify Marketplace', 'notify-selected', 'notify-selected', {disabled: !some || selected.every(l => l.void_at !== null || !l.orders.length)}) +
      dropdown('Assign To', 'assign-shipment', 'assign-labels', {disabled: !some})) +
    tabs() + filterBar(['store', 'carrier', 'location', 'country', 'date', 'account', 'other']) +
    '<div class="grid-scroll" data-scroll="shipments-grid">' + shipmentsTable(show.rows, keys) +
    (show.rows.length ? '' : '<div class="empty">No shipments match this view.</div>') + '</div><div class="footer-wrap">' +
    show.html + columnNav('label', groups) + '</div>';
}
function alertsGrid() {
  const alerts = w.alerts;
  const active = alerts.filter(a => ui.selectedAlerts.has(a.id));
  return gridTitle('Combine Shipments') +
    toolbar(btn('Combine Shipments', 'combine-alert', 'combine-alert', {disabled: active.length !== 1, css: 'primary'}) +
      btn('Dismiss', 'dismiss-alert', 'dismiss-alert', {disabled: active.length !== 1})) +
    '<div class="info-line">Consider shipping these orders together to save on shipping cost.</div>' +
    '<div class="grid-scroll" data-scroll="alerts">' + (alerts.length ? alerts.map(alert =>
      '<div class="alert-row">' + checkbox('alert-select-' + alert.id, 'Select ' + alert.recipient, ui.selectedAlerts.has(alert.id), 'select-alert', {value: alert.id, hiddenLabel: true}) +
      '<strong>' + alert.parts.length + '</strong><span>' + esc(alert.recipient) + '</span><span>' + esc(compactAddress(alert.address)) + '</span>' +
      icon('›', 'See suggested orders', 'expand-alert', 'alert-' + alert.id, {value: alert.id}) + '</div>' +
      (ui.expanded.has(alert.id) ? '<div class="alert-orders">' + alert.parts.map(id => partOf(id) ? link(partNumber(partOf(id)), 'order-detail', 'alert-order-' + id, {value: id}) : '').join('') + '</div>' : '')).join('') :
      '<div class="empty">There are no Combine Shipments alerts.</div>') + '</div>';
}

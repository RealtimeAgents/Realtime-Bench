'use strict';

const DAY = 86400;
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[char]));
const safeId = value => String(value).toLowerCase().replace(/[^\w-]+/g, '-').replace(/^-|-$/g, '');
const entries = object => Object.entries(object || {});
const values = object => Object.values(object || {});
const unique = array => [...new Set(array)];
const yes = condition => condition ? ' checked' : '';
const disable = condition => condition ? ' disabled' : '';
const px = (number, width = 2) => String(number).padStart(width, '0');
const nt = '—';
const local = time => new Date((Number(time) - 21600) * 1000);
const midnight = time => Math.floor((time - 21600) / DAY) * DAY + 21600;
const dateText = (time, empty = nt) => {
  if (!time) return empty;
  const date = local(time);
  return px(date.getUTCMonth() + 1) + '/' + px(date.getUTCDate()) + '/' + date.getUTCFullYear();
};
const dateShort = time => time ? dateText(time).replace(/\/(\d\d)(\d\d)$/, '/$2') : nt;
const timeText = (minute, seconds = null) => {
  const hour = Math.floor(minute / 60);
  return (hour % 12 || 12) + ':' + px(minute % 60) + (seconds === null ? '' : ':' + px(seconds)) + (hour < 12 ? ' AM' : ' PM');
};
const timestamp = (time, seconds = false) => {
  const date = local(time);
  return timeText(date.getUTCHours() * 60 + date.getUTCMinutes(), seconds ? date.getUTCSeconds() : null);
};
const dateTime = time => time ? dateShort(time) + ' ' + timestamp(time) : nt;
const money = cents => Number.isFinite(cents) ? '$' + (cents / 100).toFixed(2) : '—';
const fromMoney = value => /^\d+(?:\.\d{1,2})?$/.test(value.trim()) ? Math.round(Number(value) * 100) : -1;
const nameOf = (dict, id, fallback = nt) => {
  const entry = dict[id];
  return (typeof entry === 'string' ? entry : entry?.name) || fallback;
};
const partOf = id => w.parts[id];
const orderOf = part => w.orders[part.host];
const partNumber = part => orderOf(part)?.number || nt;
const ageText = seconds => {
  const amount = seconds < 3600 ? Math.floor(seconds / 60) : seconds < 3 * DAY ? Math.floor(seconds / 3600) : Math.floor(seconds / DAY);
  return amount + (seconds < 3600 ? ' min' : seconds < 3 * DAY ? ' hr' : amount === 1 ? ' day' : ' days');
};
const openPart = part => ['Awaiting Payment', 'On Hold', 'Awaiting Shipment'].includes(part.status);
const shippable = part => ['On Hold', 'Awaiting Shipment'].includes(part.status);
const ownsBatch = batch => !batch || ['Archived', 'Cancelled'].includes(batch.status) || !batch.assignee || batch.assignee === w.actor;
const editablePart = part => openPart(part) && ownsBatch(w.batches[part.batch]) && !w.batches[part.batch]?.jobs[part.id];
const optionsFrom = catalogue => entries(catalogue).map(([id, value]) => [id, typeof value === 'string' ? value : value.name]);
const serviceName = id => {
  const service = w.directory.services[id];
  return service ? nameOf(w.directory.carriers, w.directory.accounts[service.account]?.carrier) + ' ' + service.name : nt;
};
const sourceIDs = part => unique([part.host, ...part.items.map(item => item.order)]);
const labelOf = part => w.labels[part.label];
const configCarrier = part => w.directory.accounts[w.directory.services[part.service]?.account]?.carrier || 'post';
const effectiveDate = part => {
  if (part.ship_date) return part.ship_date;
  let date = w.clock.today + (w.clock.default_date_next ? DAY : 0);
  const carrier = configCarrier(part);
  while (!workingDay(date, carrier, part.location)) date += DAY;
  return date;
};
function workingDay(day, carrier, location, pickup = false) {
  const week = local(day).getUTCDay();
  return (week > 0 && week < 6) || (week === 6 && ['post', 'cross'].includes(carrier) && (!pickup || w.directory.locations[location]?.saturday));
}
function nextWorkday(day, carrier, location, pickup = false) {
  do { day += DAY; } while (!workingDay(day, carrier, location, pickup));
  return day;
}
function parseDate(value) {
  const match = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(value.trim());
  if (!match) return null;
  const [, m, d, y] = match.map(Number);
  const raw = Date.UTC(y, m - 1, d) / 1000 + 21600;
  const day = local(raw);
  return day.getUTCFullYear() === y && day.getUTCMonth() === m - 1 && day.getUTCDate() === d && y >= 2001 && y < 2100 ? raw : null;
}
function compactAddress(address) {
  if (!address) return nt;
  return [address.street, address.unit, address.line3, [address.city, address.region, address.postal].filter(Boolean).join(' ')].filter(Boolean).join(', ');
}
function addressBlock(address, includeName = true) {
  if (!address) return '<p>—</p>';
  const lines = [includeName && address.name, address.company, address.street, address.unit, address.line3, [address.city, address.region, address.postal].filter(Boolean).join(' '), address.country === 'US' ? 'USA' : address.country];
  return '<div class="address">' + lines.filter(Boolean).map(line => '<div>' + esc(line) + '</div>').join('') + '</div>';
}
function btn(label, action, id = '', {value = '', key = '', css = '', disabled = false, attrs = '', raw = false} = {}) {
  return '<button type="button"' + (id ? ' id="' + esc(id) + '"' : '') +
    ' class="' + esc(css) + '"' + (action ? ' data-action="' + esc(action) + '"' : '') +
    (value !== '' ? ' data-value="' + esc(value) + '"' : '') + (key ? ' data-key="' + esc(key) + '"' : '') +
    disable(disabled) + (attrs ? ' ' + attrs : '') + '>' + (raw ? label : esc(label)) + '</button>';
}
const link = (label, action, id = '', options = {}) => btn(label, action, id, {...options, css: 'link ' + (options.css || '')});
const icon = (mark, label, action, id, options = {}) => btn(mark, action, id, {...options, css: 'icon ' + (options.css || ''), attrs: 'aria-label="' + esc(label) + '" title="' + esc(label) + '" ' + (options.attrs || '')});
const caret = '<span class="caret" aria-hidden="true"></span>';
function dropdown(label, id, key, options = {}) {
  return btn(esc(label) + caret, 'dropdown', id, {...options, key, raw: true,
    css: (options.css || '') + ' dropdown', attrs: 'aria-expanded="' + (ui.menu?.key === key) + '" ' + (options.attrs || '')});
}
const input = (id, value, {type = 'text', placeholder = '', attrs = '', bind = '', css = ''} = {}) =>
  '<input id="' + esc(id) + '" type="' + esc(type) + '" class="' + esc(css) + '" autocomplete="off" value="' + esc(value) +
  '"' + (placeholder ? ' placeholder="' + esc(placeholder) + '"' : '') + (bind ? ' data-bind="' + esc(bind) + '"' : '') +
  (attrs ? ' ' + attrs : '') + '>';
function checkbox(id, label, checked, action, {value = '', key = '', disabled = false, css = '', hiddenLabel = false} = {}) {
  return '<label class="check ' + esc(css) + '"><input type="checkbox" id="' + esc(id) + '" data-action="' + esc(action) + '"' +
    (value !== '' ? ' data-value="' + esc(value) + '"' : '') + (key ? ' data-key="' + esc(key) + '"' : '') +
    yes(checked) + disable(disabled) + ' aria-label="' + esc(label) + '">' + (hiddenLabel ? '' : '<span>' + esc(label) + '</span>') + '</label>';
}
function field(label, html, {id = '', css = '', required = false} = {}) {
  return '<div class="field ' + esc(css) + '"><label' + (id ? ' for="' + esc(id) + '"' : '') + '>' +
    esc(label) + (required ? '<span class="required"> *</span>' : '') + '</label>' + html + '</div>';
}
function menuOptions(list, key, current = '', css = '') {
  return list.map(([id, label]) => btn(label, 'choose', 'opt-' + safeId(key) + '-' + (safeId(id) || 'none'), {
    value: id, key, css: 'menu-item ' + css + (id === current ? ' chosen' : ''),
    attrs: 'role="menuitem"',
  })).join('');
}
const actions = {};
const choices = {};
const menus = {};
const dialogs = {};
let w = null;
let over = false;
let runtime;
let sending = false;
const ui = {
  tab: 'orders', view: 'Awaiting Shipment', store: '', query: '', queryDraft: '', advanced: null, searchCriteria: null,
  page: 0, sort: '', desc: true, ranks: {}, selected: new Set(), expanded: new Set(), selectedAlerts: new Set(),
  filters: {}, saved: {orders: [], shipments: []}, group: [], columns: {}, columnSet: 0, sidebar: false,
  stack: [], menu: null, batch: null, batchReturn: null, date: null, location: 'river', section: {},
  feedback: '', options: {}, showPrinting: false, selectedBefore: [],
};
const current = () => ui.stack.at(-1);
const activeParts = () => [...ui.selected].map(partOf).filter(Boolean);
const activeLabels = () => [...ui.selected].map(id => w.labels[id]).filter(Boolean);
const dispatchLabel = id => w.labels[id] || w.dispatch[id];
const dispatchLabels = () => [...values(w.labels), ...values(w.dispatch)];
const activeDispatch = () => [...ui.selected].map(dispatchLabel).filter(Boolean);
const modalInert = () => {
  $('desktop').inert = ui.stack.length > 0 || over;
  const frames = document.querySelectorAll('.layer');
  frames.forEach((node, index) => { node.inert = index < frames.length - 1 || over; });
};
function show(name, draft = {}) {
  closeMenu();
  ui.stack.push({name, error: '', ...draft});
  render();
}
function closeDialog() {
  closeMenu();
  ui.stack.pop();
  render();
}
function closeMenu() {
  ui.menu = null;
  $('popup-menu')?.remove();
}
function resetGrid() {
  ui.page = 0;
  ui.selected.clear();
  ui.expanded.clear();
  ui.selectedAlerts.clear();
  ui.sort = '';
  ui.ranks = {};
  ui.columnSet = 0;
}
function navigate(tab, view, {keepSearch = false, store = ''} = {}) {
  closeMenu();
  ui.tab = tab;
  ui.view = view;
  ui.batch = null;
  ui.store = store;
  if (!keepSearch) {
    ui.query = '';
    ui.queryDraft = '';
    ui.filters = {};
    ui.searchCriteria = null;
    ui.advanced = null;
  }
  resetGrid();
  render();
}
function feedback(text, error = false) {
  ui.feedback = text || '';
  if (!current()) {
    $('feedback').textContent = ui.feedback;
    $('feedback').classList.toggle('problem', error);
    $('feedback').hidden = !ui.feedback;
  }
}
const STALE_MESSAGE = 'This view is out of date. Review the current state and try again.';
async function send(command, after = null) {
  if (sending || over) return;
  const active = current();
  sending = true;
  try {
    const id = runtime.newCommandId();
    let result = await runtime.command(command, id);
    for (let tries = 0; tries < 2 && result?.ok === false && result.error === STALE_MESSAGE; tries++) {
      document.querySelector('#rt-toasts .rt-toast:last-child')?.remove();
      try { await runtime.poll(); } catch { break; }
      result = await runtime.command(command, id);
    }
    if (result?.ok) {
      if (active) active.error = '';
      if (after) after(result);
      if (!active && !current()) feedback(result.message);
    } else if (active) {
      active.error = result?.error || 'There was a problem completing this action.';
    } else {
      feedback(result?.error || 'There was a problem completing this action.', true);
    }
  } catch {
    if (active) active.error = 'The request could not be completed. Try again.';
    else feedback('The request could not be completed. Try again.', true);
  } finally {
    sending = false;
    render();
  }
}
function dialogFrame(data, title, body, footer = '', css = '') {
  const zoom = data.name === 'order' ? 'detail-order' : '';
  return '<section class="dialog ' + esc(css + ' ' + zoom) + '" role="dialog" aria-modal="true" aria-label="' + esc(title) + '">' +
    '<div class="dialog-head"><h2>' + esc(title) + '</h2>' + icon('×', 'Close dialog', 'close-dialog', 'close-' + data.name) + '</div>' +
    '<div class="dialog-body" data-scroll="' + esc(data.name) + '">' + body + '</div>' +
    (data.error ? '<div class="form-error" role="alert">' + esc(data.error) + '</div>' : '') +
    (footer ? '<div class="dialog-foot">' + footer + '</div>' : '') + '</section>';
}
function footer(confirmLabel, action, {id = 'dialog-confirm', disabled = false, danger = false, prefix = '', cancel = 'Cancel'} = {}) {
  return (prefix ? '<div class="foot-context">' + prefix + '</div>' : '') +
    '<div class="foot-actions">' + btn(cancel, 'close-dialog', 'dialog-cancel') +
    btn(confirmLabel, action, id, {disabled, css: danger ? 'danger' : 'primary'}) + '</div>';
}
function monthGrid(key, date, min = null, max = null) {
  const focus = local(date || w.clock.today);
  const year = focus.getUTCFullYear();
  const month = focus.getUTCMonth() + (ui.menu?.monthOffset || 0);
  const first = new Date(Date.UTC(year, month, 1));
  const days = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  const caption = first.toLocaleDateString('en-US', {month: 'long', year: 'numeric', timeZone: 'UTC'});
  let body = '<div class="calendar-top">' + icon('‹', 'Previous month', 'calendar-month', 'month-back', {value: -1}) + '<strong>' + esc(caption) + '</strong>' +
    icon('›', 'Next month', 'calendar-month', 'month-forward', {value: 1}) + '</div><div class="calendar-days">';
  for (const day of ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa']) body += '<span>' + day + '</span>';
  for (let i = 0; i < first.getUTCDay(); i++) body += '<span></span>';
  for (let i = 1; i <= days; i++) {
    const ts = Date.UTC(year, month, i) / 1000 + 21600;
    body += (min && ts < min) || (max && ts > max)
      ? '<span class="unavailable">' + i + '</span>'
      : btn(i, 'choose', 'date-' + ts, {value: ts, key, css: 'calendar-day' + (ts === date ? ' chosen' : ''), attrs: 'aria-label="' + dateText(ts) + '"'});
  }
  return body + '</div>';
}
function calendarField(id, key, value, {bind = '', placeholder = 'MM/DD/YYYY'} = {}) {
  return '<div class="calendar-field">' + input(id, value, {bind, placeholder, attrs: 'maxlength="10"'}) +
    icon('▦', 'Open calendar', 'dropdown', id + '-calendar', {key}) + '</div>';
}
function calendarMenu(key, date, min = null, max = null) {
  return {html: monthGrid(key, date, min, max), css: 'calendar'};
}
function moneyField(id, value, bind) {
  return input(id, value, {attrs: 'inputmode="decimal" maxlength="9"', bind});
}
function optionButton(id, name, key, options = {}) {
  return dropdown(name, id, key, {...options, css: 'field-button ' + (options.css || '')});
}
function setFieldValidity(id, valid, message = '') {
  const control = $(id);
  if (!control) return;
  control.setAttribute('aria-invalid', String(!valid));
  if (valid) control.removeAttribute('title');
  else control.setAttribute('title', message);
}

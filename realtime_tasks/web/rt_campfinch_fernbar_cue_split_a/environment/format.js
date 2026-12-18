export const EQUIPMENT = ['Tent', 'RV', 'Trailer', 'Pickup Camper', 'Pop up', 'Camper Van', 'Fifth Wheel'];
export const STATUS = {A: 'Available', R: 'Reserved', X: 'Not Available', W: 'Walk-up Only', N: 'Not Yet Released'};
export const SITE_TYPE = {standard: 'Standard Nonelectric', tent: 'Tent Only Nonelectric', rv: 'RV Nonelectric', double: 'Double Nonelectric', group: 'Group Nonelectric'};
export const DAY = 86400;
export const firstCamp = 'stillneedle';
export const ticketFacility = 'rimeglass';
export const paths = new URL('./assets/', import.meta.url);
export const asset = name => new URL(name, paths).pathname;
export const photo = name => asset(`${name}.webp`);
export const escape = input => String(input ?? '').replace(/[&<>"']/g, letter => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[letter]);
export const $ = name => document.getElementById(name);
export const iso = seconds => new Date(seconds * 1000).toISOString().slice(0, 10);
export const seconds = day => Date.parse(day + 'T00:00:00Z') / 1000;
export const shift = (day, count) => iso(seconds(day) + count * DAY);
export const delta = (day, origin) => Math.round((seconds(day) - seconds(origin)) / DAY);
export function localTime(day, hour, zone = 'pacific') {
  const year = day.slice(0, 4);
  const firstSunday = start => shift(start, (7 - new Date(seconds(start) * 1000).getUTCDay()) % 7);
  const first = firstSunday(`${year}-03-08`), last = firstSunday(`${year}-11-01`);
  const summer = (day > first || day === first && hour >= 2) && (day < last || day === last && hour < 2);
  return seconds(day) + (hour + (zone === 'pacific' ? 8 : 7) - Number(summer)) * 3600;
}
export function localDay(timestamp, zone = 'pacific') {
  const day = iso(timestamp);
  return timestamp < localTime(day, 0, zone) ? shift(day, -1) : day;
}
export const clockText = seconds => new Date(seconds * 1000).toISOString().slice(11, 19);
export const countdown = value => [Math.floor(value / 60), value % 60].map(n => String(n).padStart(2, '0')).join(':');
export const money = cents => new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'}).format(cents / 100);
export const numeric = n => new Intl.NumberFormat('en-US').format(n);
const dateText = (day, options) => new Intl.DateTimeFormat('en-US', {...options, timeZone: 'UTC'}).format(new Date(seconds(day) * 1000));
export const dayText = day => dateText(day, {weekday: 'short', month: 'short', day: 'numeric', year: 'numeric'});
export const longDate = day => dateText(day, {month: 'long', day: 'numeric', year: 'numeric'});
export const month = day => dateText(day, {month: 'long'});
export const weekday = day => dateText(day, {weekday: 'short'});
export const shortDate = day => day ? dateText(day, {month: 'numeric', day: 'numeric', year: '2-digit'}) : '';
export const inputDate = day => day ? dateText(day, {month: '2-digit', day: '2-digit', year: 'numeric'}) : '';
export function parseDate(input) {
  const value = input.trim();
  const us = value.match(/^(\d\d?)\s*\/\s*(\d\d?)\s*\/\s*(\d{4})$/);
  const candidate = us ? `${us[3]}-${us[1].padStart(2, '0')}-${us[2].padStart(2, '0')}` : value;
  return /^\d{4}-\d\d-\d\d$/.test(candidate) && Number.isFinite(seconds(candidate)) && iso(seconds(candidate)) === candidate ? candidate : '';
}
export const hour = value => `${value % 12 || 12}:00 ${value < 12 ? 'AM' : 'PM'}`;
export const windowText = (ticket, slot) => {
  if (slot == null) return 'Any entry window';
  const times = ticket.windows[slot];
  return `${hour(times[0])} – ${hour(times[1])}`;
};
export const icon = (name, className = '') => `<span class="icon ${className}" style="--icon:url('${asset('icons/' + name + '.svg')}')" aria-hidden="true"></span>`;
export const img = (name, alt, className = '') => `<img src="${photo(name)}" alt="${escape(alt)}" class="${className}">`;
export const button = (label, id, className = '', attrs = '') => `<button type="button" ${id ? `id="${id}"` : ''} class="${className}" ${attrs}>${label}</button>`;
export const square = (name, id, label, className = '', attrs = '') => button(icon(name), id, `square ${className}`, `aria-label="${label}" title="${label}" ${attrs}`);
export const navigate = (label, route, id = '', attrs = '') => button(label, id, 'link', `data-nav="${route}" ${attrs}`);
export const disable = flag => flag ? 'disabled' : '';
export const field = (id, label, value = '', options = '') => `<label class="field" for="${id}"><span>${label}</span><input id="${id}" value="${escape(value)}" autocomplete="off" ${options}></label>`;
export const required = '<em aria-hidden="true">*</em>';
export const divider = '<span class="divider" aria-hidden="true"></span>';

import {
  $, DAY, EQUIPMENT, button, clockText, countdown, dayText, delta, escape as e, firstCamp, icon,
  inputDate, iso, localDay, localTime, parseDate, shift, square, ticketFacility, windowText,
} from './format.js';
import {
  accountButtons, availability, campTab, campground, campsite, confirmation, lineTitle, orderDetails,
  payment, profile, publisher, search, searchResults, shoppingCart, ticketPage, ticketWindows, timedOverview,
} from './render.js';
import {dialog} from './dialogs.js';
import {refreshScrollbar} from './scrollbar.js';
import {paintReceiptCodes} from './receipt-code.js';
import {
  buildSort, chooseNight, filteredSites, fits, matrixKey, nightsAvailable, refreshMatrix, sortOptions,
} from './matrix.js';

const STALE_MESSAGE = 'This view is out of date. Review the current state and try again.';
const CONTACT_FIELDS = ['first', 'last', 'email', 'phone', 'postal', 'international'];
const emptyFilters = () => ({people: 0, accessible: false, online: false, length: 0, equipment: []});
const emptyCard = () => ({name: '', number: '', security: '', month: null, year: null});
const pastViews = ['details', 'cart', 'payment', 'confirmation', 'reservations', 'alerts'];
let world, over = false, pending = false, state;

function initialView() {
  const start = world.initial;
  const first = start.view === 'details' ? world.cart[0] : null;
  return {
    view: start.view, facility: start.facility || firstCamp, ticket: start.ticket, date: start.display_date,
    from: '', to: '', query: '', bookingType: 'All Booking', filters: emptyFilters(), searchFilters: emptyFilters(),
    searchSort: 'Distance', sort: sortOptions[0], sortDay: '', sortedSites: new Map(), list: false, expanded: false,
    mapSite: null, sitePage: 0, siteSearch: '', selection: null, tight: false, mapZoom: 1,
    mapLayer: 'street', mapTilt: false, mapLabels: true, mapFull: false,
    site: `${start.facility || firstCamp}-044`, ticketDate: '', ticketSlot: null, rates: false, readMore: false,
    edit: null, item: first?.id || null, contact: first ? {...first.contact} : null,
    contactError: '', groupSize: first?.size || 1, sameGroup: false, showHold: false,
    method: 'saved', card: null, cardForm: emptyCard(), paymentReview: false,
    popup: null, menu: null, dismissed: new Set(), mediaIndex: 0, past: false, reservationPage: 0,
  };
}

function viewFacility() {
  return world.facilities[state.facility];
}

function activeLine() {
  return world.cart.find(item => item.id === state.item);
}

function validDate(day) {
  if (!day) return false;
  const index = delta(day, world.calendar_start);
  return index >= 0 && index < world.calendar_days;
}

function displayedDate(day) {
  if (!day || day < world.calendar_start) return world.calendar_start;
  const last = shift(world.calendar_start, world.calendar_days - 1);
  return day > last ? last : day;
}

function makeMenu() {
  const modal = $('header-menu-items');
  if (modal) modal.remove();
  if (!state.menu) return;
  const anchor = $({navigation: 'nav-menu', account: 'account-menu', notices: 'notice-menu'}[state.menu]);
  if (!anchor) return;
  const menu = document.createElement('div');
  menu.id = 'header-menu-items';
  menu.className = `header-menu menu-${state.menu}`;
  if (state.menu === 'navigation') {
    menu.innerHTML = button('Camping', 'nav-camping', 'link', 'data-nav="campground"') +
      button('Timed Entry', 'nav-timed', 'link', 'data-nav="timed"') +
      button('Search', 'nav-search', 'link', 'data-nav="search"');
  } else if (state.menu === 'account') {
    menu.innerHTML = button('Reservations', 'account-reservations', 'link', 'data-nav="reservations"') +
      button('Availability Alerts', 'account-alerts', 'link', 'data-nav="alerts"') +
      button('Log Out', 'log-out', 'link');
  } else {
    menu.innerHTML = '<h3>Availability alerts</h3>' + world.notifications.slice(-4).reverse().map(notice =>
      button(`${e(world.facilities[notice.listing]?.name || world.ticket_types[notice.listing].name)}<span>${dayText(notice.date)}</span>`,
        '', 'link', `data-notice="${notice.id}"`)).join('');
  }
  anchor.parentElement.append(menu);
  anchor.setAttribute('aria-expanded', 'true');
}

function closeMenu() {
  $('header-menu-items')?.remove();
  for (const id of ['nav-menu', 'account-menu', 'notice-menu']) $(id)?.setAttribute('aria-expanded', 'false');
  state.menu = null;
}

function toggleMenu(name) {
  if (state.menu === name) closeMenu();
  else {
    closeMenu();
    state.menu = name;
    makeMenu();
  }
}

function renderHeader() {
  const full = ['campground', 'site', 'timed', 'ticket', 'search'].includes(state.view);
  const banner = publisher(full);
  if ($('publisher').innerHTML !== banner) $('publisher').innerHTML = banner;
  const header = $('header-account');
  const key = JSON.stringify([world.account?.id, world.notifications.length > 0, world.clock.hold_seconds != null]);
  if (header.dataset.key !== key) {
    header.innerHTML = accountButtons(world);
    header.dataset.key = key;
    if (state.menu) makeMenu();
  }
  const clock = $('header-clock');
  clock.hidden = !world.account;
  const timed = ['timed', 'ticket'].includes(state.view);
  const day = localDay(world.clock.now, timed ? 'mountain' : 'pacific');
  clock.innerHTML = world.account ? `<span class="clock-day">${dayText(day)} · ${timed ? 'MT' : 'PT'}</span>
    <span title="Campfinch clock (UTC)">${clockText(world.clock.now)} <small>UTC</small></span>` : '';
  $('overlay').classList.toggle('live-hold', world.clock.hold_seconds != null);
  $('overlay').classList.toggle('publisher-shown', full);
  const hold = $('hold-clock');
  if (hold) {
    const value = world.clock.hold_seconds;
    hold.hidden = value == null;
    if (value != null) {
      hold.innerHTML = `<span aria-hidden="true">◷</span> ${countdown(value)}`;
      hold.dataset.low = String(value <= 120);
      hold.setAttribute('aria-label', `Cart hold, ${countdown(value)} remaining`);
    }
  }
}

function renderSession() {
  const banner = $('session-ended');
  banner.hidden = !over;
  if (over) {
    banner.textContent = runtime.state.phase === 'resolved' ? 'Session complete' : 'Session ended';
    $('app').inert = true;
    $('masthead').inert = true;
    $('publisher').inert = true;
    $('overlay').inert = true;
  } else {
    $('app').inert = false;
    $('masthead').inert = false;
    $('publisher').inert = false;
    $('overlay').inert = false;
  }
}

function renderAnnouncement() {
  const target = $('announcement');
  const notice = world.notifications.at(-1);
  const shown = !over && notice && !state.dismissed.has(notice.id);
  target.hidden = !shown;
  if (!shown || target.dataset.notice === notice.id) return;
  target.dataset.notice = notice.id;
  const place = notice.kind === 'camp' ? world.facilities[notice.listing].name : world.ticket_types[notice.listing].name;
  const site = world.sites.find(row => row.id === notice.site);
  target.innerHTML = `<div class="container announcement-inner">${icon('bell')}<div><strong>Availability Alert</strong>
    <span>${e(place)}${site ? ' · Site ' + site.number : ''} · ${dayText(notice.date)}</span>
    <span>Sent to ${notice.audience} visitors</span></div>
    ${button('View Availability', 'open-alert-inventory', 'outline', `data-notice="${notice.id}"`)}
    ${square('close', 'dismiss-notice', 'Dismiss notification', 'plain')}</div>`;
}

function renderPopup() {
  const overlay = $('overlay');
  if (!state.popup) {
    overlay.hidden = true;
    $('shell').inert = false;
    document.body.classList.remove('modal-open', 'login-open');
    overlay.replaceChildren();
    return;
  }
  $('shell').inert = true;
  document.body.classList.add('modal-open');
  document.body.classList.toggle('login-open', state.popup.type === 'login');
  overlay.hidden = false;
  overlay.innerHTML = dialog(world, state, state.popup);
  overlay.firstElementChild.focus({preventScroll: true});
  validatePopup();
}

function showPopup(type, values = {}) {
  hideFeedback();
  closeMenu();
  state.popup = {type, ...values};
  renderPopup();
}

function closePopup() {
  state.popup = null;
  renderPopup();
}

function searchMatches() {
  const letters = state.query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const {searchFilters: filters} = state;
  const needsCamping = Boolean(filters.people || filters.length || filters.equipment.length || filters.accessible);
  const campsites = new Map();
  for (const site of world.sites) {
    if (!fits(site, filters) || (filters.online && !/[ARN]/.test(world.calendar[site.id]))) continue;
    const wanted = state.from && state.to ? delta(state.to, state.from) : 0;
    if (wanted > 0 && !nightsAvailable(world, site.id, state.from, wanted)) continue;
    campsites.set(site.facility, (campsites.get(site.facility) || 0) + 1);
  }
  const rows = Object.values(world.facilities).filter(facility => {
    const match = [facility.name, facility.park, facility.region, facility.description].join(' ').toLowerCase();
    if (!letters.every(word => match.includes(word))) return false;
    if (facility.kind === 'camp') return state.bookingType !== 'Timed Entry' && campsites.has(facility.id);
    return state.bookingType !== 'Camping' && !needsCamping;
  });
  if (state.searchSort === 'Name') rows.sort((a, b) => a.name.localeCompare(b.name));
  if (state.searchSort === 'Rating') rows.sort((a, b) => b.rating - a.rating);
  if (state.searchSort === 'Distance') rows.sort((a, b) => a.distance - b.distance);
  return rows;
}

function patchSearch() {
  const target = $('search-results');
  if (!target) return;
  const facilities = searchMatches();
  $('results-count').textContent = `${facilities.length} ${facilities.length === 1 ? 'result' : 'results'}`;
  const html = searchResults(facilities);
  if (target.innerHTML !== html) target.innerHTML = html;
}

function patchTicket(force = false) {
  const target = $('ticket-windows');
  if (!target) return;
  const ticket = world.ticket_types[state.ticket];
  const stock = world.tickets[ticket.id][state.ticketDate];
  const open = state.ticketDate ? ticket.windows.map(([start]) => world.clock.now < localTime(state.ticketDate, start, 'mountain')) : [];
  const key = JSON.stringify([state.ticketDate, state.ticketSlot, stock, open]);
  if (force || target.dataset.key !== key) {
    target.innerHTML = ticketWindows(world, ticket, state);
    target.dataset.key = key;
  }
  $('request-tickets').disabled = !stock || state.ticketSlot == null || !stock.available[state.ticketSlot] || !open[state.ticketSlot];
}

function paintMain(reset = false) {
  const target = $('app');
  let html = '';
  const facility = viewFacility();
  switch (state.view) {
    case 'campground': html = campground(world, facility, state); break;
    case 'availability': html = availability(world, facility, state); break;
    case 'seasons':
    case 'rules':
    case 'facility':
    case 'reviews': html = campTab(world, facility, state); break;
    case 'site': html = campsite(world, facility, world.sites.find(row => row.id === state.site) || world.sites.find(row => row.facility === facility.id), state); break;
    case 'timed': html = timedOverview(world, world.facilities[ticketFacility]); break;
    case 'ticket': html = ticketPage(world, world.ticket_types[state.ticket], state); break;
    case 'search': html = search(world, state, searchMatches()); break;
    case 'details': html = activeLine() ? orderDetails(world, activeLine(), state) : shoppingCart(world); break;
    case 'cart': html = shoppingCart(world); break;
    case 'payment': html = world.cart.length && world.account ? payment(world, state) : shoppingCart(world); break;
    case 'confirmation': html = confirmation(world); break;
    case 'reservations':
    case 'alerts': html = profile(world, state); break;
  }
  target.innerHTML = html;
  target.dataset.view = state.view;
  refreshScrollbar(state.view, state.tight);
  renderHeader();
  renderAnnouncement();
  if (state.view === 'availability') {
    refreshMatrix(world, state, true);
    target.dataset.matrix = matrixKey(world, state);
  }
  if (state.view === 'ticket') patchTicket(true);
  if (state.view === 'details') validateContact();
  if (state.view === 'payment') validateNewCard();
  if (state.view === 'confirmation') paintReceiptCodes(target);
  renderSession();
  if (reset) window.scrollTo({top: 0, left: 0, behavior: 'instant'});
}

function navigate(view, reset = true) {
  if (state.popup) closePopup();
  closeMenu();
  hideFeedback();
  if (!world.account && ['reservations', 'alerts', 'cart', 'payment', 'details'].includes(view)) {
    showPopup('login');
    return;
  }
  state.view = view;
  state.readMore = false;
  state.mediaIndex = 0;
  paintMain(reset);
  if (reset && view === 'seasons') window.scrollTo({top: 80, left: 0, behavior: 'instant'});
}

function paint(payload) {
  const prior = world;
  world = payload.world;
  over = payload.phase !== 'active' || payload.can_act === false;
  if (!state) {
    state = initialView();
    paintMain(true);
    return;
  }
  renderHeader();
  renderAnnouncement();
  renderSession();
  if (state.view === 'availability') {
    const region = $('app');
    const key = matrixKey(world, state);
    if (region.dataset.matrix !== key) {
      region.dataset.matrix = key;
      refreshMatrix(world, state);
    }
  } else if (state.view === 'ticket') {
    patchTicket();
  } else if (state.view === 'search') {
    patchSearch();
  } else if (state.view === 'seasons' && !state.rates && prior.calendar !== world.calendar) {
    // Change the booking window text when the actual date or release boundary changes.
    const current = $('seasons-content');
    const node = document.createElement('template');
    node.innerHTML = campTab(world, viewFacility(), state);
    const next = node.content.querySelector('#seasons-content');
    if (current && current.innerHTML !== next?.innerHTML) current.replaceWith(next);
  }
  if (pending || !prior) return;
  if (state.popup?.type === 'hold' && !world.cart.some(item => item.id === state.popup.item)) {
    closePopup();
    feedback('This hold expired. Select new dates to try again.');
  }
  if (state.view === 'availability' && state.edit?.item && !world.cart.some(item => item.id === state.edit.item)) {
    state.edit = null;
    state.selection = null;
    paintMain();
    feedback('This hold expired. Select new dates to try again.');
  }
  const lostItem = state.view === 'details' && !activeLine();
  const lostCart = state.view === 'payment' && !world.cart.length;
  if (lostItem || lostCart) navigate('cart');
  else if (['cart', 'reservations', 'alerts'].includes(state.view)) {
    const key = state.view === 'cart' ? 'cart' : state.view;
    if (JSON.stringify(prior[key]) !== JSON.stringify(world[key])) paintMain();
  }
}

const runtime = new RealtimeRuntime({
  scenario: window.__taskBootstrap.v0, episode: window.__taskBootstrap.v1, onState: paint,
}).start();
window.addEventListener('pagehide', () => runtime.stop(), {once: true});

async function send(command) {
  const id = runtime.newCommandId();
  let result = await runtime.command(command, id);
  for (let attempt = 0; attempt < 2 && result?.ok === false && result.error === STALE_MESSAGE; attempt++) {
    document.querySelector('#rt-toasts .rt-toast:last-child')?.remove();
    try { await runtime.poll(); } catch { return result; }
    result = await runtime.command(command, id);
  }
  return result;
}

let feedbackTimeout;
function feedback(text, good = false) {
  const target = state.popup ? $('dialog-error') : $('inline-feedback');
  if (!target) return;
  target.hidden = false;
  target.textContent = text;
  target.classList.toggle('good', good);
  clearTimeout(feedbackTimeout);
  if (target.id === 'inline-feedback') feedbackTimeout = setTimeout(() => { target.hidden = true; }, 6500);
}

function hideFeedback() {
  const target = $('inline-feedback');
  target.hidden = true;
  if ($('dialog-error')) $('dialog-error').hidden = true;
}

async function commit(command, done) {
  if (over || pending) return;
  hideFeedback();
  pending = true;
  document.body.classList.add('request-pending');
  try {
    const result = await send(command);
    if (result?.ok) done?.(result);
    else feedback(result?.error || 'The request could not be completed. Please try again.');
  } finally {
    pending = false;
    document.body.classList.remove('request-pending');
  }
}

function contactError(contact) {
  if (!contact.first || !contact.last) return 'Enter the group leader’s first and last name.';
  if (!/^[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+$/.test(contact.email)) return 'Enter a valid email address.';
  const digits = contact.phone.replace(/\D/g, '');
  if (!/^[+0-9(). -]+$/.test(contact.phone) ||
      !(contact.international ? digits.length >= 7 && digits.length <= 15 : digits.length === 10 || /^1\d{10}$/.test(digits))) {
    return 'Enter a valid phone number.';
  }
  if (!(contact.international ? /^[\p{L}\p{N}_ -]{1,16}$/u : /^\d{5}(?:-\d{4})?$/).test(contact.postal)) return 'Enter a valid postal code.';
  return '';
}

function validateContact() {
  if (!$('proceed-cart') || !state.contact) return;
  const max = world.sites.find(row => row.id === activeLine()?.site)?.people || 1;
  if ($('size-minus')) $('size-minus').disabled = state.groupSize <= 1;
  if ($('size-plus')) $('size-plus').disabled = state.groupSize >= max;
  const message = contactError(state.contact);
  $('proceed-cart').disabled = Boolean(message);
  const error = $('contact-error');
  if (error) {
    error.hidden = !state.contactError || !message;
    error.textContent = message;
  }
}

const val = id => $(id)?.value.trim() || '';
const checked = id => Boolean($(id)?.checked);
const intField = id => /^\d{1,2}$/.test(val(id)) ? Number(val(id)) : val(id) ? NaN : 0;
const validEmail = value => /^[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+$/.test(value);

function submitLogin() {
  const email = $('login-email');
  const password = $('login-password');
  const emailInvalid = !validEmail(email.value.trim());
  const passwordMissing = !password.value.trim();
  email.setAttribute('aria-invalid', String(emailInvalid));
  password.setAttribute('aria-invalid', String(passwordMissing));
  if (emailInvalid || passwordMissing) {
    feedback(emailInvalid ? 'Enter a valid email address.' : 'Enter your password.');
    (emailInvalid ? email : password).focus();
    return;
  }
  commit({operation: 'log_in', email: email.value.trim(), password: password.value}, () => { closePopup(); paintMain(); });
}

function validatePopup() {
  if (!state.popup) return;
  const type = state.popup.type;
  if (type === 'signup') $('signup-submit').disabled = !validEmail(val('account-email')) || !val('account-first') || !val('account-last') || val('account-password').length < 8;
  if (type === 'alert') {
    const start = parseDate(val('alert-from')), end = parseDate(val('alert-to')) || start;
    const day = localDay(world.clock.now, state.popup.scope === 'camp' ? 'pacific' : 'mountain');
    const people = intField('alert-size'), length = intField('alert-length');
    const ticket = world.ticket_types[state.ticket];
    const invalid = !validDate(start) || start < day || !validDate(end) || end < start ||
      val('alert-to') && !parseDate(val('alert-to')) ||
      (state.popup.scope === 'camp' ? people < 1 || people > 30 || !Number.isFinite(people) || !Number.isFinite(length) || length > 60
        : start < ticket.first || start > ticket.last);
    $('save-alert').disabled = Boolean(invalid);
    if ($('alert-length')) {
      $('alert-length').disabled = !state.popup.equipment || state.popup.equipment === 'Tent';
      if ($('alert-length').disabled) $('alert-length').value = '';
    }
  }
  if (type === 'filters') {
    const length = $('filter-length');
    length.disabled = !EQUIPMENT.some((name, i) => name !== 'Tent' && checked(`filter-equipment-${i}`));
    if (length.disabled) length.value = '';
    const people = intField('filter-people'), vehicle = intField('filter-length');
    $('apply-filters').disabled = !Number.isFinite(people) || people > 30 || !Number.isFinite(vehicle) || vehicle > 60;
  }
}

function validateNewCard() {
  const target = $('payment-next');
  if (!target) return;
  if (state.method === 'saved') {
    target.disabled = !state.card;
    return;
  }
  const card = state.cardForm;
  const number = card.number.replace(/[ -]/g, '');
  const digits = [...number].reverse();
  const sum = digits.reduce((acc, digit, index) => acc + (index % 2 ? 2 * digit - (digit > 4 ? 9 : 0) : Number(digit)), 0);
  const current = iso(world.clock.now).slice(0, 7);
  target.disabled = card.name.trim().length < 2 || !/^\d{13,19}$/.test(number) || !sum || sum % 10 !== 0 ||
    !card.month || !card.year || `${card.year}-${String(card.month).padStart(2, '0')}` < current || !/^\d{3,4}$/.test(card.security);
}

function openDetails(item) {
  state.item = item.id;
  state.contact = {...item.contact};
  state.groupSize = item.size;
  state.contactError = '';
  state.sameGroup = false;
  state.showHold = false;
  navigate('details');
}

function openPayment() {
  state.paymentReview = false;
  state.card = world.account.wallet[0]?.id || null;
  state.method = state.card ? 'saved' : 'new';
  state.cardForm = emptyCard();
  navigate('payment');
}

function openSite(identifier) {
  state.site = identifier;
  const site = world.sites.find(row => row.id === identifier);
  if (site) state.facility = site.facility;
  navigate('site');
}

function openFacility(identifier) {
  if (identifier === ticketFacility) navigate('timed');
  else {
    if (state.facility !== identifier) {
      state.siteSearch = '';
      state.sort = sortOptions[0];
      state.filters = emptyFilters();
      state.sitePage = 0;
    }
    state.facility = identifier;
    state.edit = null;
    state.selection = null;
    state.mapSite = null;
    state.tight = false;
    navigate('campground');
  }
}

function openNotice(id) {
  const item = world.notifications.find(notice => notice.id === id);
  if (!item) return;
  state.dismissed.add(id);
  if (item.kind === 'ticket') {
    state.ticket = item.listing;
    state.ticketDate = item.date;
    state.ticketSlot = null;
    navigate('ticket');
  } else {
    state.facility = item.listing;
    state.from = item.date;
    state.to = shift(item.date, item.nights);
    state.date = item.date;
    state.selection = null;
    state.tight = false;
    state.siteSearch = '';
    state.sitePage = 0;
    state.mapSite = null;
    navigate('availability');
  }
}

function openCalendar(scope) {
  const isTicket = scope === 'ticket';
  const from = isTicket ? state.ticketDate : state.from;
  const ticket = world.ticket_types[state.ticket];
  const start = isTicket && !from
    ? displayedDate(ticket.first < world.calendar_start ? world.calendar_start : ticket.first)
    : from || state.date;
  showPopup('calendar', {scope, month: start.slice(0, 7) + '-01', from,
    to: isTicket ? '' : state.to, ticket: state.ticket});
}

function chooseCalendarDate(day) {
  const popup = state.popup;
  if (popup.scope === 'ticket') {
    popup.from = day;
  } else if (!popup.from || popup.to || popup.from >= day) {
    popup.from = day;
    popup.to = '';
  } else {
    popup.to = day;
  }
  renderPopup();
}

function applyCalendar() {
  const {scope, from, to} = state.popup;
  closePopup();
  if (scope === 'ticket') {
    state.ticketDate = from;
    state.ticketSlot = null;
    $('ticket-date').value = inputDate(from);
    patchTicket(true);
  } else {
    state.from = from;
    state.to = to;
    state.date = from;
    state.sitePage = 0;
    state.selection = null;
    paintMain();
  }
}

function modifyLine(item, reservation) {
  state.edit = reservation ? {reservation: item.id} : {item: item.id};
  state.facility = item.facility;
  state.date = displayedDate(item.date);
  state.from = '';
  state.to = '';
  state.siteSearch = '';
  state.sitePage = 0;
  state.selection = null;
  state.mapSite = null;
  navigate('availability');
}

function attemptHold() {
  if (!state.selection) return;
  if (!world.account) {
    if (state.tight) window.scrollTo({top: 0, left: 0, behavior: 'instant'});
    showPopup('login');
    return;
  }
  if (state.edit?.reservation) {
    showPopup('change-booking');
    return;
  }
  const edit = state.edit;
  const command = edit ? {operation: 'modify_campsite', item: edit.item, ...state.selection}
    : {operation: 'add_campsite', ...state.selection};
  commit(command, () => {
    const item = edit ? world.cart.find(line => line.id === edit.item) : world.cart.at(-1);
    if (!item) return;
    state.edit = null;
    showPopup('hold', {item: item.id});
  });
}

function chooseCell(site, day) {
  if (!chooseNight(world, state, site, day)) return;
  if (!world.account && !state.tight) {
    state.tight = true;
    paintMain(true);
  } else {
    refreshMatrix(world, state, true);
    $('app').dataset.matrix = matrixKey(world, state);
  }
}

function resetSelection() {
  state.selection = null;
  state.mapSite = null;
  if (state.tight) {
    state.tight = false;
    paintMain(true);
  } else refreshMatrix(world, state, true);
}

function changeDates(amount) {
  state.date = displayedDate(shift(state.date, amount));
  refreshMatrix(world, state, true);
}

function nextAvailable() {
  const candidates = filteredSites(world, state);
  const from = Math.max(0, delta(state.date, world.calendar_start) + 1);
  const nights = state.from && state.to ? Math.max(1, delta(state.to, state.from)) : 1;
  for (let index = from; index < world.calendar_days; index++) {
    const day = shift(world.calendar_start, index);
    if (candidates.some(site => nightsAvailable(world, site.id, day, nights))) {
      state.date = day;
      refreshMatrix(world, state, true);
      return;
    }
  }
  feedback('No later dates are available for these sites and filters.');
}

function readFilterControls() {
  return {
    people: intField('filter-people'), length: intField('filter-length'), accessible: checked('filter-accessible'),
    online: checked('filter-online'), equipment: EQUIPMENT.filter((_, i) => checked(`filter-equipment-${i}`)),
  };
}

function applyFilters(clear) {
  const preferenceKey = state.popup.scope === 'site' ? 'filters' : 'searchFilters';
  state[preferenceKey] = clear ? emptyFilters() : readFilterControls();
  state.sitePage = 0;
  closePopup();
  paintMain();
}

function openAlert(scope) {
  if (!world.account) {
    showPopup('login');
    return;
  }
  showPopup('alert', {scope, equipment: state.filters.equipment[0] || '', slot: state.ticketSlot});
}

function addAlert() {
  const kind = state.popup.scope;
  const date = parseDate(val('alert-from'));
  const cmd = {
    operation: 'set_alert', kind, id: kind === 'camp' ? state.facility : state.ticket, date,
    end: parseDate(val('alert-to')) || date, people: kind === 'camp' ? intField('alert-size') : 1,
    equipment: kind === 'camp' ? state.popup.equipment : '', length: kind === 'camp' ? intField('alert-length') : 0,
    slot: kind === 'ticket' ? state.popup.slot : null,
  };
  commit(cmd, result => { closePopup(); feedback(result.message, true); });
}

function saveDetails() {
  const cmd = {operation: 'save_details', item: state.item, contact: state.contact, size: state.groupSize};
  if (state.sameGroup) cmd.same_group = true;
  commit(cmd, () => navigate('cart'));
}

function changeSize(diff) {
  const max = world.sites.find(row => row.id === activeLine()?.site)?.people || 1;
  state.groupSize = Math.min(max, Math.max(1, state.groupSize + diff));
  $('group-size').textContent = state.groupSize;
  validateContact();
}

function scrollSection(id) {
  $(id)?.scrollIntoView({block: 'start', behavior: 'instant'});
}

const action = {
  brand: () => openFacility(firstCamp),
  help: () => showPopup('help'),
  'timed-help': () => showPopup('help'),
  'publisher-info': () => showPopup('publisher'),
  'sign-in': () => showPopup('login'),
  'nav-menu': () => toggleMenu('navigation'),
  'account-menu': () => toggleMenu('account'),
  'notice-menu': () => toggleMenu('notices'),
  'cart-button': () => navigate('cart'),
  'log-out': () => commit({operation: 'log_out'}, () => {
    closeMenu();
    state.selection = null;
    state.ticketSlot = null;
    state.mapSite = null;
    state.tight = false;
    if (pastViews.includes(state.view)) navigate('availability');
    else paintMain();
  }),
  'sign-in-again': () => showPopup('login'),
  'dialog-close': closePopup,
  'signup-link': () => showPopup('signup'),
  'back-login': () => showPopup('login'),
  'forgot-password': () => showPopup('forgot'),
  'login-submit': submitLogin,
  'signup-submit': () => commit({operation: 'create_account', first: val('account-first'), last: val('account-last'),
    email: val('account-email'), password: $('account-password').value}, () => { closePopup(); paintMain(); }),
  'show-password': () => {
    const field = $('login-password');
    const reveal = field.type === 'password';
    field.type = reveal ? 'text' : 'password';
    $('show-password').setAttribute('aria-label', reveal ? 'Hide password' : 'Show password');
  },
  'dismiss-notice': () => { state.dismissed.add(world.notifications.at(-1)?.id); renderAnnouncement(); },
  'read-more': () => { state.readMore = !state.readMore; paintMain(); },
  'view-photos': () => { state.mediaIndex = 0; showPopup('photos'); },
  'gallery-prev': () => { state.mediaIndex = (state.mediaIndex + (state.view === 'campground' ? 2 : 1)) % (state.view === 'campground' ? 3 : 2); renderPopup(); },
  'gallery-next': () => { state.mediaIndex++; renderPopup(); },
  'photo-prev': () => { state.mediaIndex = (state.mediaIndex + (state.view === 'ticket' ? 6 : 1)) % (state.view === 'ticket' ? 7 : 2); paintMain(); },
  'photo-next': () => { state.mediaIndex = (state.mediaIndex + 1) % (state.view === 'ticket' ? 7 : 2); paintMain(); },
  coverage: () => showPopup('coverage'),
  'back-to-campground': () => navigate('availability'),
  'site-enter-dates': () => {
    state.siteSearch = world.sites.find(row => row.id === state.site)?.number || '';
    state.sitePage = 0;
    navigate('availability');
    $('camp-from').focus();
  },
  'available-tickets': () => scrollSection('timed-options'),
  'timed-need-to-know': () => scrollSection('timed-info'),
  'timed-booking-windows': () => scrollSection('timed-release'),
  'booking-windows': () => { state.rates = false; paintMain(); },
  'facility-rates': () => { state.rates = true; paintMain(); },
  'grid-mode': () => { state.list = false; paintMain(); },
  'list-mode': () => { state.list = true; paintMain(); },
  'matrix-top': () => { state.tight = false; paintMain(true); },
  'expand-table': () => { state.expanded = !state.expanded; state.sitePage = 0; paintMain(); },
  'camp-calendar': () => openCalendar('camp'),
  'ticket-calendar': () => openCalendar('ticket'),
  'calendar-prev': () => { state.popup.month = shift(state.popup.month, -1).slice(0, 7) + '-01'; renderPopup(); },
  'calendar-next': () => { state.popup.month = shift(state.popup.month, 32).slice(0, 7) + '-01'; renderPopup(); },
  'calendar-apply': applyCalendar,
  'sort-sites': () => showPopup('sort'),
  'site-filters': () => showPopup('filters', {scope: 'site'}),
  'search-filters': () => showPopup('filters', {scope: 'search'}),
  'apply-filters': () => applyFilters(false),
  'clear-filters': () => applyFilters(true),
  'sort-results': () => showPopup('search-sort'),
  'booking-type': () => showPopup('booking-type'),
  'previous-sites': () => { state.sitePage--; refreshMatrix(world, state, true); },
  'next-sites': () => { state.sitePage++; refreshMatrix(world, state, true); },
  'prior-days': () => changeDates(-5),
  'next-days': () => changeDates(5),
  'next-available': nextAvailable,
  'refresh-table': async () => {
    $('refresh-table')?.classList.add('refreshing');
    try { await runtime.poll(); } catch { feedback('Availability could not be refreshed. Try again.'); }
    finally { $('refresh-table')?.classList.remove('refreshing'); }
  },
  legend: () => showPopup('legend'),
  'matrix-alert': () => openAlert('camp'),
  'matrix-alert-icon': () => openAlert('camp'),
  'ticket-alert': () => openAlert('ticket'),
  'alert-slot': () => { $('alert-slot-options').hidden = !$('alert-slot-options').hidden; },
  'alert-equipment': () => { $('alert-equipment-options').hidden = !$('alert-equipment-options').hidden; },
  'save-alert': addAlert,
  'clear-selection': resetSelection,
  'remove-selection': resetSelection,
  'add-to-cart': attemptHold,
  'close-map-card': () => { state.mapSite = null; refreshMatrix(world, state, true); },
  'map-zoom-in': () => { state.mapZoom = Math.min(2, state.mapZoom + .25); refreshMatrix(world, state); },
  'map-zoom-out': () => { state.mapZoom = Math.max(.75, state.mapZoom - .25); refreshMatrix(world, state); },
  'map-reset': () => { state.mapZoom = 1; state.mapSite = null; state.mapTilt = false; paintMain(); },
  'map-north': () => { state.mapTilt = false; paintMain(); },
  'map-tilt': () => { state.mapTilt = !state.mapTilt; paintMain(); },
  'map-enlarge': () => { state.mapFull = !state.mapFull; paintMain(); },
  'map-street': () => { state.mapLayer = 'street'; refreshMatrix(world, state); },
  'map-satellite': () => { state.mapLayer = 'satellite'; refreshMatrix(world, state); },
  'map-layers': () => showPopup('map-layers'),
  'map-layers-apply': () => { state.mapLabels = checked('map-labels'); closePopup(); refreshMatrix(world, state); },
  'hold-proceed': () => {
    const line = world.cart.find(item => item.id === state.popup.item);
    if (line) openDetails(line);
  },
  'cancel-edit': () => {
    const edit = state.edit;
    state.edit = null;
    state.selection = null;
    if (edit.reservation) navigate('reservations');
    else {
      const line = world.cart.find(item => item.id === edit.item);
      if (line) openDetails(line);
      else navigate('cart');
    }
  },
  'request-tickets': () => {
    if (!world.account) { showPopup('login'); return; }
    commit({operation: 'request_ticket', ticket: state.ticket, date: state.ticketDate, slot: state.ticketSlot},
      () => { const item = world.cart.at(-1); if (item) openDetails(item); });
  },
  'show-hold-details': () => { state.showHold = !state.showHold; paintMain(); },
  'details-modify': () => { const item = activeLine(); if (item) modifyLine(item, false); },
  'size-minus': () => changeSize(-1),
  'size-plus': () => changeSize(1),
  'proceed-cart': saveDetails,
  'order-fees': () => showPopup('fees'),
  'continue-shopping': () => {
    if (world.cart.at(-1)?.kind === 'ticket') navigate('ticket');
    else {
      state.selection = null;
      state.mapSite = null;
      navigate('availability');
    }
  },
  'proceed-payment': openPayment,
  'return-cart': () => navigate('cart'),
  'new-card': () => { state.method = 'new'; paintMain(); },
  'card-month': () => showPopup('month'),
  'card-year': () => showPopup('year'),
  'payment-next': () => { state.paymentReview = true; paintMain(true); },
  'edit-payment': () => { state.paymentReview = false; paintMain(true); },
  'place-order': () => commit({operation: 'pay', method: state.method,
    card: state.method === 'saved' ? state.card : state.cardForm}, () => {
    state.cardForm = emptyCard();
    navigate('confirmation');
  }),
  'view-reservations': () => navigate('reservations'),
  'upcoming-reservations': () => { state.past = false; state.reservationPage = 0; paintMain(); },
  'past-reservations': () => { state.past = true; state.reservationPage = 0; paintMain(); },
  'past-previous': () => { state.reservationPage--; paintMain(); },
  'past-next': () => { state.reservationPage++; paintMain(); },
  'start-booking-change': () => {
    const item = world.reservations.find(row => row.id === state.popup.reservation);
    if (item) modifyLine(item, true);
  },
  'start-booking-cancel': () => showPopup('cancel-booking', {reservation: state.popup.reservation}),
  'keep-booking': () => showPopup('booking', {reservation: state.popup.reservation}),
  'confirm-booking-cancel': () => commit({operation: 'cancel_booking', reservation: state.popup.reservation},
    result => { closePopup(); paintMain(); feedback(result.message, true); }),
  'confirm-booking-change': () => commit({operation: 'change_booking', reservation: state.edit.reservation, ...state.selection}, result => {
    state.edit = null;
    state.selection = null;
    navigate('reservations');
    feedback(result.message, true);
  }),
};

function removeCartItem(id) {
  commit({operation: 'remove_item', item: id}, result => {
    navigate('cart');
    feedback(result.message, true);
  });
}

function changeSort(sort, day = '') {
  state.sort = sort;
  state.sortDay = day;
  state.sitePage = 0;
  buildSort(world, state);
  closePopup();
  refreshMatrix(world, state, true);
}

function handleAttribute(target) {
  const data = target.dataset;
  if (data.nav) {
    if (data.query) {
      state.query = data.query;
      state.bookingType = 'All Booking';
      state.searchFilters = emptyFilters();
    }
    navigate(data.nav);
  } else if (data.openFacility) openFacility(data.openFacility);
  else if (data.ticketPage) {
    state.ticket = data.ticketPage;
    state.ticketDate = '';
    state.ticketSlot = null;
    navigate('ticket');
  } else if (data.siteDetails) openSite(data.siteDetails);
  else if (data.mapSite) {
    state.mapSite = data.mapSite;
    refreshMatrix(world, state, true);
  } else if (data.cellSite) chooseCell(data.cellSite, data.cellDate);
  else if (data.sortTable) changeSort(data.sortTable);
  else if (data.sortDay) changeSort('Availability, Date Range', data.sortDay);
  else if (data.siteSort != null) changeSort(sortOptions[data.siteSort]);
  else if (data.searchSort != null) {
    state.searchSort = ['Distance', 'Rating', 'Name'][data.searchSort];
    closePopup();
    paintMain();
  } else if (data.bookingChoice != null) {
    state.bookingType = ['All Booking', 'Camping', 'Timed Entry'][data.bookingChoice];
    closePopup();
    paintMain();
  } else if (data.favorite) {
    if (!world.account) showPopup('login');
    else commit({operation: 'favorite', id: data.favorite}, () => paintMain());
  } else if (data.calendarDay) chooseCalendarDate(data.calendarDay);
  else if (data.slot != null) {
    state.ticketSlot = Number(data.slot);
    patchTicket(true);
  } else if (data.alertSlot != null) {
    state.popup.slot = data.alertSlot === 'any' ? null : Number(data.alertSlot);
    $('alert-slot').textContent = windowText(world.ticket_types[state.ticket], state.popup.slot);
    $('alert-slot-options').hidden = true;
  } else if (data.alertEquipmentChoice != null) {
    state.popup.equipment = EQUIPMENT[Number(data.alertEquipmentChoice) - 1] || '';
    $('alert-equipment').textContent = state.popup.equipment || 'Any equipment';
    $('alert-equipment-options').hidden = true;
    validatePopup();
  } else if (data.notice) openNotice(data.notice);
  else if (data.remove) removeCartItem(data.remove);
  else if (data.modifyCart) {
    const line = world.cart.find(line => line.id === data.modifyCart);
    if (line) openDetails(line);
  } else if (data.card) {
    state.method = 'saved';
    state.card = data.card;
    paintMain();
  } else if (data.cardMonth != null || data.cardYear != null) {
    if (data.cardMonth != null) state.cardForm.month = Number(data.cardMonth) + 1;
    else state.cardForm.year = Number(iso(world.clock.now).slice(0, 4)) + Number(data.cardYear);
    closePopup();
    paintMain();
  } else if (data.booking) showPopup('booking', {reservation: data.booking});
  else if (data.image != null) { state.mediaIndex = Number(data.image); paintMain(); }
}

document.addEventListener('click', event => {
  if (!state || over) return;
  const target = event.target.closest('button');
  if (!target) {
    if (!event.target.closest('.header-menu')) closeMenu();
    if (event.target === $('overlay')) closePopup();
    return;
  }
  if (!['nav-menu', 'account-menu', 'notice-menu'].includes(target.id) && !target.closest('.header-menu')) closeMenu();
  if (action[target.id]) action[target.id]();
  else handleAttribute(target);
});

document.addEventListener('pointermove', event => {
  const photos = event.target.closest('.ticket-media, .site-photo');
  if (photos) photos.classList.add('photo-hover');
});

function updateDate(field) {
  const day = parseDate(field.value);
  const valid = validDate(day);
  const badlyFormatted = Boolean(field.value) && !valid && field.value.length >= 8;
  field.setAttribute('aria-invalid', String(badlyFormatted));
  if (field.id === 'ticket-date') {
    state.ticketDate = valid ? day : '';
    state.ticketSlot = null;
    $('ticket-date-feedback').hidden = !badlyFormatted;
    $('ticket-date-feedback').textContent = 'Enter a date in the reservation calendar.';
    patchTicket(true);
    return;
  }
  const start = field.id === 'camp-from';
  state[start ? 'from' : 'to'] = valid ? day : '';
  const feedback = $('trip-date-feedback');
  let message = badlyFormatted ? 'Enter a date in the reservation calendar.' : '';
  if (state.from && state.to && (state.to <= state.from || delta(state.to, state.from) > 7)) {
    $('camp-to').setAttribute('aria-invalid', 'true');
    message = 'Choose a check-out date one to seven nights after check-in.';
    state.to = '';
  } else if (state.to) $('camp-to').setAttribute('aria-invalid', 'false');
  if (feedback) {
    feedback.hidden = !message;
    feedback.textContent = message;
  }
  if (start && valid) state.date = day;
  state.selection = null;
  state.mapSite = null;
  state.sitePage = 0;
  if (state.view === 'availability') {
    if (state.sort === 'Availability, Date Range') buildSort(world, state);
    refreshMatrix(world, state, true);
  } else patchSearch();
}

function changeInput(event) {
  if (!state || over || !event.target.id) return;
  const field = event.target;
  const id = field.id;
  if (field.closest('.dialog-login')) {
    const corrected = id === 'login-email' ? validEmail(val(id)) : Boolean(val(id));
    if (corrected) {
      field.removeAttribute('aria-invalid');
      hideFeedback();
    }
  } else if (field.closest('#overlay')) validatePopup();
  else if (['camp-from', 'camp-to', 'ticket-date'].includes(id)) updateDate(field);
  else if (id === 'search-sites') {
    state.siteSearch = field.value;
    state.sitePage = 0;
    refreshMatrix(world, state, true);
    $('app').dataset.matrix = matrixKey(world, state);
  } else if (id === 'place-search') {
    state.query = field.value;
    patchSearch();
  } else if (id.startsWith('leader-')) {
    const key = id.slice(7);
    if (!CONTACT_FIELDS.includes(key)) return;
    state.contact[key] = key === 'international' ? field.checked : field.value.trim();
    state.contactError = contactError(state.contact);
    validateContact();
  } else if (id === 'same-group') {
    state.sameGroup = field.checked;
  } else if (['card-name', 'card-number', 'card-security'].includes(id)) {
    state.cardForm[id.slice(5)] = field.value;
    validateNewCard();
  }
}

document.addEventListener('input', changeInput);
document.addEventListener('change', event => { if (event.target.type === 'checkbox') changeInput(event); });

document.addEventListener('submit', event => {
  event.preventDefault();
  if (!state || over) return;
  if (event.target.id === 'header-search-form') {
    state.query = val('header-search');
    state.bookingType = 'All Booking';
    state.searchFilters = emptyFilters();
    navigate('search');
  }
});

document.addEventListener('keydown', event => {
  if (!state || over) return;
  if (event.key === 'Escape') {
    if (state.popup) closePopup();
    else closeMenu();
  }
  if (event.key === 'Enter' && event.target instanceof HTMLInputElement) {
    const submit = {login: 'login-submit', signup: 'signup-submit', alert: 'save-alert'}[state.popup?.type];
    if (submit && !$(submit).disabled) { event.preventDefault(); $(submit).click(); }
  }
});

import {
  EQUIPMENT, SITE_TYPE, button, dayText, disable, escape as e, field, icon, img, inputDate, iso, localTime,
  money, month, required, seconds, shift, square, weekday, windowText,
} from './format.js';
import {bookingDetails, checkoutDates, lineTitle} from './render.js';
import {sortOptions} from './matrix.js';

const submit = (label, id) => button(label, id, 'primary full');
const dialogError = '<div id="dialog-error" class="error-text" role="status" hidden></div>';
const check = (id, label, value) => `<label class="check-label"><input type="checkbox" id="${id}" ${value ? 'checked' : ''}><span>${label}</span></label>`;
const choices = (list, selected, key) => `<div class="choices">${list.map((value, index) =>
  button(e(value), '', 'outline', `data-${key}="${index}" aria-pressed="${value === selected}"`)).join('')}</div>`;

function login() {
  return `<h2>Log In to Campfinch</h2>
    <div class="signup-line"><span>Don’t have a login yet?</span> ${button('Create an account ' + icon('chevron'), 'signup-link', 'link')}</div>
    <div class="login-fields">${field('login-email', 'Email' + required, '', 'type="email" maxlength="120" required')}
      <div class="password-line">${field('login-password', 'Password' + required, '', 'type="password" maxlength="72" required')}
        ${square('eye', 'show-password', 'Show password', 'plain')}</div>
    </div>
    ${submit('Log In', 'login-submit')}
    ${dialogError}
    ${button('Forgot Your Password?', 'forgot-password', 'link')}
    <div class="login-terms">By logging in, I accept Campfinch’s <strong>Terms of Service</strong> and <strong>Privacy Policy</strong>.<br>
      This is a local reservations site. Account and booking information stay with this session.</div>`;
}

function signup() {
  return `<h2>Create an account</h2>
    <div class="signup-fields">${field('account-first', 'First Name' + required, '', 'maxlength="50"')}
      ${field('account-last', 'Last Name' + required, '', 'maxlength="50"')}
      ${field('account-email', 'Email' + required, '', 'type="email" maxlength="120"')}
      ${field('account-password', 'Password' + required, '', 'type="password" minlength="8" maxlength="72"')}
    </div><p class="muted">Use at least eight characters in your password.</p>
    ${submit('Create an account', 'signup-submit')}
    ${button('Back to Log In', 'back-login', 'link')}`;
}

function legend() {
  return `<h2>Availability Legend</h2><dl class="legend-list">
    <dt class="status-A">A</dt><dd>Available</dd>
    <dt class="status-R">R</dt><dd>Reserved</dd>
    <dt class="status-X">X</dt><dd>Not Available</dd>
    <dt class="status-W">W</dt><dd>Walk-up Only</dd>
    <dt class="status-N">NYR</dt><dd>Not Yet Released</dd>
  </dl>`;
}

function filterFields(filters, scope) {
  const accessible = scope === 'site' ? check('filter-accessible', 'Accessible campsite', filters.accessible) : '';
  return `<h2>Filters</h2>
    <div class="filter-counts">${field('filter-people', 'Group Size', filters.people || '', 'inputmode="numeric" placeholder="Any size" maxlength="2"')}
    ${field('filter-length', 'Vehicle Length (ft.)', filters.length || '', 'inputmode="numeric" placeholder="Any length" maxlength="2"')}</div>
    <div class="filter-flags">${check('filter-online', 'Reservable Online', filters.online)}${accessible}</div>
    <h3>Equipment</h3><div class="equipment-options">${EQUIPMENT.map((name, i) =>
      check(`filter-equipment-${i}`, name, filters.equipment.includes(name))).join('')}</div>
    <div class="dialog-actions">${button('Clear Filters', 'clear-filters', 'outline')}${button('Apply Filters', 'apply-filters', 'primary')}</div>`;
}

function selectAlert(world, state, context) {
  const ticket = world.ticket_types[state.ticket];
  const facility = context.scope === 'ticket' ? world.facilities[ticket.facility] : world.facilities[state.facility];
  const selected = context.scope === 'ticket' ? state.ticketDate : state.from;
  const lastDate = state.from && state.to ? shift(state.to, -1) : '';
  return `<h2>Set Availability Alert</h2>
    <p>${e(context.scope === 'ticket' ? ticket.name : facility.name)}</p>
    <p class="muted">Get a notification when a reservation matching your preferences becomes available.</p>
    <div class="alert-dates">
      ${field('alert-from', (context.scope === 'ticket' ? 'Date' : 'First Arrival Date') + required, inputDate(selected), 'placeholder="mm/dd/yyyy"')}
      ${context.scope === 'ticket' ? '' : field('alert-to', 'Last Arrival Date', inputDate(lastDate), 'placeholder="mm/dd/yyyy"')}
    </div>
    ${context.scope === 'ticket' ? `<div class="field alert-entry"><span>Entry Window</span>
      ${button(e(windowText(ticket, context.slot)), 'alert-slot', 'outline full')}</div>
      <div id="alert-slot-options" class="alert-slot-options" hidden>
        ${button('Any entry window', '', 'outline', 'data-alert-slot="any"')}
        ${ticket.windows.map((_, i) => button(e(windowText(ticket, i)), '', 'outline', `data-alert-slot="${i}"`)).join('')}
      </div>`
      : `<div class="alert-camp-filters">
        ${field('alert-size', 'Group Size', state.filters.people || 1, 'inputmode="numeric" maxlength="2"')}
        <div class="field"><span>Equipment</span>${button(e(context.equipment || 'Any equipment') + ' ' + icon('down'), 'alert-equipment', 'outline full')}</div>
        ${field('alert-length', 'Vehicle Length (ft.)', context.equipment && context.equipment !== 'Tent' ? state.filters.length || '' : '', 'inputmode="numeric" maxlength="2"')}
      </div><div id="alert-equipment-options" class="alert-equipment-options" hidden>
        ${choices(['Any equipment', ...EQUIPMENT], context.equipment || 'Any equipment', 'alert-equipment-choice')}
      </div>`}
    ${submit('Set Availability Alert', 'save-alert')}`;
}

function calendar(world, context) {
  const start = context.month;
  const firstWeekday = new Date(seconds(start) * 1000).getUTCDay();
  const nextDate = shift(start, 32 - Number(start.slice(-2)));
  const next = nextDate.slice(0, 7) + '-01';
  const count = Math.round((seconds(next) - seconds(start)) / 86400);
  const max = shift(world.calendar_start, world.calendar_days - 1);
  const ticket = context.scope === 'ticket' ? world.ticket_types[context.ticket] : null;
  const first = ticket && ticket.first > world.calendar_start ? ticket.first : world.calendar_start;
  const last = ticket && ticket.last < max ? ticket.last : max;
  return `<h2>${context.scope === 'ticket' ? 'Select a Date' : 'Select Trip Dates'}</h2>
    <div class="calendar-month">
      ${square('left', 'calendar-prev', 'Previous month', '', disable(start <= first.slice(0, 7) + '-01'))}
      <strong>${month(start)} ${start.slice(0, 4)}</strong>
      ${square('right', 'calendar-next', 'Next month', '', disable(next > last))}
    </div>
    <div class="date-picker">${['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map(day => `<span class="weekday">${day}</span>`).join('')}
      ${'<i></i>'.repeat(firstWeekday)}
      ${Array.from({length: count}, (_, i) => {
        const day = shift(start, i), selected = day === context.from || day === context.to;
        if (day < first || day > last) return `<span class="calendar-off">${i + 1}</span>`;
        return button(i + 1, '', 'calendar-day', `data-calendar-day="${day}" aria-label="${dayText(day)}" aria-pressed="${selected}"`);
      }).join('')}
    </div>
    <div class="calendar-selection">
      <div><span>${context.scope === 'ticket' ? 'Date' : 'Check In'}</span><strong>${context.from ? dayText(context.from) : 'Select a date'}</strong></div>
      ${context.scope === 'ticket' ? '' : `<div><span>Check Out</span><strong>${context.to ? dayText(context.to) : 'Select a date'}</strong></div>`}
    </div>
    ${button('Apply Dates', 'calendar-apply', 'primary full', disable(!context.from))}`;
}

function holdReview(world, line) {
  const site = world.sites.find(item => item.id === line.site);
  return `<h2>${e(lineTitle(world, line))}</h2>
    <p class="site-limits">Max Num of People: ${site.people} | Min Num of People: 1 | Max Num of Vehicles: ${site.vehicles}</p>
    <div class="hold-description">
      <p>This is a ${SITE_TYPE[site.category].toLowerCase()} site in the ${e(site.loop)} loop.</p>
      <p>Review equipment and vehicle limits before travelling. Bring photo ID, and contact the campground if you need to check in late.</p>
    </div>
    <div class="review-more">${button('More Details', 'hold-more-details', 'link', `data-site-details="${site.id}"`)}</div>
    <div class="review-footer">${button('Proceed', 'hold-proceed', 'primary')}</div>`;
}

function bookingCancel(world, item) {
  const general = item.kind === 'camp';
  let refund = 0;
  if (general) {
    const facility = world.facilities[item.facility];
    const late = localTime(item.date, 12) - world.clock.now <= facility.cancellation_hours * 3600;
    const firstNight = world.sites.find(row => row.id === item.site).nightly;
    refund = late && item.nights === 1 ? 0 : Math.max(0, item.price - 1000 - (late ? firstNight : 0));
  }
  return `<h2>Cancel Reservation</h2><p>${e(lineTitle(world, item))} · ${e(item.id)}</p>
    ${checkoutDates(world, item)}<p>${general ? 'The reservation fee is non-refundable. Any cancellation fees are deducted from the refund.' : 'Vehicle tickets are non-refundable.'}</p>
    <p><strong>Refund ${money(refund)}</strong></p>
    <div class="dialog-actions">${button('Keep Reservation', 'keep-booking', 'outline')}
       ${button('Cancel Reservation', 'confirm-booking-cancel', 'danger')}</div>`;
}

function bookingChange(world, state) {
  const item = world.reservations.find(row => row.id === state.edit.reservation);
  const choice = state.selection;
  const site = world.sites.find(row => row.id === choice.site);
  const overlaps = choice.date < shift(item.date, item.nights) && item.date < shift(choice.date, choice.nights);
  const changeFee = overlaps ? 0 : 1000;
  return `<h2>Review Changes</h2>
    <p>${e(lineTitle(world, item))} · ${e(item.id)}</p>
    <p><strong>Site ${site.number}, Loop ${e(site.loop)}</strong></p>
    ${checkoutDates(world, {...choice, kind: 'camp'})}
    <div class="cost-row"><span>Camping Use Fee</span><strong>${money(site.nightly * choice.nights)}</strong></div>
    <div class="cost-row"><span>Change Fee</span><strong>${money(changeFee)}</strong></div>
    <div class="cost-row grand-total"><span>Difference</span><strong>${money(site.nightly * choice.nights + changeFee - item.price)}</strong></div>
    ${submit('Confirm Changes', 'confirm-booking-change')}`;
}

function photoGallery(world, state) {
  const files = state.view === 'timed' ? ['lookout', 'visitor-center'] : state.view === 'site' ? ['site', 'pad'] : ['cabin', 'valley', 'woods'];
  const index = state.mediaIndex % files.length;
  return `<h2>Photos</h2><div class="gallery-image">${img(files[index], 'Park and campsite photo')}</div>
    <div class="photo-controls">${square('left', 'gallery-prev', 'Previous photo')} <span>${index + 1} of ${files.length}</span>
    ${square('right', 'gallery-next', 'Next photo')}</div>`;
}

export function dialog(world, state, context) {
  let content = '';
  const line = () => world.cart.find(item => item.id === context.item);
  const booking = () => world.reservations.find(item => item.id === context.reservation);
  switch (context.type) {
    case 'login': content = login(); break;
    case 'signup': content = signup(); break;
    case 'forgot': content = '<h2>Forgot Your Password?</h2><p>Password recovery is unavailable in this session. Open Log In to use an existing account or create a new one.</p>' + button('Back to Log In', 'back-login', 'outline'); break;
    case 'legend': content = legend(); break;
    case 'filters': content = filterFields(context.scope === 'site' ? state.filters : state.searchFilters, context.scope); break;
    case 'sort': content = '<h2>Sort:</h2>' + choices(sortOptions, state.sort, 'site-sort'); break;
    case 'search-sort': content = '<h2>Sort:</h2>' + choices(['Distance', 'Rating', 'Name'], state.searchSort, 'search-sort'); break;
    case 'booking-type': content = '<h2>All Booking</h2>' + choices(['All Booking', 'Camping', 'Timed Entry'], state.bookingType, 'booking-choice'); break;
    case 'alert': content = selectAlert(world, state, context); break;
    case 'calendar': content = calendar(world, context); break;
    case 'hold': content = line() ? holdReview(world, line()) : '<h2>This hold has expired.</h2><p>Select new dates to try again.</p>'; break;
    case 'coverage': content = '<h2>Some Coverage</h2><p>Cell coverage varies by carrier, campground loop and weather. Download your reservation before your visit.</p>'; break;
    case 'fees': content = '<h2>Cancellations / Fees Information</h2><p>Camping reservations have a non-refundable $8.00 reservation fee. Additional fees and cut-off times are listed under Rules &amp; Cancellations at the campground.</p><p>Vehicle tickets carry a non-refundable $2.00 processing fee.</p>'; break;
    case 'booking': content = bookingDetails(world, booking()); break;
    case 'cancel-booking': content = bookingCancel(world, booking()); break;
    case 'change-booking': content = bookingChange(world, state); break;
    case 'photos': content = photoGallery(world, state); break;
    case 'publisher': content = '<h2>Campfinch outdoor reservations</h2><p>Campfinch is the reservation service for the facilities and timed entry tickets listed here.</p>'; break;
    case 'help': content = '<h2>Reservations Help</h2><h3>Campsites</h3><p>Choose your dates and a campsite, then use Add to Cart. The site is held for 15 minutes while you complete checkout.</p><h3>Timed Entry</h3><p>Select the ticket type, date and entry window. Check the ticket page for booking windows.</p>'; break;
    case 'month': content = '<h2>Month</h2>' + choices(Array.from({length: 12}, (_, i) => String(i + 1).padStart(2, '0')), '', 'card-month'); break;
    case 'year': {
      const year = Number(iso(world.clock.now).slice(0, 4));
      content = '<h2>Year</h2>' + choices(Array.from({length: 16}, (_, i) => String(year + i)), '', 'card-year');
      break;
    }
    case 'map-layers': content = `<h2>Map Layers</h2>${check('map-labels', 'Show trail and road names', state.mapLabels)}${submit('Apply', 'map-layers-apply')}`; break;
  }
  return `<section class="dialog dialog-${context.type}" role="dialog" aria-modal="true" aria-label="${e(context.type.replaceAll('-', ' '))}" tabindex="-1">
    ${square('close', 'dialog-close', 'Close dialog', 'plain')}
    ${content}${context.type === 'login' ? '' : dialogError}
  </section>`;
}

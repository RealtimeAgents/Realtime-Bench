import {
  $, DAY, EQUIPMENT, SITE_TYPE, STATUS, button, countdown, dayText, disable, divider, escape as e, field,
  hour, icon, img, inputDate, iso, localDay, localTime, longDate, money, month, navigate, numeric, required, seconds,
  shift, shortDate, square, ticketFacility, weekday, windowText,
} from './format.js';

const rangeText = (day, end) => day === end ? dayText(day) : `${shortDate(day)} – ${shortDate(end)}`;
const listingButton = (label, id, attrs = '') => button(label, id, 'link', attrs);

export function tripFields(from, end) {
  return `<div class="date-fields">
    ${square('calendar', 'camp-calendar', 'Campground calendar', 'plain')}
    <input id="camp-from" aria-label="Check in" placeholder="mm / dd / yyyy" value="${inputDate(from)}" autocomplete="off">
    ${icon('right')}
    <input id="camp-to" aria-label="Check out" placeholder="mm / dd / yyyy" value="${inputDate(end)}" autocomplete="off">
  </div>`;
}

function logoMark() {
  return '<span class="park-mark" aria-hidden="true"><i></i></span>';
}

export function publisher(shown) {
  return shown ? `<div class="publisher-inner container">
    ${logoMark()} <span>Campfinch outdoor reservations</span>
    ${listingButton('Here’s how you know ' + icon('chevron'), 'publisher-info')}
  </div>` : '';
}

export function accountButtons(world) {
  if (!world.account) return `${button('Sign Up / Log In', 'sign-in', 'link')}`;
  const cart = `<span class="cart-graphic" aria-hidden="true"></span>`;
  return `<div class="account-controls">
    ${world.notifications.length ? square('bell', 'notice-menu', 'Availability notifications', 'plain notice-toggle') : ''}
    ${button(cart, 'cart-button', 'square plain', 'aria-label="Shopping Cart" title="Shopping Cart"')}
    <span id="hold-clock" class="hold-clock" ${world.clock.hold_seconds == null ? 'hidden' : ''}><span aria-hidden="true">◷</span> ${world.clock.hold_seconds === null ? '' : countdown(world.clock.hold_seconds)}</span>
    ${button(e(world.account.first) + ' ' + icon('down'), 'account-menu', 'link', 'aria-label="Account" aria-expanded="false"')}
  </div>`;
}

function photoMasthead(kind, facility) {
  const timed = kind === 'ticket';
  return `<div class="photo-masthead">
    ${img(timed ? 'lookout' : 'cabin', timed ? 'Visitors looking across the mountains' : 'Campground office in winter')}
    ${timed ? `<div class="timed-masthead">${logoMark()}<div><span>${e(facility.park)}</span><strong>Timed Entry Reservations</strong></div></div>`
      : img('valley', 'Wooded valley and granite cliffs')}
    ${img(timed ? 'visitor-center' : 'woods', timed ? 'Park visitor center' : 'Flowering woodland')}
    ${button(icon('photo') + ' View Photos', 'view-photos', 'photo-button')}
  </div>`;
}

function favorite(world, id) {
  const selected = world.favorites.includes(id);
  return button(icon('heart') + (selected ? ' Favorited' : ' Favorite'), 'favorite', 'link favorite', `data-favorite="${id}" aria-pressed="${selected}"`);
}

function social(world, facility, id, campRules = false) {
  const tail = facility.rating > 4.2 ? 'half-star' : 'empty-star';
  const stars = icon('star').repeat(4) + icon(tail);
  return `<div class="social">
    <span class="ratings" aria-label="${facility.rating} stars">${stars}<span>(${numeric(facility.reviews)})</span></span>
    ${divider}
    ${listingButton(icon('coverage') + ' Some Coverage', 'coverage')}
    ${divider}
    ${favorite(world, id)}
    ${campRules ? divider + navigate(icon('rules') + ' Reservation Rules', 'rules', 'reservation-rules') : ''}
  </div>`;
}

function location(facility) {
  return `<div class="location">${navigate(e(facility.park), 'search', 'park-link', `data-query="${e(facility.park)}"`)}${divider}<span>Near ${e(facility.region)}</span></div>`;
}

function campIntro(world, facility, state, header = true) {
  let description;
  if (facility.window_unit === 'day') {
    description = `${e(facility.name)} campsites can be reserved up to ${facility.window} days in advance. A new arrival date opens daily at 7:00 a.m. Pacific Time. Check the booking window for the next release and sign in before the sale time.`;
  } else {
    description = `${e(facility.name.replace(' Campground', ''))} campsites are available to reserve up to five months in advance on the 15th of each month at 7:00 a.m. Pacific Time. For example, on April 15, <strong>arrival</strong> dates for the period August 15 to September 14 become available to reserve, and therefore, the full <strong>arrival</strong> date window would be from April 15 to September 14.`;
  }
  return `${header ? `<div class="facility-heading"><span class="facility-tag">${icon('tent')} Campground</span>
      <h1>${e(facility.name)}</h1>${location(facility)}${social(world, facility, facility.id, true)}</div>` : ''}
    <div class="facility-intro">
      <p>${description}</p>
      ${state.readMore ? `<p><strong>Reservation Tips!</strong> Campsites can sell out within minutes. Log in before the release and refresh the availability page at the sale time. Cancellations appear in the campsite list as they happen.</p><p>${e(facility.description)}</p>` : ''}
      ${button(icon('down') + (state.readMore ? ' Read Less' : ' Read More'), 'read-more', 'link')}
    </div>`;
}

const CAMP_TABS = [
  ['availability', 'Campsite List'], ['seasons', 'Seasons & Fees'], ['rules', 'Rules & Cancellations'],
  ['facility', 'Facility Information'], ['reviews', 'Ratings & Reviews'],
];

function tabs(view) {
  return `<nav class="tabs" aria-label="Campground sections">${CAMP_TABS.map(([id, label]) =>
    button(label, `tab-${id}`, view === id ? 'active' : '', `data-nav="${id}" ${view === id ? 'aria-current="page"' : ''}`)).join('')}</nav>`;
}

export function campground(world, facility, state) {
  return `${photoMasthead('camp', facility)}<div class="container overview">${campIntro(world, facility, state)}
    ${tabs('availability')}</div>`;
}

export function availability(world, facility, state) {
  const signedOutIntro = !world.account && !state.tight;
  return `<section class="container availability ${state.tight ? 'tight' : ''} ${signedOutIntro ? 'wide-intro' : ''} ${world.account ? 'account-grid' : ''}">
    ${signedOutIntro ? campIntro(world, facility, state, false) : ''}
    ${tabs('availability')}
    ${state.edit ? `<div class="edit-note"><strong>${state.edit.reservation ? 'Change Reservation' : 'Modify Campsites / Dates'}</strong>
       <span>Choose a campsite and dates at ${e(facility.name)}.</span>${button('Cancel', 'cancel-edit', 'link')}</div>` : ''}
    <div class="booking-toolbar">
      <div class="layout-switch">
        ${square('grid', 'grid-mode', 'Grid layout', state.list ? '' : 'is-on', `aria-pressed="${!state.list}"`)}
        ${square('list', 'list-mode', 'List layout', state.list ? 'is-on' : '', `aria-pressed="${state.list}"`)}
      </div>
      ${tripFields(state.from, state.to)}
      <div class="site-search">${icon('search')} <input id="search-sites" placeholder="Search Site Number or Loop" aria-label="Search Site Number or Loop" autocomplete="off" value="${e(state.siteSearch)}"></div>
      <div class="expand-control">${square(state.expanded ? 'shrink' : 'expand', 'expand-table', state.expanded ? 'Shrink Table' : 'Expand Table')}
        <span class="hover-tooltip">${state.expanded ? 'Shrink Table' : 'Expand Table'}</span></div>
    </div>
    <p class="date-feedback" id="trip-date-feedback" role="status" hidden></p>
    <div class="booking-body ${state.expanded ? 'expanded' : ''}">
      <div class="matrix-column">
        <div class="matrix-tools">
          ${button(icon('sort') + ' <span>Sort:</span> <span id="sort-label"></span>', 'sort-sites', 'outline')}
          ${button(icon('filter') + ' Filters', 'site-filters', 'outline')}
          ${square('info', 'legend', 'Legend')}
          ${square('refresh', 'refresh-table', 'Refresh Table')}
          ${square('bell', 'matrix-alert-icon', 'Set Availability Alert', 'primary')}
          <div class="move-dates">
            ${button(icon('left') + '<span>5 Days</span>', 'prior-days', 'outline', 'aria-label="Go Back 5 Days"')}
            ${button('<span>Next<br>Available</span>', 'next-available', 'outline')}
            ${button(icon('right') + '<span>5 Days</span>', 'next-days', 'outline', 'aria-label="Go Forward 5 Days"')}
          </div>
        </div>
        <div id="matrix"></div>
        ${state.tight ? button(icon('top') + '<span>TOP</span>', 'matrix-top', 'matrix-top', 'aria-label="Scroll to campground tabs"') : ''}
        <div id="selection-bar"></div>
        <div id="site-pager"></div>
      </div>
      ${state.expanded ? '' : `<section class="map-panel ${state.mapFull ? 'map-full' : ''}" aria-label="Campground map">
        <canvas id="camp-map" width="900" height="970" aria-label="Campground map with numbered sites"></canvas>
        <div id="map-markers"></div>
        <div class="map-controls">
          <div class="map-control-group">${button('+', 'map-zoom-in', '', 'aria-label="Zoom in"')}${button('−', 'map-zoom-out', '', 'aria-label="Zoom out"')}${button('', 'map-north', '', 'aria-label="Reset map orientation"')}</div>
          ${square('map-back', 'map-reset', 'Reset map')}
          ${button('3D', 'map-tilt', '', `aria-pressed="${state.mapTilt}"`)}
        </div>
        <div class="map-tools">
          ${square(state.mapFull ? 'shrink' : 'map-expand', 'map-enlarge', state.mapFull ? 'Exit full-screen map' : 'Expand map')}
          <div class="map-control-group">${button('Map', 'map-street')}${button('Satellite', 'map-satellite')}${button('Layers', 'map-layers')}</div>
        </div>
        <div id="map-card"></div>
      </section>`}
    </div>
  </section>`;
}

function calendarRelease(now, facility) {
  const today = localDay(now);
  const nextMonth = (day, add) => {
    const stamp = new Date(seconds(day) * 1000);
    return iso(Date.UTC(stamp.getUTCFullYear(), stamp.getUTCMonth() + add, 15) / 1000);
  };
  const localSale = day => localTime(day, 7);
  if (facility.window_unit === 'day') {
    const releaseDay = localSale(today) > now ? today : shift(today, 1);
    return {day: releaseDay, at: localSale(releaseDay), through: shift(releaseDay, facility.window - 1), next: shift(releaseDay, facility.window)};
  }
  const releaseBase = nextMonth(today, 0);
  const releaseDay = localSale(releaseBase) > now ? releaseBase : nextMonth(today, 1);
  return {day: releaseDay, at: localSale(releaseDay), through: shift(nextMonth(releaseDay, facility.window - 1), -1), next: shift(nextMonth(releaseDay, facility.window), -1)};
}

function bookingWindow(world, facility) {
  const release = calendarRelease(world.clock.now, facility);
  const today = localDay(world.clock.now);
  const day = Number(release.through.slice(8, 10));
  const suffix = day >= 11 && day <= 13 ? 'th' : ({1: 'st', 2: 'nd', 3: 'rd'}[day % 10] || 'th');
  const through = `${weekday(release.through)}, ${month(release.through)} ${day}${suffix} ${release.through.slice(0, 4)}`;
  return `<h2>Booking Windows</h2>
    <p>${facility.window_unit === 'day' ? 'Individual sites at this campground are released daily:' : 'Individual sites at this campground are block released on the 15th of each month:'}</p>
    <ul class="window-points">
      <li>Can be booked through <time datetime="${release.through}">${through}</time>. Select dates for availability.</li>
      <li>On <time datetime="${new Date(release.at * 1000).toISOString()}">${longDate(release.day)} at ${hour(new Date(release.at * 1000).getUTCHours()).padStart(8, '0')} UTC</time>, availability will be released through <time datetime="${release.next}">${longDate(release.next)}</time>.</li>
    </ul>
    <section class="release-graph" aria-label="Booking Window Timeline">
      <div class="release-opening"><span class="release-label">Season<br>Opens</span><span class="release-marker">${icon('opens')}</span></div>
      <div class="release-available">
        <span class="release-label">Reservable Start Dates</span>
        <span class="release-marker">${icon('release')}</span>
        <div class="release-date"><time datetime="${today}">${longDate(today)}</time><span>Today</span></div>
      </div>
      <div class="release-pending">
        <span class="release-label">Not Yet Released</span>
        <span class="release-marker">${icon('release')}</span>
        <div class="release-date"><time datetime="${release.through}">${longDate(release.through)}</time></div>
      </div>
      <div class="release-closing"><span class="release-label">Season<br>Closes</span><span class="release-marker">${icon('ends')}</span></div>
    </section>`;
}

export function campTab(world, facility, state) {
  const view = state.view;
  const info = {
    seasons: `<aside class="tab-sidebar">
      ${button('Booking Windows', 'booking-windows', state.rates ? '' : 'active')}
      ${button('Facility Rates', 'facility-rates', state.rates ? 'active' : '')}
      </aside><div id="seasons-content">${state.rates ? `<h2>Facility Rates</h2><p>Standard campsite ${money(facility.nightly)} per night.</p>
      <p>Double and group campsites ${money(facility.nightly * 2)} per night. An online reservation fee of $8.00 applies.</p>` : bookingWindow(world, facility)}</div>`,
    rules: `<aside class="tab-sidebar"><span class="active">Rules & Cancellations</span></aside><div><h2>Reservation Rules</h2>
      <p>The pass holder must be present with identification. Book equipment that fits the campsite. Summer stays are limited to seven nights, with up to two campsite reservations per website visit.</p>
      <h2>Cancellations</h2><p>Cancel more than ${facility.cancellation_hours} hours before check-in for a refund of the use fees less $10.00.
      Within ${facility.cancellation_hours} hours, the first night's use fee and $10.00 are withheld. A one-night reservation cancelled inside this window has no refund.
      The $8.00 reservation fee is non-refundable.</p><p>For changes to dates entirely outside the original stay, a $10.00 change fee applies.</p></div>`,
    facility: `<aside class="tab-sidebar"><span class="active">Facility Information</span></aside><div><h2>Facility Information</h2>
      <p>${e(facility.description)} Sites vary in accessible features, shade and driveway dimensions.</p>
      <p><strong>Check In</strong> 12:00 PM &nbsp; <strong>Check Out</strong> 12:00 PM &nbsp; Pacific Time</p>
      <p>Potable water, picnic tables and restrooms are located near the main loops.</p></div>`,
    reviews: `<aside class="tab-sidebar"><span class="active">Ratings & Reviews</span></aside><div><h2>Ratings & Reviews</h2>
      <p class="rating-summary"><strong>${facility.rating} out of 5</strong> · ${numeric(facility.reviews)} ratings</p>
      <p>Ratings are for the entire campground. Check individual campsite details for equipment limits and amenities.</p></div>`,
  };
  return `<section class="container tab-page">${campIntro(world, facility, state)}
    ${tabs(view)}<div class="tab-content">${info[view]}</div>
  </section>`;
}

export function campsite(world, facility, site, state) {
  const pet = site.pets ? 'Pets Allowed' : 'Pets Not Allowed';
  const fire = site.fire ? 'Campfire Allowed' : 'Campfires Not Allowed';
  const vehicle = site.equipment.RV ? `<strong>RV</strong> <span class="muted">(Max length ${site.equipment.RV} ft.)</span>` : 'No RVs';
  const tent = 'Tent' in site.equipment ? '<strong>Tent</strong>' : 'No tents';
  const traits = [['pets', pet], ['fire', fire], ['rv', vehicle], ['tent', tent]];
  return `<section class="container site-page">
    ${button(icon('left') + ' Back to Campground', 'back-to-campground', 'back')}
    <div class="site-top">
      <div>
        <span class="facility-tag">${icon('tent')} Camping</span>
        <h1>Site: ${site.number}, Loop: ${e(site.loop)}</h1>
        <div class="location">Part of ${navigate(e(facility.park), 'search', 'park-link', `data-query="${e(facility.park)}"`)} | Near ${e(facility.region)} ${divider} ${navigate(e(facility.name), 'campground', 'campsite-facility-link')}</div>
        ${favorite(world, site.id)}
        <div class="amenities">${traits.map(([name, label]) => `<div><span class="amenity-icon">${icon(name)}</span><span>${label}</span></div>`).join('')}</div>
      </div>
      <div class="site-photo">${img(state.mediaIndex % 2 ? 'pad' : 'site', 'Campsite and parking area')}
        <div class="photo-arrows">${square('left', 'photo-prev', 'Previous image')}${square('right', 'photo-next', 'Next image')}</div>
      </div>
    </div>
    <div class="site-data">
      <section><h2>Site Details</h2><p>${SITE_TYPE[site.category].toUpperCase()}</p>
        <dl><dt>Shade</dt><dd>${site.shade}</dd><dt>Campfire Allowed</dt><dd>${site.fire ? 'Yes' : 'No'}</dd>
        <dt>Capacity / Size Rating</dt><dd>${site.category === 'double' || site.category === 'group' ? 'Multiple' : 'Single'}</dd>
        <dt>Checkin Time</dt><dd>12:00 PM</dd><dt>Checkout Time</dt><dd>12:00 PM</dd>
        <dt>Max Num of People</dt><dd>${site.people}</dd><dt>Pets Allowed</dt><dd>${site.pets ? 'Yes' : 'No'}</dd></dl></section>
      <section><h2>Permitted Equipment</h2><ul>${EQUIPMENT.filter(name => name in site.equipment)
        .map(name => `<li>${name}${site.equipment[name] ? ` (Max length ${site.equipment[name]} ft.)` : ''}</li>`).join('')}</ul>
        <h2>Driveway Details</h2><dl><dt>Equipment Mandatory</dt><dd>${site.category === 'rv' ? 'Yes' : 'No'}</dd>
        <dt>Max Num of Vehicles</dt><dd>${site.vehicles}</dd><dt>Max Vehicle Length</dt><dd>${Math.max(...Object.values(site.equipment)) || '—'}</dd>
        <dt>Driveway Entry</dt><dd>${site.driveway}</dd><dt>Driveway Surface</dt><dd>${site.surface}</dd></dl></section>
      <section><h2>Need to Know</h2><p>Bring photo ID at check-in. If arriving late, contact the campground. A campsite may be released when you have not arrived by noon the day after check-in.</p>
        <p>Summer stays are limited to seven days. Verify the trailer and vehicle limits before reserving this campsite.</p></section>
    </div></section>
    <div class="site-footer"><div class="container">
      <div><h2>${e(facility.name)}</h2><span>Site ${site.number}, Loop ${e(site.loop)}</span></div>
      <div class="footer-rate"><strong>${money(0)}</strong><span>+ Fees &amp; Taxes</span></div>
      ${button('Enter Dates', 'site-enter-dates', 'outline')}
    </div></div>`;
}

function timedHelp() {
  return button('', 'timed-help', 'help-launcher', 'aria-label="Open Help" aria-haspopup="dialog"');
}

export function timedOverview(world, facility) {
  return `${photoMasthead('ticket', facility)}<div class="container overview timed-overview">
    <div class="facility-heading"><h1>${e(facility.name)}</h1>${location(facility)}${social(world, facility, facility.id)}</div>
    <div class="facility-intro"><p>Planning to visit ${e(facility.park)} from Friday, May 22 to mid-October 2026? A timed entry reservation is required to enter ${e(facility.park)} during certain hours of the day. There are two different types of reservations available to choose from: <strong>Timed Entry</strong> (does not include access to Kestrel Basin Road) or <strong>Timed Entry + Kestrel Basin Road</strong> (includes access to the park and the road corridor).</p></div>
    <nav class="tabs timed-tabs" aria-label="Timed entry sections">
      ${button('Available Tickets', 'available-tickets', 'active')}${button('Need to Know', 'timed-need-to-know')}${button('Booking Windows', 'timed-booking-windows')}
    </nav>
    <section id="timed-options" class="timed-options"><h2>Available Tickets</h2><div class="ticket-options">
    ${Object.values(world.ticket_types).map(ticket => `<article>
      <div class="ticket-thumb ${ticket.id}"><strong>${e(ticket.name)}</strong></div><h3>${e(ticket.name)}</h3>
      <p>${ticket.id === 'park' ? 'All areas except Kestrel Basin Road. Required 9 AM–2 PM, May 22–October 12.' : 'Park access including the Kestrel Basin Road Corridor. Required 5 AM–6 PM, May 22–October 18.'}</p>
      ${button('View Tickets', `ticket-type-${ticket.id}`, 'primary', `data-ticket-page="${ticket.id}" aria-label="View ${e(ticket.name)} tickets"`)}
    </article>`).join('')}</div></section>
    <section id="timed-info" class="timed-info"><h2>Need to Know</h2>
      <p>Arrive during the two-hour entry window on your reservation. You may stay as long as you like after entry. The vehicle reservation does not include a park pass or entrance fee and it does not guarantee parking.</p>
      <p>One timed entry reservation per vehicle and per account per day. The $2.00 processing fee is non-refundable. You can cancel until 24 hours before entry. Bring your reservation confirmation to the entrance.</p>
      <p>Visitors who already have a camping, guided trip or commercial tour reservation do not need a timed entry reservation.</p>
    </section>
    <section id="timed-release" class="timed-info"><h2>Booking Windows</h2><p>Advance tickets are released at 8:00 AM Mountain Time. An additional 40% is released at <strong>7:00 PM Mountain Time the day before arrival</strong>.</p>
      <table class="spec-table"><thead><tr><th>Release</th><th>Dates released</th></tr></thead><tbody>
       <tr><td>May 1</td><td>May 22 – June 30</td></tr><tr><td>June 1</td><td>July 1 – July 31</td></tr>
       <tr><td>July 1</td><td>August 1 – August 31</td></tr><tr><td>August 1</td><td>September 1 – September 30</td></tr>
       <tr><td>September 1</td><td>October 1 – October 18</td></tr></tbody></table>
    </section></div>${timedHelp()}`;
}

function ticketArtwork(ticket, index) {
  if (index) return img(index % 2 ? 'lookout' : 'visitor-center', 'A view from the park', 'artwork-photo');
  return `<div class="ticket-artwork ${ticket.id}"><strong>Timed<br>Entry</strong>
    ${ticket.id === 'basin' ? '<span>+ Kestrel Basin Road</span>' : ''}</div>`;
}

export function ticketPage(world, ticket, state) {
  const facility = world.facilities[ticketFacility];
  return `<section class="container ticket-page">
    <div class="ticket-left">
      <h1>${e(ticket.name)}</h1>
      <div class="location">Part of ${navigate(e(facility.name), 'timed', 'ticket-facility-link')}</div>
      ${social(world, {...facility, reviews: Math.round(facility.reviews * .46)}, ticket.id)}
      <div class="ticket-form">
        <div class="ticket-date-qty">
          <div><label for="ticket-date">Date</label><div class="date-fields">
            ${square('calendar', 'ticket-calendar', 'Ticket calendar', 'plain')}
            <input id="ticket-date" aria-label="Date" placeholder="mm / dd / yyyy" value="${inputDate(state.ticketDate)}" autocomplete="off">
          </div></div>
          <div><label>Quantity</label><div class="fixed-input">1 Ticket</div>
             <div class="information">${icon('note')} <span>There is a max of 1 ticket allowed</span></div></div>
        </div>
        <p class="date-feedback" id="ticket-date-feedback" role="status" hidden></p>
        <div id="ticket-windows"></div>
        ${button('Request Tickets', 'request-tickets', 'primary full', 'disabled')}
        ${button(icon('small-bell') + ' Set Availability Alert', 'ticket-alert', 'outline full')}
      </div>
      <section class="ticket-description"><h2>Need to Know</h2>
        <p>Arrive within your two-hour window. The $2.00 processing fee is separate from park entrance and is non-refundable.</p>
        <p>Additional tickets are released at 7:00 PM Mountain Time the night before.</p></section>
    </div>
    <div class="ticket-media">${ticketArtwork(ticket, state.mediaIndex)}
      <div class="photo-arrows">${square('left', 'photo-prev', 'Previous image')}${square('right', 'photo-next', 'Next image')}</div>
      <div class="carousel-dots" aria-label="Ticket images">${Array.from({length: 7}, (_, i) => button('', '', state.mediaIndex === i ? 'active' : '', `data-image="${i}" aria-label="Image ${i + 1}"`)).join('')}</div>
    </div>
  </section>${timedHelp()}`;
}

export function ticketWindows(world, ticket, state) {
  const day = state.ticketDate;
  if (!day) return '<h3>Entry Window</h3><p class="muted">Select a date above to see a list of times …</p>';
  const slots = world.tickets[ticket.id][day];
  if (!slots) return '<h3>Entry Window</h3><p class="muted">No tickets are available for this date.</p>';
  return `<h3>Entry Window</h3><div class="slots">${slots.available.map((count, slot) => {
    const started = world.clock.now >= localTime(day, ticket.windows[slot][0], 'mountain');
    const status = started ? 'Closed' : count ? `<strong>${count}</strong> left` : slots.advanced ? 'Sold Out' : 'Not Yet Released';
    const content = `<span>${windowText(ticket, slot)}</span><span class="slot-status">${status}</span>`;
    return count && !started
      ? button(content, `slot-${slot}`, 'slot', `data-slot="${slot}" aria-pressed="${state.ticketSlot === slot}"`)
      : `<div class="slot closed">${content}</div>`;
  }).join('')}</div>${!slots.evening ? '<p class="batch-note">Additional tickets release at 7:00 PM MT the night before.</p>' : ''}`;
}

export function search(world, state, facilities) {
  return `<section class="container search-page">
    <h1>Search Results</h1>
    <div class="search-filters">
      <div class="site-search">${icon('search')} <input id="place-search" aria-label="Search by place" placeholder="Search by place" value="${e(state.query)}" autocomplete="off"></div>
      ${tripFields(state.from, state.to)}
      ${button(e(state.bookingType) + ' ' + icon('down'), 'booking-type', 'outline')}
      ${button('Filters ' + icon('filter'), 'search-filters', 'outline')}
    </div>
    <div class="results-head"><strong id="results-count">${facilities.length} results</strong>
      ${button('Sort: ' + state.searchSort + ' ' + icon('down'), 'sort-results', 'outline')}</div>
    <div id="search-results">${searchResults(facilities)}</div>
  </section>`;
}

export function searchResults(facilities) {
  if (!facilities.length) return '<div class="empty-state">No matches. Try a different place or adjust Filters.</div>';
  return `<div class="result-list">${facilities.map(facility => `<article class="result">
    ${img(facility.kind === 'camp' ? 'valley' : 'lookout', '', 'result-photo')}
    <div><span class="facility-tag">${facility.kind === 'camp' ? 'Camping' : 'Timed Entry'}</span>
      <h2>${button(e(facility.name), '', 'link', `data-open-facility="${facility.id}"`)}</h2>
      <p>${e(facility.park)} · ${facility.distance.toFixed(1)} mi</p>
      <p>${facility.kind === 'camp' ? `${facility.count} campsites` : '2 ticket types'} · ${facility.rating} stars</p>
    </div></article>`).join('')}</div>`;
}

export function lineTitle(world, line) {
  if (line.kind === 'ticket') return world.ticket_types[line.ticket].name;
  const site = world.sites.find(item => item.id === line.site);
  return `Site ${site.number}, Loop ${site.loop}`;
}

function datesFor(world, line) {
  if (line.kind === 'ticket') {
    return [['Date', dayText(line.date)], ['Entry Window', windowText(world.ticket_types[line.ticket], line.slot)]];
  }
  return [['Check In', dayText(line.date)], ['Check Out', dayText(shift(line.date, line.nights))]];
}

function datesInline(world, line) {
  return `<div class="order-dates">${datesFor(world, line).map(([label, value]) => `<div><span>${label}</span><strong>${value}</strong></div>`).join('')}</div>`;
}

const costRow = (name, amount, className = '') => `<div class="cost-row ${className}"><span>${name}</span><strong>${money(amount)}</strong></div>`;

function charges(line) {
  return `${line.kind === 'camp' ? costRow('Camping Use Fee', line.price) : ''}
    ${costRow(line.kind === 'camp' ? 'Reservation Fee' : 'Vehicle Ticket Processing Fee', line.fee)}`;
}

export function progress(stage) {
  return `<nav class="checkout-track" aria-label="Checkout progress"><ol>${['Order Detail', 'Shopping Cart', 'Payment', 'Confirmation'].map((step, i) =>
    `<li class="${i === stage ? 'current' : i < stage ? 'passed' : ''}" ${i === stage ? 'aria-current="step"' : ''}><span class="progress-point">${i < stage ? '✓' : ''}</span><span>${step}</span></li>`).join('')}</ol></nav>`;
}

function totalFor(items) {
  return items.reduce((sum, item) => sum + item.price + item.fee, 0);
}

function orderSummary(world, items, actions, details = false) {
  const total = totalFor(items);
  return `<aside class="order-summary ${details ? 'details-summary' : ''}">
    ${details ? img('valley', 'Campground setting', 'summary-photo') : '<h2>Order Summary</h2>'}
    ${items.map(line => `<section class="summary-line">
      <div class="summary-heading"><strong>${e(details ? lineTitle(world, line) : world.facilities[line.facility].name)}</strong>${details ? '' : `<strong>${money(line.price + line.fee)}</strong>`}</div>
      <p>${e(details ? world.facilities[line.facility].name : lineTitle(world, line))}</p>
      ${details ? datesInline(world, line) + charges(line) : `<span>${rangeText(line.date, line.kind === 'camp' ? shift(line.date, line.nights) : line.date)}</span>`}
    </section>`).join('')}
    <div class="summary-totals">${costRow('Subtotal', total)}${details ? '' : costRow('Tax', 0)}
      ${costRow('Total Cost', total, 'grand-total')}</div>
    <div class="summary-actions">${actions}</div>
  </aside>`;
}

const continueShopping = () => button('Continue Shopping', 'continue-shopping', 'outline full');
const check = (id, label, value) => `<label class="check-label"><input type="checkbox" id="${id}" ${value ? 'checked' : ''}><span>${label}</span></label>`;

export function orderDetails(world, line, state) {
  const contact = state.contact || line.contact;
  const site = world.sites.find(item => item.id === line.site);
  const max = site?.people || 1;
  const name = line.kind === 'camp' ? 'Group Leader Details' : 'Ticket Holder Details';
  const form = `<h3>${name} ${icon('info')}</h3><div class="contact-fields">
      ${field('leader-first', 'First Name' + required, contact.first, 'maxlength="50" required')}
      ${field('leader-last', 'Last Name' + required, contact.last, 'maxlength="50" required')}
      ${field('leader-email', 'Email' + required, contact.email, 'type="email" maxlength="120" required')}
      ${field('leader-phone', 'Phone Number' + required, contact.phone, 'type="tel" maxlength="30" required')}
      <div>${field('leader-postal', 'Postal Code' + required, contact.postal, 'maxlength="16" required')}
         ${check('leader-international', 'Is International', contact.international)}</div>
    </div>`;
  const group = site ? `<h3 class="group-size-heading">Group Size ${icon('info')}</h3>
    ${check('same-group', 'Group size is the same for each campsite', state.sameGroup)}
    <div class="group-size"><span>${e(lineTitle(world, line))} <span class="muted">(min: 1, max: ${max})</span></span>
      <div class="stepper">${button('−', 'size-minus', '', 'aria-label="Decrease group size"')}
        <output id="group-size">${state.groupSize}</output>${button('+', 'size-plus', '', 'aria-label="Increase group size"')}</div>
    </div>` : '';
  return `${progress(0)}<section class="checkout-layout">
    <div class="checkout-main">
      <h1>Order Details</h1><div class="subhead">${e(world.facilities[line.facility].name)}</div>
      <div class="hold-note">${icon('info')} <span>You have 15 minutes to complete the order details for this reservation.</span>
        ${button('Show Details ' + icon('down'), 'show-hold-details', 'link')}</div>
      ${state.showHold ? '<p class="hold-details-note">Your checkout uses the hold timer in the header. Complete payment before the timer reaches 00:00.</p>' : ''}
      <p class="required-note">* indicates a field that must be filled before proceeding to cart.</p>
      <article class="details-card"><header>
        <strong>${e(world.facilities[line.facility].name)}</strong>
        <div>${site ? button('Modify Campsites / Dates', 'details-modify', 'link') : ''} ${button('Remove', 'details-remove', 'link', `data-remove="${line.id}"`)}</div>
      </header>${form}${group}
      ${state.contactError ? `<p class="error-text" id="contact-error">${e(state.contactError)}</p>` : '<p class="error-text" id="contact-error" hidden></p>'}
      </article>
    </div>
    <div>${orderSummary(world, [line], button('Proceed to Cart', 'proceed-cart', 'primary full') + continueShopping(), true)}
      ${button(icon('rules') + ' Click here for Cancellations/Fees Information', 'order-fees', 'link')}
    </div>
  </section>`;
}

export function shoppingCart(world) {
  const expired = world.last_expired && world.cart.every(item => item.created_at <= world.last_expired.at);
  return `${progress(1)}<section class="checkout-layout cart-screen">
    <div class="checkout-main"><h1>Shopping Cart</h1>
      ${expired ? '<p class="error-text expiry">A hold in your cart expired. Select new dates to book that item again.</p>' : ''}
      ${world.cart.length ? world.cart.map(line => `<article class="cart-line">
        <header><div><h3>${e(lineTitle(world, line))}</h3><p>${e(world.facilities[line.facility].name)}</p></div>
          <strong>${money(line.price + line.fee)}</strong><div class="cart-actions">
          ${button('Modify', '', 'link', `data-modify-cart="${line.id}"`)}
          ${button('Remove', '', 'link', `data-remove="${line.id}"`)}</div>
        </header>
        ${charges(line)}
        <div class="cart-info">${datesInline(world, line)}
          <div><span>${line.kind === 'camp' ? 'Group Leader' : 'Ticket Holder'}</span> <strong>${e(line.contact.first + ' ' + line.contact.last)}</strong></div></div>
          <div class="cart-group"><span>${line.state === 'Details' ? 'Order details required' : line.kind === 'camp' ? 'Group Size' : 'Quantity'}</span><strong>${line.size}</strong></div>
      </article>`).join('') : '<div class="empty-state">Your shopping cart is empty.</div>'}
    </div>
    ${orderSummary(world, world.cart, button('Proceed to Payment', 'proceed-payment', 'primary full', disable(!world.cart.length || world.cart.some(item => item.state === 'Details'))) + continueShopping())}
  </section>`;
}

function walletOptions(world, state) {
  return `<section class="wallet-options"><h3>Payment Method</h3>
    ${world.account.wallet.map(card => button(e(card.label), '', 'outline', `data-card="${card.id}" aria-pressed="${state.method === 'saved' && state.card === card.id}"`)).join('')}
    ${button('Use a different card', 'new-card', 'link', `aria-pressed="${state.method === 'new'}"`)}
  </section>`;
}

export function payment(world, state) {
  if (state.paymentReview) {
    const selected = world.account.wallet.find(card => card.id === state.card);
    const label = state.method === 'saved' ? selected?.label : `Card ending in ${state.cardForm.number.replace(/\D/g, '').slice(-4)}`;
    return `${progress(2)}<section class="checkout-layout payment-screen">
      <div class="checkout-main"><h1>Review Your Order</h1>
        <div class="review-box"><h2>Payment Method</h2><p>${e(label)}</p>${button('Edit Payment Info', 'edit-payment', 'outline')}</div>
        ${world.cart.map(item => `<div class="review-box"><h2>${e(lineTitle(world, item))}</h2>${datesInline(world, item)}</div>`).join('')}
      </div>
      ${orderSummary(world, world.cart, button('Place Order', 'place-order', 'primary full') + button('Return to Cart', 'return-cart', 'outline full'))}
    </section>`;
  }
  const next = button('Next', 'payment-next', 'primary');
  return `${progress(2)}<section class="checkout-layout payment-screen">
    <div class="checkout-main"><h1>Payment Info</h1>
      ${world.account.wallet.length ? walletOptions(world, state) : ''}
      ${state.method === 'new' ? `<div class="card-entry">
        <div class="card-picture" aria-hidden="true"><i></i><div>•••• &nbsp; •••• &nbsp; •••• &nbsp; ••••</div>
          <div class="card-picture-footer"><span>YOUR NAME HERE</span><span>VALID THRU<br>••/••</span></div></div>
        <div>
          ${field('card-name', 'Name on Credit Card' + required, state.cardForm.name, 'maxlength="100"')}
          ${field('card-number', 'Credit Card Number' + required, state.cardForm.number, 'inputmode="numeric" maxlength="24"')}
          <div class="card-expiry">
            <label>Month${button(e(state.cardForm.month ? String(state.cardForm.month).padStart(2, '0') : 'MM') + ' ' + icon('down'), 'card-month', 'outline full')}</label>
            <label>Year${button(e(state.cardForm.year || 'YYYY') + ' ' + icon('down'), 'card-year', 'outline full')}</label>
          </div>
          ${field('card-security', 'Security Code' + required, state.cardForm.security, 'type="password" inputmode="numeric" maxlength="4"')}
          ${next}
        </div></div>` : next}
    </div>
    ${orderSummary(world, world.cart, button('Return to Cart', 'return-cart', 'outline full'))}
  </section>`;
}

export function confirmation(world) {
  const rows = world.reservations.filter(item => world.last_confirmation.includes(item.id));
  return `${progress(3)}<section class="checkout-layout confirmation-screen"><div class="checkout-main">
    <h1>Reservation Confirmed</h1>
    ${world.receipt ? `<div class="success-box"><strong>Thank you for your reservation.</strong><p>Confirmation sent to ${e(world.receipt.email)}.</p></div>` : ''}
    ${rows.map(item => `<article class="review-box"><h2>${e(lineTitle(world, item))}</h2>
      <p>Confirmation number <strong>${e(item.id)}</strong></p>${datesInline(world, item)}
      ${item.kind === 'ticket' ? `<div class="ticket-receipt">
        <canvas width="145" height="145" data-reservation-code="${e(item.id)}" aria-label="Entry QR code for ${e(item.id)}"></canvas>
        <p>Show this QR code and your park pass or entrance fee at the entrance. Arrive during your entry window.</p>
      </div>` : ''}
    </article>`).join('')}
    ${button('View Reservations', 'view-reservations', 'outline')}
    </div>${world.receipt ? orderSummary(world, rows, continueShopping()) : ''}</section>`;
}

export function profile(world, state) {
  const pageSize = 6;
  const list = world.reservations.filter(item => state.past ? item.state !== 'Confirmed' : item.state === 'Confirmed')
    .sort((a, b) => b.date.localeCompare(a.date));
  const start = state.reservationPage * pageSize;
  return `<section class="container profile"><h1>My Account</h1>
    <nav class="tabs account-tabs" aria-label="Account sections">${button('Reservations', 'profile-reservations', state.view === 'reservations' ? 'active' : '', 'data-nav="reservations"')}
    ${button('Availability Alerts', 'profile-alerts', state.view === 'alerts' ? 'active' : '', 'data-nav="alerts"')}</nav>
    ${state.view === 'alerts' ? `<h2>Availability Alerts</h2>
    ${world.alerts.length ? `<div class="account-list">${world.alerts.map(alert => `<article>
      <strong>${e(alert.kind === 'camp' ? world.facilities[alert.listing].name : world.ticket_types[alert.listing].name)}</strong>
      <span>${rangeText(alert.date, alert.end)}</span>
      <span>${alert.kind === 'camp' ? `${alert.people} people${alert.equipment ? ' · ' + e(alert.equipment) : ''}` : windowText(world.ticket_types[alert.listing], alert.slot)}</span>
    </article>`).join('')}</div>` : '<div class="empty-state">You don’t have an availability alert yet.</div>'}`
    : `<div class="profile-heading"><h2>Reservations</h2><div class="profile-toggle">
      ${button('Upcoming', 'upcoming-reservations', 'outline', `aria-pressed="${!state.past}"`)}
      ${button('Past', 'past-reservations', 'outline', `aria-pressed="${state.past}"`)}
    </div></div>
    ${list.length ? `<div class="account-list">${list.slice(start, start + pageSize).map(item => `<article>
      ${button(e(lineTitle(world, item)), '', 'link', `data-booking="${item.id}"`)}
      <span>${e(item.id)}</span><span>${rangeText(item.date, item.kind === 'camp' ? shift(item.date, item.nights) : item.date)}</span>
      <strong>${e(item.state)}</strong>
    </article>`).join('')}</div>
    <div class="pager">${square('left', 'past-previous', 'Previous reservations', '', disable(!state.reservationPage))}
     <span>${start + 1}–${Math.min(start + pageSize, list.length)} of ${list.length}</span>
     ${square('right', 'past-next', 'Next reservations', '', disable(start + pageSize >= list.length))}</div>` : '<div class="empty-state">You don’t have any reservations in this list.</div>'}`}
    </section>`;
}

export function bookingDetails(world, item) {
  const now = world.clock.now;
  const camping = item.kind === 'camp';
  const cancelAt = camping ? localTime(item.date, 12)
    : localTime(item.date, world.ticket_types[item.ticket].windows[item.slot][0], 'mountain') - DAY;
  const canCancel = item.state === 'Confirmed' && (camping ? now < cancelAt : now <= cancelAt);
  const canChange = camping && item.state === 'Confirmed' && now < localTime(item.date, 0) &&
    (!item.booked_after_window || now >= item.created_at + 18 * DAY);
  return `<h2>${e(lineTitle(world, item))}</h2><p><strong>${e(item.id)}</strong> · ${e(item.state)}</p>
    ${datesInline(world, item)}${costRow('Total Cost', item.price + item.fee + item.change_fee)}
    ${item.state === 'Cancelled' ? costRow('Refund', item.refund) : ''}
    ${canChange || canCancel ? `<div class="dialog-actions">
      ${canChange ? button('Change Reservation', 'start-booking-change', 'outline') : ''}
      ${canCancel ? button('Cancel Reservation', 'start-booking-cancel', 'outline') : ''}
    </div>` : ''}`;
}

export function checkoutDates(world, item) {
  return datesInline(world, item);
}

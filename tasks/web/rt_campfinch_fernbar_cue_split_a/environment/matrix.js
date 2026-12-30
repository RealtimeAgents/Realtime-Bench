import {
  $, SITE_TYPE, STATUS, button, dayText, delta, disable, escape as e, icon, img, money, month,
  shift, shortDate, square, weekday,
} from './format.js';

export const sortOptions = ['Availability, Flexible', 'Availability, Date Range', 'Site Number', 'Loop'];
export const matrixLimit = (world, state) => state.tight ? 6 : !world.account ? 2 : state.expanded ? 4 : 5;
const maximumDays = state => state.expanded ? 15 : 10;
const range = (day, count) => Array.from({length: count}, (_, i) => shift(day, i));

function normalized(value) {
  return value.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
}

export function fits(site, filters) {
  if (site.people < filters.people || (filters.accessible && !site.accessible)) return false;
  return filters.equipment.every(name => name in site.equipment && (!site.equipment[name] || site.equipment[name] >= filters.length));
}

export function statusAt(world, site, date, held = null) {
  if (held && held.site === site && date >= held.date && date < shift(held.date, held.nights)) return 'A';
  const index = delta(date, world.calendar_start);
  return world.calendar[site]?.[index] || 'X';
}

export function nightsAvailable(world, site, date, nights, held = null) {
  if (!nights || nights > 7) return false;
  return range(date, nights).every((day, i) => {
    const status = statusAt(world, site, day, held);
    return status === 'A' || i > 0 && status === 'N';
  });
}

export function filteredSites(world, state) {
  const query = normalized(state.siteSearch.trim());
  const filters = state.filters;
  const result = world.sites.filter(site => site.facility === state.facility &&
    (!query || normalized(`${site.number} ${site.loop}`).includes(query)) && fits(site, filters) &&
    (!filters.online || /[ARN]/.test(world.calendar[site.id])));
  if (state.sort === 'Site Number') return result.sort((a, b) => a.number.localeCompare(b.number));
  if (state.sort === 'Loop') return result.sort((a, b) => a.loop.localeCompare(b.loop) || a.number.localeCompare(b.number));
  if (state.sort === 'Availability, Date Range') {
    // Stable ordering is by the dates and inventory at the time the sort was requested.
    const frozen = state.sortedSites;
    return result.sort((a, b) => (frozen.get(a.id) ?? 999) - (frozen.get(b.id) ?? 999));
  }
  return result;
}

export function buildSort(world, state) {
  const date = state.sortDay || state.from || state.date;
  const nights = !state.sortDay && state.to && state.from ? Math.max(1, delta(state.to, state.from)) : 1;
  const scored = world.sites.filter(site => site.facility === state.facility).map(site => {
    const statuses = range(date, nights).map(day => statusAt(world, site.id, day));
    const total = statuses.filter(status => status === 'A').length;
    return [site.id, total];
  }).sort((a, b) => b[1] - a[1]);
  state.sortedSites = new Map(scored.map(([id], index) => [id, index]));
}

export function visibleDates(world, state) {
  const index = delta(state.date, world.calendar_start);
  return range(state.date, Math.min(maximumDays(state), world.calendar_days - index));
}

export function matrixKey(world, state) {
  const siteList = filteredSites(world, state);
  const limit = matrixLimit(world, state);
  const offset = state.sitePage * limit;
  const dates = visibleDates(world, state);
  return JSON.stringify([dates, siteList.length, state.selection, state.mapSite, state.sitePage, state.list, state.expanded,
    world.cart.map(line => line.id), siteList.slice(offset, offset + limit).map(site => [site.id, ...dates.map(day => statusAt(world, site.id, day))])]);
}

function monthHeader(dates) {
  const end = dates[dates.length - 1];
  const text = month(dates[0]) === month(end) ? month(dates[0]) : `${month(dates[0])} / ${month(end)}`;
  return `<div class="matrix-month"><span>${text}</span></div>`;
}

function statusGlyph(status) {
  return status === 'N' ? '<span class="nyr">NYR</span>' : status;
}

function cell(site, day, status, state) {
  const selection = state.selection;
  const sameSite = selection?.site === site.id;
  const end = sameSite ? shift(selection.date, selection.nights) : '';
  const chosen = sameSite && day >= selection.date && day < end;
  const checkout = day === end;
  const multiNight = sameSite && selection.nights > 1;
  const afterCheckout = multiNight && day === shift(end, 1);
  const afterAnchor = sameSite && day > selection.date && delta(day, selection.date) < 7;
  const clickable = status === 'A' || chosen || afterAnchor && status === 'N';
  const label = `Site ${site.number}, ${dayText(day)}, ${chosen ? 'Selected, ' : checkout ? 'Checkout, ' : ''}${STATUS[status]}`;
  const start = chosen && day === selection.date;
  const selectionGraphic = start || checkout && multiNight ? icon('check') : chosen ? '' : statusGlyph(status);
  return `<td class="day-cell status-${status} ${chosen ? 'chosen' : ''} ${checkout ? 'checkout-day' : ''} ${start ? 'checkin-day' : ''} ${afterCheckout ? 'post-checkout' : ''}"
      data-site="${site.id}" data-date="${day}" data-status="${status}">
    ${clickable ? button(selectionGraphic, '', 'cell-button',
      `data-cell-site="${site.id}" data-cell-date="${day}" aria-label="${e(label)}"`)
      : `<span class="cell-text" aria-label="${e(label)}">${selectionGraphic}</span>`}
    ${checkout && multiNight ? `<span class="date-tooltip">Check Out: ${shortDate(day)}. <strong>${selection.nights} night stay</strong></span>` : ''}
    ${checkout && multiNight || start && !multiNight
      ? square('close', 'remove-selection', 'Remove selection', 'remove-selection') : ''}
  </td>`;
}

function headControl(label, type) {
  return button(`${label}${icon('up-triangle')}`, '', 'head-control', `data-sort-table="${type}"`);
}

function table(world, sites, dates, state, held) {
  return `${monthHeader(dates)}<table class="camp-matrix" aria-label="Campsite availability">
    <colgroup><col class="site-col"><col class="loop-col">${dates.map(() => '<col>').join('')}</colgroup>
    <thead><tr><th>${headControl('Sites', 'Site Number')}</th><th>${headControl('Loop', 'Loop')}</th>
      ${dates.map(day => `<th scope="col">${button(`<span class="weekday">${weekday(day)}</span><strong>${Number(day.slice(-2))}</strong>${icon('up-triangle')}`,
        '', 'head-control', `data-sort-day="${day}" aria-label="Sort availability for ${dayText(day)}"`)}</th>`).join('')}</tr></thead>
    <tbody>${sites.map(site => {
      const chosen = state.selection?.site === site.id;
      const status = day => statusAt(world, site.id, day, held);
      return `<tr class="${chosen ? 'chosen-row' : ''}">
        <th scope="row">${button(site.number + (site.accessible ? ' ' + icon('accessible') : ''), `site-${site.id}`, 'link site-link', `data-site-details="${site.id}"`)}</th>
        <td class="loop-cell">${chosen && !state.expanded ? button(icon('map') + ' Map', '', 'link', `data-map-site="${site.id}"`) : e(site.loop)}</td>
        ${dates.map(day => cell(site, day, status(day), state)).join('')}</tr>`;
    }).join('')}</tbody></table>`;
}

function listView(world, sites, dates, state, held) {
  return `<div class="list-layout">${sites.map(site => {
    const date = dates.find(day => statusAt(world, site.id, day, held) === 'A');
    return `<article><div>${button(`Site ${site.number}`, `site-${site.id}`, 'link', `data-site-details="${site.id}"`)}
      <span>${e(site.loop)} · ${SITE_TYPE[site.category]}</span></div>
      <div>${date
    ? button(dayText(date), '', 'outline', `data-cell-site="${site.id}" data-cell-date="${date}" aria-label="Select Site ${site.number}, ${dayText(date)}"`)
    : '<span class="muted">No dates available in this range</span>'}</div>
    </article>`;
  }).join('')}</div>`;
}

function selectionBar(world, state, held) {
  const selection = state.selection;
  if (!selection) {
    return `<div class="selection-bar">
      ${button(icon('bell') + ' Set Availability Alert', 'matrix-alert', 'primary')}
      <span class="nothing-selected">No Campsites Selected</span>
      ${button(state.edit?.reservation ? 'Review Changes' : 'Add to Cart', 'add-to-cart', 'primary', 'disabled')}
    </div>`;
  }
  const site = world.sites.find(row => row.id === selection.site);
  const isHeld = world.cart.some(line => line.site === selection.site && line.date === selection.date
    && line.nights === selection.nights && line.id !== held?.id);
  const available = isHeld || nightsAvailable(world, selection.site, selection.date, selection.nights, held);
  return `<div class="selection-bar has-selection">
    <div class="selected-stay"><span>Site ${site.number}, Loop ${e(site.loop)}</span>
      <div class="stay-dates"><span>${selection.nights} ${selection.nights === 1 ? 'Night' : 'Nights'} Stay</span>
        <span>${shortDate(selection.date)} - ${shortDate(shift(selection.date, selection.nights))}</span></div></div>
    <div class="selected-price"><strong>${money(site.nightly * selection.nights)}</strong><span>+ Fees &amp; Taxes</span></div>
    ${available ? '' : '<strong class="selection-unavailable">No longer available</strong>'}
    ${button(icon('clear') + ' Clear selection', 'clear-selection', 'link')}
    ${button(state.edit?.reservation ? 'Review Changes' : isHeld ? 'In Your Cart' : 'Add to Cart',
      'add-to-cart', 'primary', disable(!available || isHeld))}
  </div>`;
}

function patchTable(target, html) {
  const staging = document.createElement('template');
  staging.innerHTML = html;
  const oldCells = target.querySelectorAll('[data-site][data-date]');
  const nextCells = staging.content.querySelectorAll('[data-site][data-date]');
  if (!oldCells.length || oldCells.length !== nextCells.length) {
    target.replaceChildren(staging.content);
    return;
  }
  if ([...oldCells].some((cell, i) => cell.dataset.site !== nextCells[i].dataset.site || cell.dataset.date !== nextCells[i].dataset.date)) {
    target.replaceChildren(staging.content);
    return;
  }
  [...oldCells].forEach((cell, i) => {
    const next = nextCells[i];
    if (cell.className !== next.className || cell.innerHTML !== next.innerHTML) cell.replaceWith(next);
  });
}

export function refreshMatrix(world, state, local = false) {
  const region = $('matrix');
  if (!region) return;
  const limit = matrixLimit(world, state);
  const sites = filteredSites(world, state);
  const dates = visibleDates(world, state);
  const lastPage = Math.max(0, Math.ceil(sites.length / limit) - 1);
  state.sitePage = Math.min(lastPage, state.sitePage);
  const start = state.sitePage * limit;
  const visible = sites.slice(start, start + limit);
  const held = state.edit?.reservation
    ? world.reservations.find(item => item.id === state.edit.reservation)
    : world.cart.find(item => item.id === state.edit?.item);
  const html = !visible.length ? '<div class="empty-state">No campsites match your search or filters.</div>'
    : state.list ? listView(world, visible, dates, state, held) : table(world, visible, dates, state, held);
  if (local) region.innerHTML = html;
  else patchTable(region, html);
  const bar = selectionBar(world, state, held);
  // Reconcile button state only when its selection or availability changes.
  if ($('selection-bar').innerHTML !== bar) $('selection-bar').innerHTML = bar;
  $('sort-label').textContent = state.sort;
  $('prior-days').disabled = state.date <= world.calendar_start;
  $('next-days').disabled = delta(state.date, world.calendar_start) + maximumDays(state) >= world.calendar_days;
  if (local || !$('site-pager').firstElementChild) {
    $('site-pager').innerHTML = sites.length ? `<div class="pager">
      ${square('left', 'previous-sites', 'Previous campsites', '', disable(!state.sitePage))}
      <span>${start + 1}–${Math.min(start + limit, sites.length)} of ${sites.length} campsites</span>
      ${square('right', 'next-sites', 'More campsites', '', disable(state.sitePage >= lastPage))}
    </div>` : '';
  }
  drawMap(world, state, visible);
}

function road(ctx, width, color, points) {
  ctx.beginPath();
  ctx.moveTo(...points[0]);
  for (const point of points.slice(1)) point.length === 2 ? ctx.lineTo(...point) : ctx.bezierCurveTo(...point);
  ctx.lineWidth = width;
  ctx.strokeStyle = color;
  ctx.lineCap = 'round';
  ctx.stroke();
}

function polygon(ctx, color, points) {
  ctx.beginPath();
  ctx.moveTo(...points[0]);
  for (const point of points.slice(1)) point.length === 2 ? ctx.lineTo(...point) : ctx.bezierCurveTo(...point);
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
}

function dot(ctx, x, y, radius, fill, stroke, border) {
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, Math.PI * 2);
  ctx.fillStyle = fill;
  ctx.fill();
  ctx.strokeStyle = stroke;
  ctx.lineWidth = border;
  ctx.stroke();
}

function coordinates(site, i) {
  const band = Math.floor(i / 16);
  const slot = i % 16;
  return [197 + (slot % 8) * 25 + band * 20 + (site.lat % .014) * 260,
    245 + band * 105 + (slot >= 8 ? 34 : 0) - slot % 8 * 8 + (site.lon % .035) * 340];
}

function closeMap(ctx, canvas, places, visibleIds, state) {
  const activeIndex = places.findIndex(place => place.id === state.mapSite);
  if (activeIndex < 0) return '';
  const end = Math.min(places.length, Math.max(29, activeIndex + 16));
  const nearby = places.slice(Math.max(0, end - 29), end).filter(site => site.id !== state.mapSite);
  const aerial = state.mapLayer === 'satellite';
  const zoom = state.mapZoom;
  const scaleY = state.mapTilt ? zoom * .85 : zoom;
  const centerX = canvas.width / 2, centerY = 488;
  const xOffset = (1 - zoom) * centerX, yOffset = (1 - scaleY) * centerY;
  ctx.setTransform(zoom, 0, 0, scaleY, xOffset, yOffset);
  polygon(ctx, aerial ? '#566e4d' : '#b3e39a', [[-220, 380], [128, 359], [430, 283], [743, 213], [1100, 117], [1100, 1200], [-230, 1200]]);
  const main = [[-180, 614], [134, 483, 266, 457, 447, 386], [626, 329, 708, 278, 824, 250]];
  const east = [[593, -158], [716, 98, 775, 115, 824, 250], [858, 349, 900, 472, 877, 631], [861, 752, 842, 852, 872, 1130]];
  const south = [[55, 920], [173, 848, 257, 778, 381, 753], [516, 726, 638, 755, 754, 766], [819, 770, 875, 785, 1020, 770]];
  for (const path of [main, east, south]) road(ctx, 20, aerial ? '#d7d1bf' : '#fff', path);
  polygon(ctx, '#d0cfc1', [[192, 684], [246, 646], [266, 658], [278, 685], [235, 699], [244, 725], [221, 738]]);
  polygon(ctx, '#d0cfc1', [[7, 687], [28, 664], [53, 679], [42, 723], [11, 719]]);

  const markerRows = [
    {count: 10, x: 24, y: 437, rise: 19},
    {count: 11, x: centerX - 445, y: centerY + 100, rise: 20},
    {count: 8, x: 99, y: 742, rise: 13},
  ];
  // Leave the middle slot open for the selected site beneath the card.
  const positions = markerRows.flatMap(({count, x, y, rise}) =>
    Array.from({length: count}, (_, column) => [x + column * 89, y - column * rise]))
    .filter(([x, y]) => x !== centerX || y !== centerY);
  const markers = nearby.map((site, i) => {
    const [x, y] = positions[i];
    return {site, x, y: y + (site.lat % .01) * 500};
  });
  markers.push({site: places[activeIndex], x: centerX, y: centerY});
  const marks = [];
  for (const {site, x, y} of markers) {
    const px = (x * zoom + xOffset) / canvas.width * 100;
    const py = (y * scaleY + yOffset) / canvas.height * 100;
    const chosen = site.id === state.mapSite;
    if ((visibleIds.has(site.id) || chosen) && px > 4 && px < 96 && py > 8 && py < 94) {
      const glyph = icon(site.category === 'rv' ? 'rv' : 'tent');
      const access = site.accessible ? icon('accessible', 'map-accessible') : '';
      marks.push(button(`${glyph}${access}<span class="map-point-label">${site.number}</span>`, '', `map-point zoomed ${chosen ? 'chosen' : ''}`,
        `data-map-site="${site.id}" aria-label="Map Site ${site.number}" style="--x:${px}%;--y:${py}%"`));
    } else {
      dot(ctx, x, y, 32, '#4c7da9', '#f6fbf3', 4);
      polygon(ctx, '#a3b1bc', [[x-29,y+7], [x-25,y-17], [x-4,y-29], [x+11,y-29], [x-20,y+21]]);
      polygon(ctx, '#f6fbf3', [[x-15,y+11], [x,y-16], [x+15,y+11], [x+5,y+11], [x,y-1], [x-5,y+11]]);
      ctx.font = 'bold 28px sans-serif';
      ctx.textAlign = 'center';
      ctx.lineWidth = 5;
      ctx.strokeStyle = '#f0f7df';
      ctx.strokeText(site.number, x, y + 55);
      ctx.fillStyle = '#141b20';
      ctx.fillText(site.number, x, y + 55);
    }
  }
  return marks.join('');
}

function mapCard(world, state) {
  const site = world.sites.find(row => row.id === state.mapSite);
  if (!site) return '';
  const choice = state.selection?.site === site.id && state.selection;
  const day = choice?.date || state.from || state.date;
  const end = shift(day, choice?.nights || 1);
  const held = world.cart.find(line => line.site === site.id && line.date === day && line.nights === (choice?.nights || 1));
  const available = Boolean(held) || nightsAvailable(world, site.id, day, choice?.nights || 1);
  return `<article class="map-card">
    ${img(site.photo, 'Campsite parking pad')}
    ${square('close', 'close-map-card', 'Close site map card')}
    <h3>Site ${site.number} - Loop ${e(site.loop)}</h3>
    <p>${SITE_TYPE[site.category].toUpperCase()}</p>
    <div class="map-status"><strong>${held ? 'In Your Cart' : available ? 'Available' : 'Availability'}</strong><span>${shortDate(day)} to ${shortDate(end)}</span></div>
    ${button('View Details', 'map-view-details', 'link', `data-site-details="${site.id}"`)}
  </article>`;
}

export function drawMap(world, state, visible) {
  const canvas = $('camp-map');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const places = world.sites.filter(site => site.facility === state.facility);
  const card = mapCard(world, state);
  if ($('map-card').innerHTML !== card) $('map-card').innerHTML = card;
  const markerIds = new Set(visible.map(site => site.id));
  const scale = state.mapZoom;
  const dx = (1 - scale) * 330;
  const dy = (1 - scale) * 270;
  const key = JSON.stringify([state.facility, [...markerIds], scale, dx, dy, state.mapSite, state.mapLayer, state.mapTilt, state.mapLabels]);
  if (canvas.dataset.key === key) return;
  canvas.dataset.key = key;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  const aerial = state.mapLayer === 'satellite';
  ctx.fillStyle = aerial ? '#44553b' : '#cedeb1';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  if (state.mapSite) {
    $('map-markers').innerHTML = closeMap(ctx, canvas, places, markerIds, state);
    return;
  }
  ctx.setTransform(scale, 0, 0, scale * (state.mapTilt ? .82 : 1), dx, dy);
  polygon(ctx, aerial ? '#526446' : '#b3e49a', [[-180, -40], [122,-40], [113,43,19,83,92,151], [153,260,66,268,-140,430]]);
  polygon(ctx, aerial ? '#556849' : '#afe297', [[153,258], [235,205,372,149,388,228], [405,370,487,355,528,409],
    [591,452], [665,773,575,820,583,990], [210,995], [58,426,123,411,153,258]]);
  polygon(ctx, aerial ? '#526446' : '#bdde9e', [[634,-95],[990,-30],[1180,275],[987,468],[835,357],[688,328],[646,135]]);
  road(ctx, 42, aerial ? '#6e9b90' : '#77c9e1', [[190,-110],[239,-46,299,45,358,112],[409,166,432,240,511,235],
    [610,230,634,245,690,310],[734,382,798,326,799,421],[795,457,774,505,893,576],[913,639,810,703,973,710]]);
  const side = [[-32,192],[16,137,51,98,97,85],[140,83,170,50,230,29],[272,20,290,5,314,0],[451,-9,518,8,604,43],[685,72,748,26,948,93]];
  const branch = [[46,114],[71,149,92,203,111,256],[139,335,127,380,183,435],[266,541,327,452,386,490],[464,547,460,731,594,843]];
  road(ctx, 12, aerial ? '#c6c4b2' : '#fff', side);
  road(ctx, 12, aerial ? '#d3cbba' : '#fff', branch);
  for (let i = 0; i < 7; i++) {
    const x = 174 + i * 20, y = 253 + i * 105;
    road(ctx, 5, aerial ? '#c1bba3' : '#f8fbf2', [[x-45,y+53],[x-18,y+15,x-8,y-15,x+27,y-35],[x+92,y-71,x+198,y-97,x+201,y-38],
      [x+211,y+14,x+66,y+31,x+30,y-2],[x-28,y-28,x+83,y-36,x+142,y-42]]);
  }
  if (state.mapLabels) {
    ctx.textAlign = 'left';
    ctx.fillStyle = aerial ? '#fff' : '#69544a';
    ctx.font = '600 20px sans-serif';
    ctx.fillText('Needle Creek Bridge', 210, 77);
    ctx.fillText('Alderwake Trailhead', 671, 64);
    ctx.save();
    ctx.translate(105,239); ctx.rotate(1.21); ctx.fillText('Stillneedle Loop Rd', 0, 0); ctx.restore();
  }
  const marks = [];
  places.forEach((place, index) => {
    const [x, y] = coordinates(place, index);
    const selected = place.id === state.mapSite;
    const px = (x * scale + dx) / canvas.width * 100;
    const py = (y * scale * (state.mapTilt ? .82 : 1) + dy) / canvas.height * 100;
    if (markerIds.has(place.id) && px > 9 && px < 93 && py > 9 && py < 94) {
      marks.push(button(scale > 1 ? icon('tent') + `<span class="map-point-label">${place.number}</span>` : '', '', `map-point ${selected ? 'chosen' : ''} ${scale > 1 ? 'zoomed' : ''}`,
        `data-map-site="${place.id}" aria-label="Map Site ${place.number}" style="--x:${px}%;--y:${py}%"`));
    } else {
      dot(ctx, x, y, 6, aerial ? '#8db8d4' : '#8bb4cb', '#4d79a8', 3);
    }
  });
  $('map-markers').innerHTML = marks.join('');
}

export function chooseNight(world, state, site, day) {
  const prior = state.selection;
  let first = day;
  let nights = 1;
  if (prior?.site === site && prior.date !== day) {
    first = prior.date < day ? prior.date : day;
    nights = Math.abs(delta(prior.date, day)) + 1;
  } else if (state.from === day && state.to) {
    nights = delta(state.to, state.from);
  }
  const held = state.edit?.reservation ? world.reservations.find(item => item.id === state.edit.reservation)
    : world.cart.find(item => item.id === state.edit?.item);
  if (!nightsAvailable(world, site, first, nights, held)) {
    if (statusAt(world, site, day, held) !== 'A') return false;
    first = day;
    nights = 1;
  }
  state.selection = {site, date: first, nights};
  state.mapSite = site;
  return true;
}

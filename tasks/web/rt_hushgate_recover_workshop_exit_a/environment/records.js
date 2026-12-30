'use strict';

const recordState = {
  activity: {open:true, targets:[], kinds:[], integrations:[], actors:[], expanded:new Set(), window:null, zoom:null},
  history: {open:true, targets:[], kinds:[], integrations:[], actors:[], expanded:new Set(), window:null, zoom:null},
};
const dateInput = new Intl.DateTimeFormat('sv-SE', {year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',timeZone:'UTC'});
const rangeDate = new Intl.DateTimeFormat('en-US', {month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZone:'UTC'});
const sourceTypes = {alarm:'Alarm',door:'Door',window:'Window',motion:'Motion',environmental:'Environmental',
  tamper:'Tamper',sensor:'Binary sensor',switch:'Switch',light:'Light',input_boolean:'Helper',script:'Script'};
const targetTabs = ['Entities','Areas','Devices','Floors','Labels'];
const windowLength = 3 * 3600;
let historyTooltip = null;
let chartGesture = null;

function currentRecords() {
  return recordState[page];
}

function defaultWindow() {
  const hour = Math.floor(world.epoch / 3600) * 3600 - world.epoch;
  const first = hour - (page === 'history' ? 3600 : 7200);
  return [first, first + windowLength];
}

function rangeText(range) {
  return range.map(value => rangeDate.format(dateAt(value)).replace(',','')).join(' – ');
}

function recordsDateDraft() {
  const [from,to] = currentRecords().window || defaultWindow();
  return {from:dateInput.format(dateAt(from)), to:dateInput.format(dateAt(to))};
}

function parseRecordDate(text) {
  const normal = text.trim().replace(' ','T');
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(normal)) return NaN;
  const date = new Date(normal + ':00Z');
  if (!Number.isFinite(+date) || dateInput.format(date).replace(' ','T') !== normal) return NaN;
  return +date / 1000 - world.epoch;
}

function dateDraftValid(draft) {
  return parseRecordDate(draft.to) > parseRecordDate(draft.from);
}

function applyRecordsDate(draft) {
  const state = currentRecords();
  state.window = [parseRecordDate(draft.from), parseRecordDate(draft.to)];
  state.zoom = null;
  refreshRecords();
}

function moveRecordsRange(direction) {
  const state = currentRecords();
  const [start,end] = state.window || defaultWindow(), width = end - start;
  state.window = [start + direction * width,end + direction * width];
  state.zoom = null;
  refreshRecords();
}

function targetLabel(value) {
  const [type,...parts] = value.split(':');
  const key = parts.join(':');
  return type === 'Entities' ? world.sources[key]?.name || key : key;
}

function targetsOf(type) {
  const entities = Object.values(world.sources);
  if (type === 'Entities') return sortedByName(entities).map(entity => [type + ':' + entity.id, entity.name, entity.id, entityIcon(entity)]);
  const names = new Set(entities.flatMap(entity => type === 'Areas' ? [entity.area] :
    type === 'Devices' ? [entity.device] : type === 'Floors' ? [entity.floor] : entity.labels));
  return [...names].sort().map(name => [type + ':' + name, name, '', type === 'Labels' ? 'list' : 'home']);
}

function entityIcon(entity, state = 'off') {
  if (entity.kind === 'alarm') return 'ringbell';
  if (entity.id === SIREN) return 'siren_on';
  if (entity.kind === 'switch') return 'siren';
  if (entity.kind === 'script') return 'bolt';
  if (entity.kind === 'light') return 'bolt';
  return sensorIcon({type:entity.kind, state});
}

function isTarget(source, target) {
  if (target === 'Entities:' + source.id) return true;
  if (target === 'Areas:' + source.area) return true;
  if (target === 'Devices:' + source.device) return true;
  if (target === 'Floors:' + source.floor) return true;
  return source.labels.some(label => target === 'Labels:' + label);
}

function sourceOptions(property) {
  const entities = Object.values(world.sources);
  if (property === 'kinds') return [...new Set(entities.map(row => row.kind))].map(key => [key,sourceTypes[key] || cap(key)]);
  if (property === 'integrations') return [...new Set(entities.map(row => row.integration))].map(key => [key,key]);
  return [['system','Integrations'],['automation','Automations'],['scripts','Scripts'],['other','Other'],
    ...Object.values(world.users).map(user => [user.id,user.name])];
}

function filteredEntities(state, allowEmpty = false) {
  const some = state.targets.length || state.kinds.length || state.integrations.length;
  if (!some && !allowEmpty) return [];
  return Object.values(world.sources).filter(source =>
    (!state.targets.length || state.targets.some(target => isTarget(source,target))) &&
    (!state.kinds.length || state.kinds.includes(source.kind)) &&
    (!state.integrations.length || state.integrations.includes(source.integration)));
}

function sourceLists(state) {
  const targets = state.targets;
  const showing = page === 'history' ? 'Choose sources to view their history.' : 'Showing all activity. Add targets to narrow it down.';
  const scopes = targets.length ? '<div class="sources-selected"><div class="sources-selected-head">' + icon('up') +
    '<strong>' + (targets.every(value => value.startsWith('Entities:')) ? 'Entities' : 'Targets') + '</strong></div>' +
    targets.map(value => '<div class="selected-source">' + icon(value.startsWith('Entities:') ?
      entityIcon(world.sources[value.slice(9)]) : 'home') + '<span>' + esc(targetLabel(value)) + '</span>' +
      iconButton('remove-' + selectorId(value),'Remove ' + targetLabel(value),'remove-source','close',value) + '</div>').join('') +
    '</div>' : '<div class="sources-placeholder">' + showing + '</div>';
  const filters = [['kinds','Type'],['integrations','Integrations']];
  if (page === 'activity') filters.push(['actors','Triggered by']);
  return '<aside id="sources-pane" class="sources-pane"><div class="source-scope">' + scopes +
    actionButton('add-record-target','Add target','add-source','','soft-button','list_plus') + '</div>' +
    filters.map(([key,label]) => '<section class="source-filter">' +
      actionButton('source-filter-' + key,label,'toggle-source-filter',key,'fold-button',state.expanded.has(key) ? 'up' : 'down') +
      (state.expanded.has(key) ? '<div class="source-filter-options">' + sourceOptions(key).map(([value,text]) =>
        checkField('source-' + key + '-' + selectorId(value),text,key + ':' + value,state[key].includes(value),'record-filter')).join('') +
        '</div>' : '') + '</section>').join('') + '</aside>';
}

function sourceRangeToolbar(state) {
  const count = state.targets.length + state.kinds.length + state.integrations.length + state.actors.length;
  return '<div class="record-toolbar"><div class="record-sources-bar">' +
    actionButton('toggle-record-sources','Sources' + (count ? ': ' + count : ''),'toggle-sources','','soft-button','sliders') +
    (count ? iconButton('clear-sources','Clear filter','clear-sources','filter_remove') : '') + '</div><div class="range-group-toolbar">' +
    iconButton('previous-range','Previous period','move-range','left','-1') +
    '<button type="button" id="record-date-range" data-do="open-date">' + icon('calendar') + '<span>' +
    esc(rangeText(state.window || defaultWindow())) + '</span></button>' +
    iconButton('next-range','Next period','move-range','right','1') + '</div>' +
    (state.zoom ? actionButton('clear-zoom','Reset zoom','reset-zoom','','soft-button','reset') : '') + '</div>';
}

function recordRows(state) {
  const [start,end] = state.window || defaultWindow();
  const allowEmpty = page === 'activity';
  const ids = new Set(filteredEntities(state,allowEmpty).map(source => source.id));
  const cause = row => row.actor_id || (row.via === 'Automation' ? 'automation' : row.via === 'Script' ? 'scripts' : row.via ? 'system' : 'other');
  return world.activity.filter(row => row.at >= start && row.at <= end && ids.has(row.entity_id) &&
    (!state.actors.length || state.actors.includes(cause(row))));
}

function activityRecords(state) {
  let firstDay = '', previousDay = '', html = '';
  const today = formatDay.format(dateAt(0));
  for (const row of recordRows(state)) {
    const date = formatDay.format(dateAt(row.at));
    if (date !== previousDay) {
      const label = (date === today ? 'Today · ' : '') + date;
      if (firstDay) html += '<div class="activity-day">' + esc(label) + '</div>';
      else firstDay = label;
      previousDay = date;
    }
    const friendly = row.kind === 'alarm' ? modeState(row.state) : deviceState(row.state,row.kind);
    const glyph = row.kind === 'alarm' ? alarmIcon(row.state,true) : row.entity_id === SIREN ?
      (row.state === 'on' ? 'siren_on' : 'siren') : entityIcon({id:row.entity_id, kind:row.kind}, row.state);
    const attribution = row.actor ? 'By ' + row.actor : row.via ? 'Via ' + row.via : '';
    html += '<div class="record-row" data-row="' + row.id + '"><time>' + esc(formatTime.format(dateAt(row.at))) + '</time><div class="record-icon ' +
      palette(row.state) + '">' + icon(glyph) + '</div><button type="button" id="activity-' + row.id + '" class="activity-detail-button" data-do="activity-detail" data-value="' +
      row.id + '"><span><strong>' + esc(row.name) + '</strong><span class="activity-arrow"> → </span>' + esc(friendly) + '</span>' +
      (attribution ? '<span class="record-attribution">' + esc(attribution) + '</span>' : '') + '</button></div>';
  }
  return {
    day: firstDay,
    html: html || '<p class="record-empty">No activity in the selected period.</p>',
  };
}

function updateActivityDay(scroller, band) {
  const current = [...scroller.querySelectorAll('.activity-day')].findLast(heading => heading.offsetTop <= scroller.scrollTop);
  const label = current?.textContent || band.dataset.firstDay;
  if (band.textContent !== label) band.textContent = label;
}

function historySegments(source,start,end) {
  const rows = world.activity.filter(row => row.entity_id === source.id && row.at <= end).reverse();
  const before = rows.findLast(row => row.at <= start);
  const relevant = rows.filter(row => row.at > start);
  const segments = [];
  let priorTime = start, prior = before;
  for (const row of relevant.concat([{at:end}])) {
    const length = row.at - priorTime;
    if (length > 0) segments.push({start:priorTime,end:row.at,state:prior?.state || 'unknown',row:prior?.id});
    priorTime = row.at;
    prior = row;
  }
  return segments;
}

const historyIntervals = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 14400, 21600, 43200, 86400, 172800, 604800];
const historyDay = new Intl.DateTimeFormat('en-US', {month:'short', day:'numeric', timeZone:'UTC'});
const historyMonth = new Intl.DateTimeFormat('en-US', {month:'short', year:'numeric', timeZone:'UTC'});

function historyTicks(start, end) {
  const length = end - start;
  const showDateAndTime = length >= 86400 && length < 7 * 86400;
  const desiredInterval = length / (showDateAndTime ? 6 : 9);
  const interval = historyIntervals.find(seconds => seconds >= desiredInterval) || Math.ceil(desiredInterval / 86400) * 86400;
  const formatter = showDateAndTime ? rangeDate : length >= 366 * 86400 ? historyMonth :
    length >= 86400 ? historyDay : interval < 60 ? formatTime : formatShortTime;
  const ticks = [start];
  // Align the grid to UTC time and leave room for the exact endpoints.
  const first = Math.ceil((world.epoch + start) / interval) * interval - world.epoch;
  const endGap = Math.max(length * (showDateAndTime ? 0.14 : 0.075), interval / 3);
  for (let tick = first; tick < end - endGap; tick += interval) {
    if (tick > start + endGap) ticks.push(tick);
  }
  ticks.push(end);
  const labelClass = showDateAndTime ? ' date-time-labels' :
    formatter === formatTime || formatter === historyMonth ? ' wide-labels' : '';
  return '<div class="chart-ticks' + labelClass + '">' +
    ticks.map(tick => '<span style="left:' + (tick - start) / length * 100 + '%">' +
      esc(formatter.format(dateAt(tick))) + '</span>').join('') + '</div>';
}

function historyRecords(state) {
  const sources = filteredEntities(state);
  if (!sources.length) return '<p class="record-empty">Select an entity to see its history.</p>';
  const range = state.zoom || state.window || defaultWindow();
  const start = range[0];
  const end = Math.min(range[1], world.clock.elapsed);
  if (end <= start) return '<p class="record-empty">No history in the selected period.</p>';
  const length = end - start;
  const lanes = sources.map(source => '<div class="chart-lane" data-entity="' + source.id + '"><div class="chart-line">' +
    historySegments(source,start,end).map(segment => {
      const width = ((segment.end - segment.start) / length) * 100;
      const label = source.kind === 'alarm' ? modeState(segment.state) : deviceState(segment.state,source.kind);
      return '<span class="history-segment ' + palette(segment.state) + '" style="width:' + width +
        '%" data-chart-state="' + esc(label) + '" data-start="' + segment.start + '" data-end="' + segment.end + '" data-entity-name="' +
        esc(source.name) + '">' + (width > Math.max(13, label.length * 1.2) ? '<span>' + esc(label) + '</span>' : '') + '</span>';
    }).join('') + '</div><div class="chart-label">' + esc(source.name) + '</div></div>').join('');
  return '<div class="history-chart" id="history-chart" data-start="' + start + '" data-end="' + end +
    '">' + lanes + historyTicks(start,end) + '</div>' + (state.zoom ? historySlider(state) : '');
}

function historyBounds(state) {
  const [start,end] = state.window || defaultWindow();
  return [start,Math.min(end,world.clock.elapsed)];
}

function historySlider(state) {
  const [fullStart,fullEnd] = historyBounds(state);
  const [start,end] = state.zoom;
  const span = Math.max(1,fullEnd - fullStart);
  const width = end - start;
  const position = Math.round(1000 * (start - fullStart) / Math.max(1,span - width));
  const size = Math.round(1000 * width / span);
  return '<div class="history-scroll"><label>Position<input type="range" aria-label="Visible period position" data-history-zoom="position" min="0" max="1000" value="' +
    position + '"></label><label>Zoom<input type="range" aria-label="Visible period width" data-history-zoom="width" min="1" max="1000" value="' +
    size + '"></label></div>';
}

function setHistoryZoom(mode,value) {
  const state = recordState.history;
  if (!state.zoom) return;
  const [left,right] = historyBounds(state);
  const [start,end] = state.zoom;
  const total = right - left;
  const oldWidth = end - start;
  const width = mode === 'width' ? Math.max(1,total * value / 1000) : oldWidth;
  const next = mode === 'position' ? left + (total - width) * value / 1000 : Math.min(start,right - width);
  state.zoom = [next,next + width];
  refreshRecords();
}

function moveHistoryZoom(direction) {
  const state = recordState.history;
  if (!state.zoom) return;
  const [left,right] = historyBounds(state), [start,end] = state.zoom, width = end - start;
  const next = Math.min(right - width,Math.max(left,start + width * direction / 3));
  state.zoom = [next,next + width];
  refreshRecords();
}

function renderRecords() {
  const state = currentRecords(), view = $('view');
  if (chartGesture?.chart.isConnected) return;
  const stamp = JSON.stringify([page, state.open, state.targets, state.kinds, state.integrations, state.actors, [...state.expanded], state.window, state.zoom,
    world.activity[0]?.id, page === 'history' && !chartGesture ? Math.floor(world.clock.elapsed / 5) : null]);
  if (stamp === lastView && view.querySelector('.records')) return;
  lastView = stamp;
  const scroller = $('records-body'), anchored = scroller && preserveScroll ? scroller.scrollTop : 0;
  const anchor = anchored > 0 && scroller ? [...scroller.querySelectorAll('[data-row]')].find(el => el.offsetTop >= anchored) : null;
  const offset = anchor ? anchor.offsetTop - anchored : 0;
  const activity = page === 'activity' ? activityRecords(state) : null;
  const band = activity?.day ? '<div class="activity-day" id="activity-date" data-first-day="' + esc(activity.day) + '">' +
    esc(activity.day) + '</div>' : '';
  view.innerHTML = '<section class="records' + (state.open ? '' : ' sources-closed') + '">' + sourceRangeToolbar(state) +
    '<div class="record-content">' + (state.open ? sourceLists(state) : '') + '<div class="record-main">' + band +
    '<div id="records-body" class="records-body">' + (activity ? activity.html : historyRecords(state)) + '</div></div></div></section>';
  const found = anchor ? view.querySelector('[data-row="' + anchor.dataset.row + '"]') : null;
  const next = $('records-body');
  next.scrollTop = found ? found.offsetTop - offset : anchored;
  if (band) {
    const dateBand = $('activity-date');
    updateActivityDay(next, dateBand);
    next.addEventListener('scroll', () => updateActivityDay(next, dateBand));
  }
  preserveScroll = true;
}

function refreshRecords() {
  lastView = '';
  repaint();
}

function recordDialog(kind) {
  const draft = dialog.draft;
  if (kind === 'date') return ['Select date range', '<p class="dialog-description">Use YYYY-MM-DD HH:MM in UTC.</p>' +
    inputField('record-start','Start date',draft.from,{field:'from'}) + inputField('record-end','End date',draft.to,{field:'to'}),true,''];
  if (kind === 'sources') {
    const type = dialog.opts.type || 'Entities', query = dialog.search.toLowerCase().trim();
    const rows = targetsOf(type).filter(([,name,id]) => !query || name.toLowerCase().includes(query) || id.toLowerCase().includes(query));
    return ['Add target','<div class="source-options-tabs">' + targetTabs.map(name =>
      actionButton('source-tab-' + name.toLowerCase(),name,'target-tab',name,name === type ? 'chosen' : '')).join('') + '</div>' +
      '<input id="target-search" type="search" placeholder="Search ' + type.toLowerCase() + '" aria-label="Search targets" data-dialog-search value="' + esc(dialog.search) +
      '"><div class="target-options">' + rows.map(([value,name,id,glyph]) =>
      checkField('target-' + selectorId(value).replaceAll(':','-').replaceAll(' ','-'),name,value,currentRecords().targets.includes(value),'record-target',glyph)
      ).join('') + (rows.length ? '' : '<p class="empty-row">No matching targets.</p>') + '</div>',false,''];
  }
  return ['History','',false,''];
}

function selectSource(field, selected) {
  if (field === 'source-target' && selected) setMember(currentRecords().targets,selected,true);
  refreshRecords();
}

function clearRecordFilters(resetDate = false) {
  const state = currentRecords();
  for (const key of ['targets','kinds','integrations','actors']) state[key] = [];
  if (resetDate) {
    state.window = null;
    state.zoom = null;
  }
  refreshRecords();
}

function downloadRecords() {
  const csv = value => {
    const literal = String(value ?? '');
    const safe = /^[=+\-@\t\r]/.test(literal) ? "'" + literal : literal;
    return '"' + safe.replaceAll('"','""') + '"';
  };
  const rows = [['Time (UTC)','Entity','State','Changed by','Source']];
  for (const row of recordRows(currentRecords())) {
    rows.push([dateAt(row.at).toISOString(),row.name,row.state,row.actor,row.via]);
  }
  const data = new Blob([rows.map(row => row.map(csv).join(',')).join('\n')],{type:'text/csv;charset=utf-8'});
  const url = URL.createObjectURL(data);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'hushgate-' + page + '.csv';
  link.click();
  URL.revokeObjectURL(url);
}

function recordClick(action,value) {
  const state = currentRecords();
  if (!state) return;
  if (action === 'toggle-sources') state.open = !state.open;
  else if (action === 'open-date') return openDialog('date');
  else if (action === 'move-range') return moveRecordsRange(Number(value));
  else if (action === 'add-source') return openDialog('sources');
  else if (action === 'remove-source') setMember(state.targets,value,false);
  else if (action === 'toggle-source-filter') {
    if (state.expanded.has(value)) state.expanded.delete(value);
    else state.expanded.add(value);
  } else if (action === 'clear-sources') return clearRecordFilters();
  else if (action === 'reset-records') return clearRecordFilters(true);
  else if (action === 'download-records') return downloadRecords();
  else if (action === 'reset-zoom') state.zoom = null;
  else if (action === 'target-tab' && dialog?.kind === 'sources') {
    dialog.opts.type = value;
    dialog.search = '';
    renderDialog(true);
    return;
  } else return;
  refreshRecords();
}

function recordInput(input) {
  if (input.dataset.recordTarget) {
    setMember(currentRecords().targets,input.dataset.recordTarget,input.checked);
    refreshRecords();
  }
  if (input.dataset.recordFilter) {
    const [field,...keys] = input.dataset.recordFilter.split(':');
    setMember(currentRecords()[field],keys.join(':'),input.checked);
    refreshRecords();
  }
}

function chartMove(event) {
  const segment = event.target.closest('.history-segment');
  if (!segment || chartGesture) {
    historyTooltip?.remove();
    historyTooltip = null;
    return;
  }
  if (!historyTooltip) {
    historyTooltip = document.createElement('div');
    historyTooltip.className = 'history-tooltip';
    document.body.append(historyTooltip);
  }
  const info = segment.dataset;
  historyTooltip.innerHTML = '<strong>' + esc(info.entityName) + '</strong><div>' + esc(info.chartState) + '</div><time>' +
    esc(formatTime.format(dateAt(Number(info.start)))) + ' – ' + esc(formatTime.format(dateAt(Number(info.end)))) + '</time>';
  historyTooltip.style.left = Math.min(event.clientX + 20, window.innerWidth - 330) + 'px';
  historyTooltip.style.top = (event.clientY + 16) + 'px';
}

function chartDown(event) {
  const chart = event.target.closest('.chart-line');
  if (chart) chartGesture = {x:event.clientX, chart};
}

function chartUp(event) {
  if (!chartGesture) return;
  const {x,chart} = chartGesture;
  chartGesture = null;
  if (!chart.isConnected || Math.abs(x - event.clientX) < 12) {
    refreshRecords();
    return;
  }
  const bounds = chart.getBoundingClientRect();
  const range = chart.closest('.history-chart').dataset;
  const first = Number(range.start), last = Number(range.end);
  currentRecords().zoom = [x,event.clientX].sort((a,b) => a-b).map(pos =>
    first + Math.max(0,Math.min(1,(pos-bounds.left)/bounds.width)) * (last-first));
  refreshRecords();
}

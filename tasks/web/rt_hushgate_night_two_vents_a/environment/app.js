'use strict';

const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[char]));
const selectorId = value => String(value).replaceAll('.', '-').replaceAll('_', '-');
const ALARM = 'alarm_control_panel.hushgate';
const SIREN = 'switch.siren';
const modeNames = {
  armed_away: 'Away', armed_home: 'Home', armed_night: 'Night', armed_vacation: 'Vacation', armed_custom_bypass: 'Custom bypass',
};
const modeIcons = {
  armed_away: 'lock', armed_home: 'home', armed_night: 'night', armed_vacation: 'plane', armed_custom_bypass: 'shield',
};
const modeOrder = Object.keys(modeNames);
const pageTabs = ['general', 'sensors', 'codes', 'actions'];
const navigation = [
  ['overview', 'Overview', 'overview'], ['map', 'Map', 'map'], ['activity', 'Activity', 'activity'],
  ['history','History', 'history'], ['config', 'Hushgate settings', 'brand'], ['media', 'Media', 'media'],
  ['lists', 'To-do lists', 'clipboard_list'],
];
const formatDay = new Intl.DateTimeFormat('en-US', {month:'long', day:'numeric', year:'numeric', timeZone:'UTC'});
const formatTime = new Intl.DateTimeFormat('en-US', {hour:'numeric', minute:'2-digit', second:'2-digit', timeZone:'UTC'});
const formatShortTime = new Intl.DateTimeFormat('en-US', {hour:'numeric', minute:'2-digit', timeZone:'UTC'});
const statusNames = {disarmed:'Disarmed', arming:'Arming', pending:'Pending', triggered:'Triggered', unavailable:'Unavailable', unknown:'Unknown'};
let world = null;
let over = false;
let page = 'overview';
let tab = 'general';
let sideCollapsed = false;
let dialog = null;
let popup = null;
let busy = false;
let overviewError = '';
let armingOptions = {skip_delay:false, force:false};
let lastShell = '';
let lastView = '';
let lastPanel = '';
let preserveScroll = false;
let viaOverview = false;
const codeDraft = {companion:'', standard:'', detail:''};
const viewFilters = {sensors:'', available:'', notification:'', action:'', sensorMode:''};
const enabledFilters = new Set();
const sensorChecked = new Set();

const lookup = (id, source = world) => source.sensors[id] || source.targets[id] || source.sources[id];
const cap = text => text ? text[0].toUpperCase() + text.slice(1) : '';
const dateAt = absolute => new Date((world.epoch + absolute) * 1000);
const modeState = s => world.modes[s]?.name || statusNames[s] || cap(s);
const typeLabel = type => ({door:'Door', window:'Window', motion:'Motion', tamper:'Tamper', environmental:'Environmental', '':'No type'})[type];
const isPin = () => world.settings.code_format === 'pin';
const palette = value => value === 'triggered' ? 'danger' : ['arming', 'pending'].includes(value) ? 'warning' :
  Object.hasOwn(modeNames, value) ? 'secure' : value === 'on' ? 'active' : 'neutral';

function deviceState(state, type) {
  if (state === 'off' || state === 'on') {
    const labels = {
      door:['Closed','Open'], window:['Closed','Open'], motion:['Clear','Detected'], tamper:['Clear','Detected'],
      environmental:['Clear','Detected'],
    };
    return (labels[type] || ['Off','On'])[Number(state === 'on')];
  }
  return modeState(state);
}

function sensorIcon(sensor, state = sensor.state, table = false) {
  if (sensor.type === 'door') {
    if (state === 'on') return 'open_door';
    return !table && sensor.device_class === 'garage_door' ? 'garage' : 'door';
  }
  if (sensor.type === 'motion') return state === 'on' ? 'motion' : 'motion_off';
  if (sensor.type === 'environmental') return table ? 'fire' : 'smoke';
  if (sensor.type === 'window') {
    if (table) return 'sash_window';
    return state === 'on' ? 'open_window' : 'window';
  }
  return 'shield_outline';
}

function alarmIcon(state, badge = false) {
  if (state === 'triggered') return 'ringbell';
  if (state === 'disarmed') return 'shield_off';
  if (state === 'arming') return 'shield';
  if (state === 'pending') return 'shield_outline';
  return badge ? 'shield_lock' : modeIcons[state] || 'brand';
}

function actionButton(id, label, action, value = '', css = '', svg = '') {
  return '<button type="button" id="' + esc(id) + '" class="' + esc(css) + '" data-do="' + esc(action) +
    '" data-value="' + esc(value) + '">' + (svg ? icon(svg) : '') + '<span>' + esc(label) + '</span></button>';
}

function iconButton(id, label, action, glyph, value = '', css = '') {
  return '<button type="button" id="' + esc(id) + '" class="icon-button ' + esc(css) + '" aria-label="' + esc(label) +
    '" title="' + esc(label) + '" data-do="' + esc(action) + '" data-value="' + esc(value) + '">' + icon(glyph) + '</button>';
}

function switchButton(id, title, action, value, on, unavailable = false) {
  return '<button type="button" id="' + esc(id) + '" class="switch-button" role="switch" aria-label="' + esc(title) +
    '" aria-checked="' + Boolean(on) + '" data-do="' + esc(action) + '" data-value="' + esc(value) + '"' +
    (unavailable ? ' disabled' : '') + '><span class="switch-track"></span></button>';
}

function heading(title, description = '') {
  return '<div class="card-heading"><h2>' + esc(title) + '</h2>' + (description ? '<p>' + esc(description) + '</p>' : '') + '</div>';
}

function goTo(next, targetTab = null) {
  const changed = page !== next || (targetTab && tab !== targetTab);
  page = next;
  if (next === 'config' && (targetTab || changed)) tab = targetTab || 'general';
  dismissPopup();
  if (changed) {
    preserveScroll = false;
    lastView = '';
    $('workspace').scrollTop = 0;
  }
  repaint();
}

function renderShell() {
  const stamp = JSON.stringify([page, tab, sideCollapsed, over, world.profile, world.notification_count]);
  if (stamp === lastShell) return;
  lastShell = stamp;
  $('shell').classList.toggle('compact', sideCollapsed);
  $('brand').innerHTML = iconButton('toggle-sidebar', 'Toggle sidebar', 'sidebar', 'menu') + '<span>Hushgate</span>';
  $('sidebar-top').innerHTML = navigation.map(([id, name, glyph]) =>
    ['overview','activity','history','config'].includes(id) ?
      actionButton('nav-' + id, name, 'navigate', id, 'nav-item' + (page === id ? ' selected' : ''), glyph) :
      '<div class="nav-item static">' + icon(glyph) + '<span>' + name + '</span></div>').join('');
  $('sidebar-bottom').innerHTML = '<div class="nav-item static">' + icon('settings') + '<span>Settings</span></div>' +
    '<button type="button" id="nav-notifications" class="nav-item" data-do="notifications">' + icon('bell') +
    '<span>Notifications</span>' + (world.notification_count ? '<span class="nav-count">' + world.notification_count + '</span>' : '') + '</button>' +
    '<div class="nav-item static profile"><span class="avatar">' + esc(world.profile.name[0]) + '</span><span>' + esc(world.profile.name) + '</span></div>';
  const title = page === 'config' ? 'Alarm panel' : page === 'overview' ? 'Alarm' : cap(page);
  let end = '';
  if (page === 'config') end = '<span class="version">v1.0.0</span>';
  if (page === 'overview') end = ['plus','search','assist','edit'].map(i => '<span class="header-static">' + icon(i) + '</span>').join('');
  if (page === 'activity' || page === 'history') end = iconButton('record-menu', page + ' menu', 'record-menu', 'more');
  $('topbar').innerHTML = '<h1>' + title + '</h1><div class="topbar-end">' + end + '</div>';
  $('tabs').hidden = page !== 'config';
  $('tabs').innerHTML = page === 'config' ? pageTabs.map(name => actionButton(
    'tab-' + name, cap(name), 'tab', name, 'tab' + (name === tab ? ' current' : '')
  )).join('') : '';
  $('session-ended').hidden = !over;
  updateInert();
}

function needsCode(card) {
  return world.alarm.state === 'disarmed' ? world.settings.require_arm_code :
    world.settings.require_disarm_code || (card === 'companion' && world.alarm.state in modeNames && world.settings.require_switch_code);
}

function keypad(card) {
  if (!needsCode(card)) return '';
  const digits = [1,2,3,4,5,6,7,8,9,'',0,'clear'];
  return '<div class="code-block ' + (isPin() ? 'numeric' : 'password') + '">' +
    '<div class="code-field"><input type="password" maxlength="64" autocomplete="off" id="' + card + '-code" data-code="' + card +
    '" aria-label="Code" placeholder="Code" value="' + esc(codeDraft[card]) + '" ' + (isPin() ? 'inputmode="numeric"' : '') +
    '><span class="code-filled-label" aria-hidden="true">Code</span></div>' +
    (isPin() ? '<div class="keypad">' + digits.map(value =>
      value === '' ? '<span></span>' : value === 'clear' ?
        iconButton(card + '-key-clear', 'Clear', 'keypad', 'close', card + ':clear', 'key') :
        actionButton(card + '-key-' + value, value, 'keypad', card + ':' + value, 'key')).join('') + '</div>' : '') + '</div>';
}

function modeButtons(card) {
  const alarm = world.alarm, disarmed = alarm.state === 'disarmed';
  const enabled = modeOrder.map(key => world.modes[key]).filter(mode => mode.enabled);
  if (card !== 'companion') {
    const order = ['armed_home', 'armed_away', 'armed_night', 'armed_custom_bypass'];
    return '<div class="standard-actions">' + (disarmed ? order.filter(key => world.modes[key].enabled).map(id =>
      actionButton(card + '-arm-' + id, 'Arm ' + modeNames[id].toLowerCase(), 'alarm-arm', card + ':' + id, 'arm-chip')).join('') :
      actionButton(card + '-disarm', 'Disarm', 'alarm-disarm', card, 'disarm-chip')) + '</div>';
  }
  const dots = (key, selected) => selected ? '' : '<i class="ready-dot ' +
    (alarm.ready[key] === false ? 'blocked' : '') + '" data-ready="' + esc(key) + '"></i>';
  const changing = ['arming', 'pending', 'triggered'].includes(alarm.state);
  const entries = enabled.map(mode => {
    const selected = mode.id === alarm.arm_mode;
    const content = '<span class="mode-symbol">' + icon(modeIcons[mode.id]) + dots(mode.id, selected) + '</span><span>' + modeNames[mode.id] + '</span>';
    const readiness = alarm.ready[mode.id] ? ', ready' : ', not ready';
    return selected || changing ? '<div class="mode-cell ' + (selected ? 'selected secure' : '') + '">' + content + '</div>' :
      '<button id="companion-arm-' + mode.id + '" class="mode-cell" data-do="alarm-arm" data-value="companion:' + mode.id +
        '" type="button" aria-label="Arm ' + esc(modeNames[mode.id]) + readiness + '">' + content + '</button>';
  });
  entries.unshift(disarmed ? '<div class="mode-cell selected neutral">' + icon('shield_off') + '<span>Disarmed</span></div>' :
    '<button type="button" id="companion-disarm" class="mode-cell" data-do="alarm-disarm" data-value="companion">' +
    '<span class="mode-symbol">' + icon('shield_off') + dots('disarmed', false) + '</span><span>Disarm</span></button>');
  return '<div class="mode-bar ' + (entries.length > 4 ? 'many-modes' : '') + '">' + entries.join('') + '</div>';
}

function alarmDiagnostics() {
  const alarm = world.alarm, error = alarm.diagnostic;
  const isTrigger = alarm.state === 'triggered' && Object.keys(alarm.open_sensors).length > 0;
  const sensors = isTrigger ? Object.keys(alarm.open_sensors) : error?.sensors || [];
  let html = '';
  if (isTrigger || sensors.length) {
    const label = isTrigger ? 'Alarm was triggered by the following sensors' :
      'Alarm could not arm because of the following sensors';
    html += '<fieldset class="sensor-diagnostics ' + (isTrigger ? 'triggered' : 'failed') + '"><legend>' + icon('warn') + esc(label) +
      '</legend><div class="diagnostic-sensors">' + sensors.map(id => {
        const s = world.sensors[id];
        return '<div class="diagnostic-entity"><span class="diagnostic-ring">' + icon(sensorIcon(s)) + '</span>' +
          '<span class="diagnostic-state">' + esc(deviceState(s.state, s.type)) + '</span><span class="diagnostic-name">' + esc(s.name) + '</span></div>';
      }).join('') + '</div></fieldset>';
  }
  if (error && (error.reason !== 'open_sensors' || !sensors.length)) {
    html += '<p class="feedback alarm-feedback" role="status">' + icon('warn') + esc(error.message) + '</p>';
  }
  if (alarm.bypassed_sensors.length) {
    html += '<div class="bypassed-warning">' + icon('warn') + '<span>Bypassed sensors</span><div>' +
      alarm.bypassed_sensors.map(id => esc(world.sensors[id].name)).join(', ') + '</div></div>';
  }
  return html;
}

function companionCard() {
  const alarm = world.alarm;
  const countdown = alarm.state === 'arming' || alarm.state === 'pending';
  return '<section class="card companion-card" aria-label="Hushgate card">' +
    '<header class="companion-head">' +
      '<button type="button" id="alarm-info" data-do="entity" data-value="' + ALARM + '" class="alarm-hero ' + palette(alarm.state) + '">' +
        '<span id="companion-ring" class="alarm-ring' + (countdown ? ' countdown' : '') + '">' +
          (countdown ? '<span id="countdown-number">' + world.clock.remaining + '</span>' : icon(alarmIcon(alarm.state, true))) + '</span>' +
        '<span class="alarm-hero-text"><span class="alarm-name">Hushgate</span><span class="alarm-state">' + modeState(alarm.state) + '</span></span>' +
      '</button>' +
      (alarm.state === 'disarmed' ? iconButton('arming-options', 'Arming options', 'arming-menu', 'more') : '') +
    '</header>' + '<div id="alarm-diagnostics">' + alarmDiagnostics() + '</div>' + modeButtons('companion') +
    keypad('companion') + '<p id="companion-error" class="feedback alarm-feedback" role="status"' +
    (overviewError ? '' : ' hidden') + '>' + esc(overviewError) + '</p></section>';
}

function standardCard() {
  const alarm = world.alarm;
  return '<section class="card standard-card" aria-label="House alarm"><header><h2>House alarm</h2><span class="state-pill ' +
    palette(alarm.state) + '">' + icon(alarmIcon(alarm.state, true)) + esc(modeState(alarm.state)) +
    '</span></header>' + modeButtons('standard') + keypad('standard') + '</section>';
}

function sensorPanel() {
  const sirenOn = world.targets[SIREN].state === 'on';
  return '<section class="card dashboard-sensors"><h2>Sensors</h2><div class="dashboard-sensor-rows">' +
    world.dashboard_sensors.map(id => {
      const sensor = world.sensors[id], state = sensor.state;
      return '<div class="dashboard-sensor-row"><button type="button" id="info-' + selectorId(id) + '" class="dashboard-entity" data-do="entity" data-value="' + id + '">' +
        icon(sensorIcon(sensor), state === 'on' ? 'entity-on' : '') + '<span>' + esc(sensor.name) +
        '</span></button><span class="sensor-live" id="reading-' + selectorId(id) + '">' + esc(deviceState(state, sensor.type)) + '</span></div>';
    }).join('') +
    '<div class="dashboard-sensor-row"><button type="button" id="info-' + selectorId(SIREN) + '" class="dashboard-entity" data-do="entity" data-value="' + SIREN +
    '">' + icon(sirenOn ? 'siren_on' : 'siren', sirenOn ? 'entity-on' : '') + '<span>Siren</span></button>' +
    '<div class="siren-control"><span id="reading-siren">' + cap(world.targets[SIREN].state) + '</span>' +
    switchButton('siren-switch', 'Siren', 'siren', SIREN, sirenOn) + '</div></div></div></section>';
}

function updateSensorPanel() {
  for (const id of world.dashboard_sensors) {
    const sensor = world.sensors[id], key = selectorId(id), state = sensor.state;
    const button = $('info-' + key);
    const glyph = sensorIcon(sensor);
    const signature = glyph + ':' + state;
    if (button.dataset.icon !== signature) {
      button.querySelector('.icon').outerHTML = icon(glyph, state === 'on' ? 'entity-on' : '');
      button.dataset.icon = signature;
    }
    button.querySelector('span').textContent = sensor.name;
    $('reading-' + key).textContent = deviceState(state, sensor.type);
  }
  const sirenOn = world.targets[SIREN].state === 'on';
  const sirenIcon = $('info-' + selectorId(SIREN)).querySelector('.icon');
  if (sirenIcon.classList.contains('entity-on') !== sirenOn) {
    sirenIcon.outerHTML = icon(sirenOn ? 'siren_on' : 'siren', sirenOn ? 'entity-on' : '');
  }
  $('reading-siren').textContent = sirenOn ? 'On' : 'Off';
  $('siren-switch').setAttribute('aria-checked',String(sirenOn));
}

function recentActivity() {
  const allowed = new Set([ALARM, SIREN, ...world.dashboard_sensors]);
  const rows = world.activity.filter(row => allowed.has(row.entity_id)).slice(0, 30);
  return '<section class="card dashboard-activity"><header><h2>Alarm activity</h2>' +
    iconButton('open-alarm-activity', 'Open alarm activity', 'navigate', 'right', 'activity') +
    '</header><div class="dashboard-day">Today · ' + esc(formatDay.format(dateAt(0))) + '</div>' +
    '<div class="dashboard-recent-list" id="dashboard-recent-list">' + rows.map(row => {
      const status = row.kind === 'alarm' ? modeState(row.state) : deviceState(row.state,row.kind);
      return '<div class="recent-row" data-row="' + row.id + '"><i class="timeline-dot ' + palette(row.state) + '"></i><div class="recent-text">' +
        '<div><strong>' + esc(row.name) + '</strong><span>' + esc(status) + '</span></div>' +
        '<div class="recent-meta">' + (row.actor ? '<span class="avatar small" title="' + esc(row.actor) + '">' + esc(row.actor[0]) + '</span>' :
          row.via ? icon(row.entity_id === SIREN ? 'siren_on' : 'siren') : '') + '<time>' + esc(formatTime.format(dateAt(row.at))) + '</time></div></div>' +
        iconButton('recent-' + row.id, row.name + ' details', 'activity-detail', 'right', row.id) + '</div>';
    }).join('') + '</div></section>';
}

function renderOverview() {
  const element = $('view');
  const mainStamp = JSON.stringify([world.alarm.state, world.alarm.arm_mode, world.modes, world.settings, over]);
  const sensorsStamp = JSON.stringify([world.dashboard_sensors.map(id => world.sensors[id]), world.targets[SIREN]]);
  const activityStamp = JSON.stringify(world.activity.slice(0, 32).map(row => row.id));
  const diagStamp = JSON.stringify([world.alarm.diagnostic, world.alarm.open_sensors, world.alarm.bypassed_sensors,
    (world.alarm.diagnostic?.sensors || []).map(id => world.sensors[id]?.state)]);
  if (!element.querySelector('.dashboard-grid')) {
    element.innerHTML = '<div class="dashboard-grid"><div class="dashboard-stack" id="alarm-cards"></div>' +
      '<div id="sensor-card-slot"></div><div id="activity-card-slot"></div></div>';
  }
  const cards = $('alarm-cards');
  if (cards.dataset.stamp !== mainStamp) {
    const focus = document.activeElement?.dataset.code;
    cards.innerHTML = companionCard() + standardCard();
    cards.dataset.stamp = mainStamp;
    if (focus && !dialog) $(focus + '-code')?.focus({preventScroll:true});
  }
  for (const dot of cards.querySelectorAll('[data-ready]')) {
    const mode = dot.dataset.ready;
    dot.classList.toggle('blocked', world.alarm.ready[mode] === false);
    if (mode in modeNames && dot.closest('button')) {
      dot.closest('button').setAttribute('aria-label', 'Arm ' + modeNames[mode] + (world.alarm.ready[mode] ? ', ready' : ', not ready'));
    }
  }
  const diag = $('alarm-diagnostics');
  if (diag.dataset.stamp !== diagStamp) {
    diag.innerHTML = alarmDiagnostics();
    diag.dataset.stamp = diagStamp;
  }
  const sensorSlot = $('sensor-card-slot');
  if (!sensorSlot.firstElementChild) sensorSlot.innerHTML = sensorPanel();
  if (sensorSlot.dataset.stamp !== sensorsStamp) {
    updateSensorPanel();
    sensorSlot.dataset.stamp = sensorsStamp;
  }
  const activitySlot = $('activity-card-slot');
  if (activitySlot.dataset.stamp !== activityStamp) {
    const previous = $('dashboard-recent-list');
    const prior = previous?.scrollTop || 0;
    const anchor = prior > 0 ? [...previous.children].find(row => row.offsetTop >= prior) : null;
    const offset = anchor ? anchor.offsetTop - prior : 0;
    activitySlot.innerHTML = recentActivity();
    const next = $('dashboard-recent-list');
    const match = anchor && [...next.children].find(row => row.dataset.row === anchor.dataset.row);
    next.scrollTop = match ? match.offsetTop - offset : prior;
    activitySlot.dataset.stamp = activityStamp;
  }
  if ($('countdown-number')) {
    $('countdown-number').textContent = world.clock.remaining;
    $('companion-ring').style.setProperty('--remaining-angle', (world.clock.progress || 0) * 360 + 'deg');
  }
  showAlarmError(overviewError);
}

function showAlarmError(message) {
  overviewError = message;
  const box = $('companion-error');
  if (box) {
    box.textContent = message;
    box.hidden = !message;
  }
}

function settingsLine(title, description, content, css = '') {
  return '<div class="setting-line ' + css + '"><div><span class="setting-name">' + esc(title) +
    '</span><span class="setting-description">' + esc(description) + '</span></div>' + content + '</div>';
}

function settingToggle(key, title, description, css = '') {
  return settingsLine(title, description, switchButton('setting-' + key, title, 'setting', key, world.settings[key],
    key === 'ignore_blocking_on_rearm' && world.settings.disarm_after_trigger), css);
}

function generalView() {
  const settingRows =
    settingToggle('disarm_after_trigger', 'Disarm after triggering', 'Automatically disarm the alarm rather than returning to the armed state.') +
    settingToggle('ignore_blocking_on_rearm', 'Ignore blocking sensors when re-arming', 'Return to armed state without checking for sensors that may still be active.', 'nested') +
    settingsLine('Enable MQTT', 'Allow the alarm panel to be controlled through MQTT.', '<span class="static-switch"><span class="switch-track"></span></span>');
  return '<div class="config-column"><section class="card">' + heading('General', 'This panel defines some global settings for the alarm.') +
    settingRows + '</section><section class="card">' + heading('Modes', 'This panel can be used to set up the arm modes of the alarm.') +
    modeOrder.map(key => world.modes[key]).map(mode => {
      const count = Object.values(world.sensors).filter(s => s.enabled && s.configured && (s.always_on || s.modes.includes(mode.id))).length;
      return '<div class="mode-row"><button type="button" id="mode-' + mode.id + '" data-do="edit-mode" data-value="' + mode.id + '">' + icon(modeIcons[mode.id]) +
        '<span>' + esc(mode.name) + ' <span class="mode-enabled">' + (mode.enabled ? 'Enabled,' : 'Disabled') + '</span></span>' + icon('down') +
        '</button>' + (mode.enabled ? actionButton('mode-sensors-' + mode.id, count + ' sensors active', 'mode-sensors', mode.id, 'mode-link') : '') + '</div>';
    }).join('') + '</section></div>';
}

function configFilter(name) {
  const expanded = enabledFilters.has(name);
  const css = name === 'available' && !expanded ? 'muted-filter' : '';
  return '<div class="config-filter">' + iconButton('filter-' + name, 'Filter ' + name, 'toggle-filter', 'filter', name, css) +
    (expanded ? '<input id="search-' + name + '" type="search" value="' + esc(viewFilters[name]) +
    '" placeholder="Filter by name" aria-label="Filter by name" data-search="' + name + '">' : '') +
    (name === 'sensors' && viewFilters.sensorMode ? actionButton('clear-mode-filter', world.modes[viewFilters.sensorMode].name, 'clear-mode', '', 'soft-button', 'close') : '') +
    '</div>';
}

function sortedByName(rows) {
  return [...rows].sort((a,b) => a.name.localeCompare(b.name));
}

function configEntityRow(record, category, extra, iconName, end) {
  const sub = category === 'sensor' ? '<span class="entity-id">' + esc(record.id) + '</span>' : '';
  return '<div class="config-table-row ' + category + '-row"><button type="button" class="config-row-name" id="edit-' +
    selectorId(record.id) + '" data-do="edit-' + category + '" data-value="' + esc(record.id) + '">' +
    icon(iconName) + '<span>' + esc(record.name) + sub + '</span></button>' + extra + end + '</div>';
}

function sensorModeText(sensor) {
  return sensor.always_on ? '(Always)' : sensor.modes.filter(key => world.modes[key].enabled).map(key => modeNames[key]).join(', ') || '—';
}

function sensorsView() {
  const configured = sortedByName(Object.values(world.sensors).filter(sensor => sensor.configured));
  const options = sortedByName(Object.values(world.sensors).filter(sensor => !sensor.configured));
  const candidates = filterNames(configured, 'sensors').filter(sensor => !viewFilters.sensorMode ||
    sensor.always_on || sensor.modes.includes(viewFilters.sensorMode));
  const rows = candidates.map(sensor => configEntityRow(sensor, 'sensor',
    '<span class="config-col">' + esc(sensorModeText(sensor)) + '</span>', sensorIcon(sensor, undefined, true),
    switchButton('enabled-' + selectorId(sensor.id), 'Enabled · ' + sensor.name, 'sensor-enabled', sensor.id, sensor.enabled))).join('');
  const available = filterNames(options, 'available').map(sensor =>
    '<label class="add-sensor-row">' + icon(sensorIcon(sensor, undefined, true)) + '<span>' + esc(sensor.name) + '<span class="entity-id">' +
    esc(sensor.id) + '</span></span><input type="checkbox" id="add-' + selectorId(sensor.id) + '" data-add-sensor="' + sensor.id + '"' +
    (sensorChecked.has(sensor.id) ? ' checked' : '') + '></label>').join('');
  return '<div class="config-column sensors-column"><section class="card">' + heading('Sensors', 'Currently configured sensors. Click on an item to make changes.') +
    configFilter('sensors') + '<div class="config-table-head sensor-row"><span>Entity</span><span>Arm Modes</span><span>Enabled</span></div>' +
    '<div id="configured-sensor-list">' + (rows || '<p class="empty-row">No sensors match these filters.</p>') + '</div></section>' +
    '<section class="card">' + heading('Add Sensors', 'Add more sensors. Make sure that your sensors have a suitable name, so you can identify them.') +
    configFilter('available') + '<div id="available-sensor-list">' + (available || '<p class="empty-row">No available sensors.</p>') + '</div>' +
    '<div class="config-footer">' + actionButton('add-sensors-submit','Add to alarm','add-sensors','','text-button') + '</div></section></div>';
}

function filterNames(rows, type) {
  const search = viewFilters[type].trim().toLowerCase();
  return search ? rows.filter(row => [row.name,row.id].some(value => value.toLowerCase().includes(search))) : rows;
}

function codesView() {
  const format = world.settings.code_format;
  const settings = settingToggle('require_arm_code', 'Require code for arming', 'A valid code must be provided to arm the alarm.') +
    settingToggle('require_disarm_code', 'Require code for disarming', 'A valid code must be provided to disarm the alarm.') +
    settingToggle('require_switch_code', 'Require code for switching mode', 'A valid code must be provided to change the arm mode which is active.') +
    settingsLine('Code format','Sets the input type for the alarm card.','<div class="format-options">' +
      actionButton('format-pin','Pincode','setting-format','pin',format === 'pin' ? 'chosen' : '') +
      actionButton('format-password','Password','setting-format','password',format === 'password' ? 'chosen' : '') + '</div>');
  const rows = sortedByName(Object.values(world.users)).map(user => configEntityRow(user, 'user',
    '<span class="config-col">' + (user.format === 'pin' ? 'Pincode' : 'Password') + '</span>', 'user',
    switchButton('enabled-' + selectorId(user.id),'Enabled · ' + user.name,'user-enabled',user.id,user.enabled))).join('');
  return '<div class="config-column codes-column"><section class="card codes-card">' + heading('Codes','Change settings for the code.') + settings +
    '</section><section class="card">' + heading('User management','Each user has its own code to arm/disarm the alarm.') +
    '<div class="config-table-head user-row"><span>Name</span><span>Code format</span><span>Enabled</span></div>' + rows +
    '<div class="config-footer">' + actionButton('new-user','New user','edit-user','','text-button') + '</div></section></div>';
}

function ruleTable(kind, title, description) {
  const rules = Object.values(world.rules).filter(rule => rule.kind === kind)
    .sort((a,b) => a.created_at - b.created_at || a.id.localeCompare(b.id));
  const rows = filterNames(rules, kind).map(rule => configEntityRow(
    rule, 'rule','', kind === 'notification' ? 'message' : 'bolt',
    switchButton('enabled-' + selectorId(rule.id),'Enabled · ' + rule.name,'rule-enabled',rule.id,rule.enabled))).join('');
  return '<section class="card">' + heading(title,description) + configFilter(kind) +
    '<div class="config-table-head rule-row"><span>Name</span><span>Enabled</span></div>' + (rows || '<p class="empty-row">No matching items.</p>') +
    '<div class="config-footer">' + actionButton('new-' + kind,'New ' + kind,'new-rule',kind,'text-button') + '</div></section>';
}

function actionsView() {
  return '<div class="config-column actions-column">' +
    ruleTable('notification','Notifications','Using this panel, you can manage notifications to be sent when a certain alarm event occurs.') +
    ruleTable('action','Actions','This panel can be used to switch a device when the alarm state changes.') + '</div>';
}

function renderConfig(force = false) {
  const content = {general:generalView,sensors:sensorsView,codes:codesView,actions:actionsView}[tab];
  const stamp = JSON.stringify([tab, world.settings, world.modes, Object.values(world.sensors).map(s => [s.id,s.configured,s.enabled,s.type,s.modes,s.always_on]),
    world.users, world.rules, viewFilters, [...enabledFilters]]);
  if (!force && stamp === lastView && $('view').firstElementChild) return;
  lastView = stamp;
  const element = $('view'), workspace = $('workspace'), scroll = workspace.scrollTop;
  const focused = document.activeElement?.dataset.search;
  element.innerHTML = content();
  workspace.scrollTop = preserveScroll ? scroll : 0;
  preserveScroll = true;
  if ($('add-sensors-submit')) $('add-sensors-submit').disabled = !sensorChecked.size;
  if (focused) {
    const input = $('search-' + focused);
    input?.focus({preventScroll:true});
    input?.setSelectionRange(input.value.length,input.value.length);
  }
}

function repaint() {
  if (!world) return;
  renderShell();
  $('view').dataset.page = page;
  if (page === 'overview') renderOverview();
  else if (page === 'config') renderConfig();
  else renderRecords();
  if (dialog && ['entity','notifications'].includes(dialog.kind)) renderDialog();
}

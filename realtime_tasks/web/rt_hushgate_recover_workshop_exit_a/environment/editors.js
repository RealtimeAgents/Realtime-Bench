'use strict';

const eventNames = {
  armed:'Alarm is armed', disarmed:'Alarm is disarmed', arming:'Exit delay started', pending:'Entry delay started',
  triggered:'Alarm is triggered', failed:'Failed to arm', trigger_cleared:'Alarm is no longer triggered',
};
const wildcardNames = {bypassed_sensors:'Bypassed Sensors', changed_by:'Changed By', arm_mode:'Arm Mode', open_sensors:'Open Sensors', delay:'Delay'};
const eventWildcards = {
  armed:['bypassed_sensors','changed_by','arm_mode'], disarmed:['changed_by'], arming:['arm_mode','delay'],
  pending:['open_sensors','delay'], triggered:['open_sensors'], failed:['open_sensors'], trigger_cleared:[],
};
const sensorFields = {
  exit_delay:['Use exit delay','Allow the sensor to be active when the exit delay starts.'],
  entry_delay:['Use entry delay','Give the entry delay before triggering the alarm.'],
  always_on:['Always on','Trigger even while the alarm is disarmed.'],
  allow_open:['Allow open after arming','Ignore this activation until the sensor clears.'],
  arm_after_closing:['Arm after closing','Check sensors five seconds after this sensor closes during the exit delay.'],
  trigger_unavailable:['Trigger when unavailable','Count an unavailable reading as an activation.'],
};
const modeTiming = {
  exit_delay:['Exit delay','Time before the alarm will be armed.',300],
  entry_delay:['Entry delay','Time before the alarm will be triggered.',300],
  trigger_time:['Trigger time','Time during which the siren will sound.',3600],
};
const modeDescriptions = {
  armed_away:'Armed away protects the perimeter and selected interior spaces when everyone is out.',
  armed_home:'Armed home protects selected entry points while people are inside.',
  armed_night:'Armed night protects selected entry points while the household is asleep.',
  armed_vacation:'Armed vacation uses the perimeter chosen for extended absences.',
  armed_custom_bypass:'Armed custom bypass uses the sensors chosen for this mode.',
};
const sensorEditKeys = ['type','modes','auto_bypass',...Object.keys(sensorFields)];
const clone = value => structuredClone(value);
const same = (a,b) => JSON.stringify(a) === JSON.stringify(b);
const fields = (object, names) => Object.fromEntries(names.map(name => [name,clone(object[name])]));

function sensorDefaults(type) {
  const modeKeys = Object.keys(modeNames);
  return {
    type, modes: ['door','window','tamper'].includes(type) ? modeKeys.slice(0,4) :
      type === 'motion' ? ['armed_away','armed_vacation'] : [],
    auto_bypass:[], exit_delay:type === 'motion', entry_delay:['door','motion'].includes(type),
    always_on:type === 'environmental', allow_open:false, arm_after_closing:type === 'door', trigger_unavailable:false,
  };
}

function updateInert() {
  $('shell').inert = Boolean(dialog);
  $('workspace').classList.toggle('session-over', over);
  for (const element of [$('view'),$('sidebar-top'),$('sidebar-bottom'),$('tabs')]) element.inert = over;
}

function openDialog(kind, key = '', opts = {}) {
  dismissPopup();
  let initial = {};
  if (kind === 'mode') initial = fields(world.modes[key], ['enabled', ...Object.keys(modeTiming)]);
  if (kind === 'sensor') initial = fields(world.sensors[key], sensorEditKeys);
  if (kind === 'user') initial = key ? fields(world.users[key], ['name','can_arm','can_disarm']) : {name:'',can_arm:true,can_disarm:true};
  if (kind === 'user') initial.code = '';
  if (kind === 'group') initial = key ? fields(world.groups[key], ['name','members','timeout']) : {name:'',members:[],timeout:60};
  if (kind === 'rule') {
    const rule = key ? world.rules[key] : null;
    opts.ruleKind = rule?.kind || opts.ruleKind;
    const common = ['event','modes','target','name'];
    const names = common.concat(opts.ruleKind === 'notification' ? ['title','message'] : ['turn_on']);
    initial = rule ? fields(rule,names) : {event:'',modes:[],target:'',name:'', ...(opts.ruleKind === 'notification' ? {title:'',message:''} : {turn_on:true})};
  }
  if (kind === 'date') initial = recordsDateDraft();
  const returnTo = dialog?.returnTo || document.activeElement?.id;
  dialog = {kind, key, opts, original:clone(initial), draft:initial, error:'', stamp:'', returnTo, search:''};
  if (kind === 'entity') codeDraft.detail = '';
  updateInert();
  renderDialog(true);
  $('dialog-title')?.focus({preventScroll:true});
}

function closeDialog() {
  const button = dialog?.returnTo;
  dialog = null;
  $('overlay').hidden = true;
  $('overlay').innerHTML = '';
  updateInert();
  if (button) $(button)?.focus({preventScroll:true});
}

function backDialog() {
  if (dialog?.kind === 'group') openDialog('groups','',{sensor:dialog.opts.sensor,prior:dialog.opts.prior});
  else if (dialog?.kind === 'groups' && dialog.opts.sensor) {
    const {sensor, prior} = dialog.opts;
    openDialog('sensor',sensor);
    if (prior) {
      dialog.draft = prior;
      renderDialog(true);
    }
  } else closeDialog();
}

function inputField(id, label, value, options = {}) {
  const name = options.field || id;
  const placeholder = options.placeholder || '';
  const attributes = ' id="' + esc(id) + '" data-field="' + esc(name) + '" placeholder="' + esc(placeholder) + '" aria-label="' +
    esc(label) + '"' + (options.max ? ' maxlength="' + options.max + '"' : '') +
    (options.number ? ' inputmode="numeric"' : '') + (options.type === 'password' ? ' autocomplete="new-password"' : '');
  const input = options.multiline ? '<textarea' + attributes + '>' + esc(value) + '</textarea>' :
    '<input type="' + (options.type || 'text') + '"' + attributes + ' value="' + esc(value) + '">';
  return '<label class="field"><span>' + esc(label) + '</span>' + input + '</label>';
}

function checkField(id, label, value, checked, category = 'flag', svg = '') {
  return '<label class="check-line">' + (svg ? icon(svg) : '') + '<span>' + esc(label) + '</span>' +
    '<input type="checkbox" id="' + esc(id) + '" data-' + category + '="' + esc(value) + '"' + (checked ? ' checked' : '') + '></label>';
}

function selectField(id, label, selected, options, aria = label) {
  const active = dialog.select === id;
  const entries = options.map(([key, text, glyph]) => actionButton(id + '-option-' + selectorId(key || 'none'), text, 'select-value',
    id + ':' + key, 'select-option' + (key === selected ? ' selected' : ''), glyph || '')).join('');
  const display = options.find(([key]) => key === selected);
  return '<div class="select-wrap"><button type="button" id="' + id + '" class="select-trigger" data-do="open-select" data-value="' + id +
    '" aria-expanded="' + active + '" aria-label="' + esc(aria) + '">' + (display?.[2] ? icon(display[2]) : '') +
    '<span>' + esc(display?.[1] || label) + '</span>' + icon('down') + '</button>' +
    (active ? '<div class="select-options" role="group" aria-label="' + esc(label) + ' options">' + entries + '</div>' : '') + '</div>';
}

function rangeField(key, label, value, max, min = 0) {
  return '<div class="range-group"><input type="range" id="range-' + key + '" aria-label="' + esc(label) + '" data-field="' + key + '" data-range="1" min="' +
    min + '" max="' + max + '" value="' + esc(value) + '"><label class="range-value">' +
    '<input type="text" id="value-' + key + '" aria-label="' + esc(label) + ' in seconds" data-field="' + key + '" data-range-text="1" inputmode="numeric" maxlength="4" value="' +
    esc(value) + '"><span>seconds</span></label></div>';
}

function modeEditor() {
  const {draft,key} = dialog;
  return '<p class="dialog-description">' + modeDescriptions[key] + '</p>' +
    settingsLine('Status','Controls whether the alarm can be armed in this mode.',
      switchButton('edit-mode-enabled','Mode enabled','draft-toggle','enabled',draft.enabled)) +
    Object.entries(modeTiming).map(([field,[label,desc,max]]) =>
      settingsLine(label,desc,rangeField(field,label,draft[field],max))).join('');
}

function sensorEditor() {
  const draft = dialog.draft;
  const typeOptions = ['door','window','motion','tamper','environmental',''].map(type => [type,typeLabel(type),'']);
  const activeModes = modeOrder.map(key => [key,world.modes[key]]);
  const modes = activeModes.map(([key]) =>
    checkField('sensor-mode-' + key, modeNames[key], key, draft.modes.includes(key), 'member-mode', modeIcons[key])).join('');
  const bypass = activeModes.filter(([key]) => draft.modes.includes(key)).map(([key]) =>
    checkField('sensor-bypass-' + key, modeNames[key], key, draft.auto_bypass.includes(key), 'bypass-mode')).join('');
  const options = Object.entries(sensorFields).filter(([key]) =>
    (!draft.always_on || ['always_on','trigger_unavailable'].includes(key)) &&
    (key !== 'arm_after_closing' || ['', 'door'].includes(draft.type))).map(
    ([key,[label,desc]]) => settingsLine(label,desc,switchButton('sensor-option-' + key,label,'draft-toggle',key,draft[key]))
  ).join('');
  return '<div class="editor-columns"><div>' +
    '<p class="entity-id">' + esc(dialog.key) + '</p><h3>Type</h3>' + selectField('sensor-type','Choose a type',draft.type,typeOptions,'Sensor type') +
    (draft.always_on ? '' : '<h3>Arm Modes</h3><div class="choice-grid">' + modes + '</div>') +
    (bypass && !draft.always_on ? '<h3>Bypass automatically</h3><p class="dialog-description">Temporarily exclude this sensor if active when arming these modes.</p><div class="choice-grid">' +
      bypass + '</div>' : '') + '</div><div>' + options + '</div></div>';
}

function groupList() {
  const groups = sortedByName(Object.values(world.groups));
  return (groups.length ? '<div class="dialog-list">' + groups.map(group =>
    actionButton('edit-' + selectorId(group.id), group.name, 'edit-group', group.id, 'dialog-row','sliders')).join('') + '</div>' :
    '<p class="empty-row">No sensor groups are configured.</p>') +
    '<div class="dialog-actions">' + actionButton('new-group','New group','edit-group','','primary') + '</div>';
}

function groupEditor() {
  const {draft,search} = dialog;
  const term = search.trim().toLowerCase();
  const sensors = sortedByName(Object.values(world.sensors).filter(sensor => sensor.configured))
    .filter(s => !term || s.name.toLowerCase().includes(term) || s.id.includes(term));
  const taken = new Set(Object.values(world.groups).filter(group => group.id !== dialog.key).flatMap(group => group.members));
  return '<div class="editor-columns"><div>' + inputField('group-name','Name',draft.name,{field:'name',max:60}) +
    '<h3>Time-out</h3>' + rangeField('timeout','Time-out',draft.timeout,1800,1) +
    '<p class="dialog-description">Two different sensors must activate within this period.</p></div><div><h3>Sensors</h3>' +
    '<input type="search" id="group-search" data-dialog-search placeholder="Search sensors" aria-label="Search sensors" value="' + esc(search) + '">' +
    '<div id="group-sensor-list" class="choice-list">' + sensors.map(sensor => taken.has(sensor.id) ?
      '<div class="group-taken">' + esc(sensor.name) + '<span>Already in a group</span></div>' :
      checkField('group-member-' + selectorId(sensor.id),sensor.name,sensor.id,draft.members.includes(sensor.id),'group-sensor',sensorIcon(sensor)))
      .join('') + '</div></div></div>';
}

function userEditor() {
  const {draft,key} = dialog;
  const format = world.settings.code_format;
  return inputField('user-name','Name',draft.name,{field:'name',max:60}) +
    inputField('user-code',format === 'pin' ? 'Pincode' : 'Password',draft.code,
      {field:'code',type:'password',number:format === 'pin',max:64,placeholder:key ? 'Leave blank to keep current code' : ''}) +
    '<p id="user-code-error" class="field-error" hidden>' + (format === 'pin' ? 'Enter at least four digits.' : 'Enter a password.') + '</p>' +
    '<h3>Permissions</h3><div class="choice-grid">' +
    checkField('user-can-arm','Allow arming','can_arm',draft.can_arm) +
    checkField('user-can-disarm','Allow disarming','can_disarm',draft.can_disarm) + '</div>';
}

function ruleEditor() {
  const {draft,opts} = dialog;
  const notification = opts.ruleKind === 'notification';
  const eventOptions = Object.entries(eventNames).map(([key,name]) => [key,name,
    ({armed:'shield_lock',disarmed:'shield_off',triggered:'ringbell',failed:'warn',trigger_cleared:'bell'})[key] || 'shield_outline']);
  const modeOptions = Object.entries(modeNames).filter(([key]) => !draft.modes.includes(key))
    .map(([key,label]) => [key,'Armed ' + label,modeIcons[key]]);
  const modeChips = draft.modes.map(key => '<button type="button" id="remove-rule-mode-' + key +
    '" class="choice-chip" data-do="remove-rule-mode" data-value="' + key + '" aria-label="Remove ' + esc(world.modes[key].name) + '">' +
    icon(modeIcons[key]) + '<span>' + esc(world.modes[key].name) + '</span>' + icon('close') + '</button>').join('');
  const targetOptions = sortedByName(Object.values(world.targets).filter(target => (target.kind === 'notify') === notification))
    .map(target => [target.id,target.name,notification ? 'siren' : 'bolt']);
  const condition = '<section class="editor-section"><h3>Condition</h3><div class="editor-card">' +
    '<div class="editor-inline"><div class="editor-field-label">Event<span>' +
    (notification ? 'When should the notification be sent' : 'When should the action run') + '</span></div>' +
    selectField('rule-event','Event',draft.event,eventOptions) + '</div>' +
    '<div class="editor-field-label separated">Mode<span>Limit the action to specific arm modes (optional)</span></div>' +
    (modeChips ? '<div class="selected-chips">' + modeChips + '</div>' : '') +
    (modeOptions.length ? selectField('rule-mode','Mode','',modeOptions) : '<div class="select-placeholder">Mode</div>') + '</div></section>';
  const fieldsTask = notification ?
    '<div class="editor-inline separated"><div class="editor-field-label">Title<span>Title for the notification message</span></div>' +
    inputField('rule-title','Title',draft.title,{field:'title',max:100,placeholder:'Title'}) + '</div>' +
    '<div class="editor-field-label separated">Message<span>Content of the notification message</span></div>' +
    inputField('rule-message','Message',draft.message,{field:'message',max:500,multiline:true}) +
    '<div class="wildcards"><span>Insert wildcard</span>' +
    (eventWildcards[draft.event] || []).map(key => actionButton('wildcard-' + key,wildcardNames[key],'wildcard',key,'choice-chip')).join('') +
    '</div><div class="test-row">' + actionButton('try-notification','Try it','try-rule','','text-button','arrow') + '</div>' :
    '<div class="editor-field-label separated">Action<span>Choose whether the device is switched on or off</span></div>' +
    selectField('rule-turn','Action',String(draft.turn_on),[['true','Turn on',''],['false','Turn off','']]);
  const task = '<section class="editor-section"><h3>Task</h3><div class="editor-card">' +
    '<div class="editor-inline"><div class="editor-field-label">Target<span>' +
    (notification ? 'Device to send the push message to' : 'Device to switch') + '</span></div>' +
    selectField('rule-target','Target',draft.target,targetOptions) + '</div>' + fieldsTask + '</div></section>';
  const options = '<section class="editor-section"><h3>Options</h3><div class="editor-card editor-inline"><div class="editor-field-label">Name<span>Description for this ' +
    (notification ? 'notification' : 'action') + '</span></div>' + inputField('rule-name','Name',draft.name,{field:'name',max:60}) + '</div></section>';
  return '<div class="rule-form-layout">' + condition + task + options + '</div>';
}

function entityDetails() {
  const key = dialog.key;
  const state = world.alarm.state;
  if (key === ALARM) {
    const alarm = world.alarm;
    return '<div class="entity-overview"><span class="state-pill ' + palette(state) + '">' + icon(alarmIcon(state,true)) + esc(modeState(state)) +
      '</span><span>' + esc(alarm.changed_by ? 'Changed by ' + alarm.changed_by : '') + '</span></div>' +
      (alarm.last_triggered !== null ? '<p>Last triggered · ' + esc(formatDay.format(dateAt(alarm.last_triggered))) + ' at ' +
        esc(formatTime.format(dateAt(alarm.last_triggered))) + '</p>' : '') +
      modeButtons('detail') + keypad('detail') +
      actionButton('history-from-detail','History','history-entity',key,'text-button','history');
  }
  const entity = lookup(key);
  const device = entity || world.sources[key];
  if (!device) return '';
  const sensor = world.sensors[key];
  return '<p class="entity-id">' + esc(key) + '</p><div class="entity-overview">' +
    icon(sensor ? sensorIcon(sensor) : 'siren') + '<strong>' + esc(deviceState(device.state,sensor?.type)) + '</strong></div>' +
    '<p>Last changed · ' + esc(formatDay.format(dateAt(device.updated_at))) + ' at ' + esc(formatTime.format(dateAt(device.updated_at))) + '</p>' +
    (key === SIREN ? settingsLine('Siren','Switch the siren device.',switchButton('detail-siren-switch','Siren','siren',SIREN,device.state === 'on')) : '') +
    actionButton('history-from-detail','History','history-entity',key,'text-button','history');
}

function notificationsDrawer() {
  return world.notifications.length ? world.notifications.map(row =>
    '<article class="notice-card"><h3>' + esc(row.title) + '</h3><p>' + esc(row.message) + '</p>' +
      actionButton('dismiss-' + row.id,'Dismiss','dismiss',row.id,'text-button') + '</article>').join('') :
    '<p class="empty-row">No notifications</p>';
}

function activityDetail() {
  const row = world.activity.find(entry => entry.id === dialog.key);
  if (!row) return '<p class="empty-row">No activity in the selected period.</p>';
  const detail = row.detail && lookup(row.detail);
  return '<p class="detail-state">' + esc(row.kind === 'alarm' ? modeState(row.state) : deviceState(row.state,row.kind)) + '</p>' +
    '<p>' + esc(formatDay.format(dateAt(row.at))) + ' at ' + esc(formatTime.format(dateAt(row.at))) + '</p>' +
    (row.actor ? '<p>By ' + esc(row.actor) + '</p>' : row.via ? '<p>Via ' + esc(row.via) + '</p>' : '') +
    (detail ? '<p>' + esc(detail.name) + '</p>' : '') +
    actionButton('history-from-detail','History','history-entity',row.entity_id,'text-button','history');
}

function dialogDefinition() {
  const {kind,key,opts} = dialog;
  if (kind === 'mode') return [world.modes[key].name,modeEditor(),true,'wide'];
  if (kind === 'sensor') return [world.sensors[key].name,sensorEditor(),true,'wide'];
  if (kind === 'groups') return ['Sensor groups',groupList(),false,''];
  if (kind === 'group') return [key ? 'Edit group' : 'New group',groupEditor(),true,'wide'];
  if (kind === 'user') return [key ? 'Edit user' : 'New user',userEditor(),true,''];
  if (kind === 'rule') return [key ? 'Edit ' + opts.ruleKind : 'New ' + opts.ruleKind,ruleEditor(),true,'rule-dialog'];
  if (kind === 'notifications') return ['Notifications',notificationsDrawer(),false,'drawer'];
  if (kind === 'entity') return [lookup(key).name,entityDetails(),false,''];
  if (kind === 'activity') return [world.activity.find(row => row.id === key)?.name || 'Activity',activityDetail(),false,''];
  return recordDialog(kind);
}

function dialogValid(forTest = false) {
  const {kind,draft,opts,original} = dialog;
  const acceptedInteger = (field, min, max) => /^\d+$/.test(String(draft[field])) && +draft[field] >= min && +draft[field] <= max;
  if (kind === 'mode') return Object.entries(modeTiming).every(([field,[,,max]]) => acceptedInteger(field,0,max));
  if (kind === 'sensor') return true;
  if (kind === 'group') return draft.name.trim() && draft.members.length >= 2 && acceptedInteger('timeout',1,1800);
  if (kind === 'user') return draft.name.trim() && (draft.can_arm || draft.can_disarm) &&
    (draft.code || !dialog.key ? (isPin() ? /^\d{4,64}$/.test(draft.code) : Boolean(draft.code.trim())) : true);
  if (kind === 'rule') return (forTest || draft.name.trim()) && draft.event && draft.target &&
    (opts.ruleKind !== 'notification' || draft.message.trim());
  if (kind === 'date') return dateDraftValid(draft);
  return !same(draft,original);
}

function validateDialogDom() {
  const {kind,draft} = dialog;
  const setInvalid = (id,invalid) => $(id)?.setAttribute('aria-invalid',String(invalid));
  if (kind === 'mode') {
    for (const [key,[,,max]] of Object.entries(modeTiming)) {
      setInvalid('value-' + key,!/^\d+$/.test(String(draft[key])) || +draft[key] > max);
    }
  }
  if (kind === 'group') {
    setInvalid('value-timeout',!/^\d+$/.test(String(draft.timeout)) || +draft.timeout < 1 || +draft.timeout > 1800);
  }
  if (kind === 'user') {
    const invalidCode = Boolean(draft.code) && !(isPin() ? /^\d{4,64}$/.test(draft.code) : draft.code.trim());
    setInvalid('user-code',invalidCode);
    const error = $('user-code-error');
    error.hidden = !invalidCode;
  }
  if ($('dialog-save')) {
    const unchanged = !['date'].includes(kind) && !Object.keys(patchFromDraft()).length;
    $('dialog-save').disabled = !dialogValid() || unchanged;
  }
  if ($('try-notification')) $('try-notification').disabled = !dialogValid(true);
}

function renderDialog(force = false) {
  if (!dialog) return;
  const activeCode = document.activeElement?.dataset.code;
  const [title,body,canSave,layout] = dialogDefinition();
  const stamp = JSON.stringify([title,body,dialog.error,busy]);
  if (!force && stamp === dialog.stamp) return;
  dialog.stamp = stamp;
  const overlay = $('overlay');
  const scroll = overlay.querySelector('.dialog-body')?.scrollTop || 0;
  overlay.hidden = false;
  overlay.className = layout === 'drawer' ? 'drawer-layer' : 'modal-layer';
  const alternate = dialog.kind === 'sensor' ?
    actionButton('setup-groups','Setup groups','open-groups',dialog.key,'text-button','sliders') : '';
  const back = ['groups','group'].includes(dialog.kind) && dialog.opts.sensor ?
    iconButton('dialog-back','Back','back-dialog','left') : '';
  overlay.innerHTML = '<section class="dialog ' + layout + '" role="dialog" aria-modal="true" aria-labelledby="dialog-title">' +
    '<header class="dialog-head">' + back + '<h2 id="dialog-title" tabindex="-1">' + esc(title) + '</h2>' +
    iconButton('dialog-close','Close','close-dialog','close') + '</header><div class="dialog-body">' + body + '</div>' +
    '<p class="feedback dialog-feedback" role="status"' + (dialog.error ? '' : ' hidden') + '>' + esc(dialog.error) + '</p>' +
    (canSave ? '<footer class="dialog-actions">' + alternate + '<span class="grow"></span>' +
      actionButton('dialog-cancel','Cancel','close-dialog','','text-button') +
      actionButton('dialog-save',dialog.kind === 'mode' ? 'Save changes' : dialog.kind === 'date' ? 'Apply' : 'Save','save-dialog','','primary','save') +
      '</footer>' : '') + '</section>';
  overlay.querySelector('.dialog-body').scrollTop = scroll;
  if (activeCode) $(activeCode + '-code')?.focus({preventScroll:true});
  validateDialogDom();
}

function patchFromDraft() {
  const {kind,draft,original} = dialog;
  const baseline = kind === 'sensor' && draft.type !== original.type ? {...sensorDefaults(draft.type),type:original.type} : original;
  const changes = {};
  for (const [key,value] of Object.entries(draft)) {
    const numeric = key === 'timeout' || kind === 'mode' && Object.hasOwn(modeTiming,key);
    const converted = numeric ? Number(value) : value;
    if (!same(converted,baseline[key])) changes[key] = converted;
  }
  return changes;
}

async function saveDialog(forTest = false) {
  if (!dialog || !dialogValid(forTest) || busy || over) return;
  if (dialog.kind === 'date') {
    applyRecordsDate(dialog.draft);
    closeDialog();
    return;
  }
  const {kind,key,opts} = dialog;
  const operation = forTest ? 'test_notification' : 'save_' + kind;
  const command = {operation, [kind]:key || null, changes:patchFromDraft()};
  if (kind === 'rule' && !forTest) command.kind = opts.ruleKind;
  const current = dialog;
  const result = await commit(command);
  if (dialog !== current) return;
  if (result?.ok && !forTest) {
    closeDialog();
  } else {
    dialog.error = result?.error || (forTest && result?.ok ? 'Test notification sent.' : '');
    renderDialog(true);
  }
}

function changeChoice(input) {
  const draft = dialog.draft;
  const d = input.dataset;
  if (d.flag) draft[d.flag] = input.checked;
  if (d.memberMode) {
    setMember(draft.modes,d.memberMode,input.checked);
    draft.auto_bypass = draft.auto_bypass.filter(mode => draft.modes.includes(mode));
  }
  if (d.bypassMode) setMember(draft.auto_bypass,d.bypassMode,input.checked);
  if (d.groupSensor) setMember(draft.members,d.groupSensor,input.checked);
  if (d.memberMode) renderDialog(true);
  validateDialogDom();
}

function setMember(items, key, enabled) {
  if (enabled && !items.includes(key)) items.push(key);
  if (!enabled && items.includes(key)) items.splice(items.indexOf(key),1);
}

function chooseSelect(value) {
  const breakAt = value.indexOf(':');
  const field = value.slice(0,breakAt), selected = value.slice(breakAt + 1);
  const draft = dialog.draft;
  if (field === 'sensor-type' && draft.type !== selected) Object.assign(draft,sensorDefaults(selected));
  if (field === 'rule-event') draft.event = selected;
  if (field === 'rule-mode') setMember(draft.modes,selected,true);
  if (field === 'rule-target') draft.target = selected;
  if (field === 'rule-turn') draft.turn_on = selected === 'true';
  if (field.startsWith('source-')) selectSource(field,selected);
  dialog.select = null;
  renderDialog(true);
}

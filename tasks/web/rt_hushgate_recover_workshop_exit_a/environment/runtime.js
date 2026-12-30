'use strict';

const STALE_MESSAGE = 'The alarm view has changed. Try again.';

function paint(state) {
  if (!state?.world?.alarm) return;
  const previous = world?.alarm.state;
  world = state.world;
  over = state.phase !== 'active' || state.can_act === false;
  if (over) {
    closeDialog();
    dismissPopup();
  }
  if (previous && previous !== world.alarm.state) {
    showAlarmError('');
    if (world.alarm.state === 'disarmed') Object.keys(codeDraft).forEach(card => { codeDraft[card] = ''; });
  }
  if (overviewError && world.alarm.diagnostic?.message === overviewError) showAlarmError('');
  repaint();
}

const runtime = new RealtimeRuntime({
  scenario:window.__taskBootstrap.v0,
  episode:window.__taskBootstrap.v1,
  onState:paint,
}).start();

async function send(command) {
  const id = runtime.newCommandId();
  let result = await runtime.command(command,id);
  for (let attempt = 0; attempt < 2 && result?.ok === false && result.error === STALE_MESSAGE; attempt += 1) {
    document.querySelector('#rt-toasts .rt-toast:last-child')?.remove();
    try { await runtime.poll(); } catch { return result; }
    result = await runtime.command(command,id);
  }
  return result;
}

async function commit(command) {
  if (busy || over) return null;
  busy = true;
  try {
    return await send(command);
  } finally {
    busy = false;
  }
}

function dismissPopup() {
  popup = null;
  const menu = $('floating-menu');
  menu.innerHTML = '';
  menu.hidden = true;
  $('arming-options')?.setAttribute('aria-expanded','false');
  $('record-menu')?.setAttribute('aria-expanded','false');
}

function showPopup(which, anchor) {
  if (popup === which) return dismissPopup();
  dismissPopup();
  popup = which;
  const menu = $('floating-menu');
  const bounds = anchor.getBoundingClientRect();
  menu.hidden = false;
  anchor.setAttribute('aria-expanded','true');
  if (which === 'arming') {
    menu.innerHTML = '<div class="popup-menu" aria-label="Arming options">' +
      checkField('arm-option-skip-delay','Skip delay','skip_delay',armingOptions.skip_delay,'arming-flag') +
      checkField('arm-option-bypass','Bypass open sensors','force',armingOptions.force,'arming-flag') + '</div>';
    const left = bounds.right + 310 < window.innerWidth ? bounds.right + 6 : Math.max(12,bounds.right - 298);
    menu.style.left = left + 'px';
  } else {
    menu.innerHTML = '<div class="popup-menu" aria-label="Record actions">' +
      actionButton('download-data','Download data','download-records','','menu-item','download') +
      actionButton('reset-records','Reset','reset-records','','menu-item','reset') + '</div>';
    menu.style.left = (bounds.right - 298) + 'px';
  }
  menu.style.top = bounds.bottom + 4 + 'px';
}

function keypadInput(card,value) {
  codeDraft[card] = value === 'clear' ? '' : (codeDraft[card] + value).slice(0,64);
  const input = $(card + '-code');
  if (input) input.value = codeDraft[card];
}

async function useAlarm(action, card, mode) {
  if (busy || over) return;
  const command = {operation:action};
  if (card !== 'companion') command.surface = card;
  if (viaOverview) command.via_overview = true;
  if (action === 'arm') command.mode = mode;
  if (codeDraft[card]) command.code = codeDraft[card];
  if (action === 'arm' && card === 'companion' && world.alarm.state === 'disarmed') {
    for (const [name,on] of Object.entries(armingOptions)) {
      if (on) command[name] = true;
    }
    armingOptions = {skip_delay:false,force:false};
  }
  dismissPopup();
  codeDraft[card] = '';
  if ($(card + '-code')) $(card + '-code').value = '';
  viaOverview = false;
  const result = await commit(command);
  if (result?.error) {
    if (dialog?.kind === 'entity') {
      dialog.error = result.error;
      renderDialog(true);
    } else if (world.alarm.diagnostic?.message !== result.error) showAlarmError(result.error);
  } else if (result?.ok) showAlarmError('');
}

function showHistoryFor(key) {
  closeDialog();
  setMember(recordState.history.targets,'Entities:' + key,true);
  goTo('history');
}

function controlInput(input) {
  if (input.dataset.code) {
    const card = input.dataset.code;
    if (isPin()) input.value = input.value.replace(/\D/g,'').slice(0,64);
    codeDraft[card] = input.value;
    return;
  }
  if (input.dataset.search) {
    viewFilters[input.dataset.search] = input.value;
    renderConfig(true);
    return;
  }
  if (Object.hasOwn(input.dataset, "dialogSearch") && dialog) {
    const cursor = input.selectionStart;
    dialog.search = input.value;
    renderDialog(true);
    const next = $(input.id);
    next?.focus({preventScroll:true});
    next?.setSelectionRange(cursor,cursor);
    return;
  }
  if (input.dataset.field && dialog) {
    const key = input.dataset.field;
    dialog.draft[key] = input.value;
    if (input.dataset.range && $('value-' + key)) $('value-' + key).value = input.value;
    if (input.dataset.rangeText && $('range-' + key)) $('range-' + key).value = input.value;
    validateDialogDom();
  }
}

function controlChange(input) {
  if (input.dataset.armingFlag) armingOptions[input.dataset.armingFlag] = input.checked;
  if (input.dataset.addSensor) {
    if (input.checked) sensorChecked.add(input.dataset.addSensor);
    else sensorChecked.delete(input.dataset.addSensor);
    $('add-sensors-submit').disabled = !sensorChecked.size;
  }
  if (dialog && (input.dataset.flag || input.dataset.memberMode || input.dataset.bypassMode || input.dataset.groupSensor)) changeChoice(input);
  if (input.dataset.recordTarget || input.dataset.recordFilter) recordInput(input);
  if (input.dataset.historyZoom) setHistoryZoom(input.dataset.historyZoom,Number(input.value));
}

async function buttonClick(button) {
  const action = button.dataset.do, value = button.dataset.value || '';
  if (action === 'sidebar') {
    sideCollapsed = !sideCollapsed;
    renderShell();
  } else if (action === 'navigate') {
    viaOverview = value === 'overview';
    goTo(value,value === 'config' ? 'general' : null);
  }
  else if (action === 'tab') {
    if (value === 'sensors') viewFilters.sensorMode = '';
    goTo('config',value);
  } else if (action === 'mode-sensors') {
    viewFilters.sensorMode = value;
    goTo('config','sensors');
  } else if (action === 'clear-mode') {
    viewFilters.sensorMode = '';
    renderConfig(true);
  } else if (action === 'arming-menu') showPopup('arming',button);
  else if (action === 'record-menu') showPopup('records',button);
  else if (action === 'alarm-arm') {
    const [card,mode] = value.split(':');
    await useAlarm('arm',card,mode);
  } else if (action === 'alarm-disarm') await useAlarm('disarm',value);
  else if (action === 'keypad') {
    const [card,key] = value.split(':');
    keypadInput(card,key);
  } else if (action === 'siren') {
    const cmd = {operation:'set_siren',on:world.targets[SIREN].state !== 'on'};
    if (button.id === 'detail-siren-switch') cmd.surface = 'detail';
    if (viaOverview) cmd.via_overview = true;
    viaOverview = false;
    await commit(cmd);
  }
  else if (action === 'setting') await commit({operation:'set_setting',setting:value,value:!world.settings[value]});
  else if (action === 'setting-format') await commit({operation:'set_setting',setting:'code_format',value});
  else if (action === 'sensor-enabled') await commit({operation:'set_sensor_enabled',sensor:value,enabled:!world.sensors[value].enabled});
  else if (action === 'user-enabled') await commit({operation:'set_user_enabled',user:value,enabled:!world.users[value].enabled});
  else if (action === 'rule-enabled') await commit({operation:'set_rule_enabled',rule:value,enabled:!world.rules[value].enabled});
  else if (action === 'toggle-filter') {
    if (enabledFilters.has(value)) {
      enabledFilters.delete(value);
      viewFilters[value] = '';
    } else enabledFilters.add(value);
    renderConfig(true);
    $('search-' + value)?.focus({preventScroll:true});
  } else if (action === 'add-sensors') {
    const result = await commit({operation:'add_sensors',sensors:[...sensorChecked]});
    if (result?.ok) {
      sensorChecked.clear();
      renderConfig(true);
    }
  } else if (['edit-mode','edit-sensor','edit-user','edit-rule'].includes(action)) openDialog(action.slice(5),value);
  else if (action === 'new-rule') openDialog('rule','',{ruleKind:value});
  else if (action === 'open-groups') openDialog('groups','',{sensor:value,prior:clone(dialog.draft)});
  else if (action === 'edit-group') openDialog('group',value,{sensor:dialog?.opts.sensor,prior:dialog?.opts.prior});
  else if (action === 'close-dialog') closeDialog();
  else if (action === 'back-dialog') backDialog();
  else if (action === 'save-dialog') await saveDialog();
  else if (action === 'try-rule') await saveDialog(true);
  else if (action === 'draft-toggle') {
    dialog.draft[value] = !dialog.draft[value];
    if (value === 'always_on') renderDialog(true);
    else button.setAttribute('aria-checked',String(dialog.draft[value]));
    validateDialogDom();
  } else if (action === 'open-select') {
    dialog.select = dialog.select === value ? null : value;
    renderDialog(true);
  } else if (action === 'select-value') chooseSelect(value);
  else if (action === 'remove-rule-mode') {
    setMember(dialog.draft.modes,value,false);
    renderDialog(true);
  } else if (action === 'wildcard') {
    const input = $('rule-message');
    const prefix = input.value && !/\s$/.test(input.value) ? ' ' : '';
    input.value += prefix + '{{' + value + '}}';
    dialog.draft.message = input.value;
    validateDialogDom();
  } else if (action === 'entity') openDialog('entity',value);
  else if (action === 'activity-detail') openDialog('activity',value);
  else if (action === 'history-entity') showHistoryFor(value);
  else if (action === 'notifications') openDialog('notifications');
  else if (action === 'dismiss') await commit({operation:'dismiss_notification',notification:value});
  else recordClick(action,value);
}

document.addEventListener('click',event => {
  const button = event.target.closest('button[data-do]');
  if (popup && !event.target.closest('#floating-menu') && !['arming-menu','record-menu'].includes(button?.dataset.do)) dismissPopup();
  if (dialog?.select && !event.target.closest('.select-wrap') && !button) {
    dialog.select = null;
    renderDialog(true);
  }
  if (button && !button.disabled && world && !over) {
    buttonClick(button).catch(error => {
      console.error(error);
      if (dialog) {
        dialog.error = 'The request could not be completed.';
        renderDialog(true);
      } else showAlarmError('The request could not be completed.');
    });
  }
});
document.addEventListener('input',event => controlInput(event.target));
document.addEventListener('change',event => controlChange(event.target));
document.addEventListener('keydown',event => {
  if (event.key !== 'Escape') return;
  if (popup) dismissPopup();
  else if (dialog?.select) {
    dialog.select = null;
    renderDialog(true);
  } else if (dialog) closeDialog();
});
document.addEventListener('pointermove',chartMove);
document.addEventListener('pointerdown',chartDown);
document.addEventListener('pointerup',chartUp);
document.addEventListener('pointercancel',() => { chartGesture = null; });
document.addEventListener('dblclick',event => {
  if (event.target.closest('.history-chart')) recordClick('reset-zoom','');
});

document.addEventListener('wheel',event => {
  if (page === 'history' && recordState.history.zoom && event.target.closest('.history-chart') &&
      (event.shiftKey || Math.abs(event.deltaX) > Math.abs(event.deltaY))) {
    event.preventDefault();
    moveHistoryZoom(Math.sign(event.deltaX || event.deltaY));
  }
},{passive:false});

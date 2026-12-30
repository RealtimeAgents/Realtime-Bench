import {EMOTES} from './chat.js';
import {shieldPage} from './settings.js';
import {channelPage, dashboard, modView, overlay, topBar, WIDGETS} from './workspace.js';
import {clockText, paintMarkup, updateVideo} from './view.js';

const $ = id => document.getElementById(id);
const STALE_MESSAGE = 'Chat has changed. Review the current view and try again.';
const DEFAULT_WIDGETS = WIDGETS.map(([key]) => key);
const ui = {
  page: null, over: false, profile: false, light: false, dialog: null, dialogError: '', focusReturn: null,
  chatCollapsed: false, chatMenu: false, chatRoster: false, modeField: null, modeSource: null,
  icons: true, modPrefs: true, showActions: true, showHeld: true, timestamps: false, detailed: true,
  paused: false, largeChat: false, chatError: '', emotes: false, revealed: new Set(),
  userFilter: '', userSort: 'role', pages: {}, selectedUser: null, userTab: 'messages',
  actionFilter: 'all', actionFilterOpen: false, usersCollapsed: false, actionsCollapsed: false,
  dockWidget: null, layoutMenu: false, layoutLocked: false, widgets: [...DEFAULT_WIDGETS],
  modChatWidth: 515, widgetDraft: null,
  hideDashboardNav: false, settingsNav: false, verificationOpen: false, dropdown: null, raidPolicy: null, settingsNote: '',
  raidSearch: '', raidTarget: null, dismissedRaid: null, termScope: null,
  shieldMenu: false, dismissShield: false, shieldTab: 'settings',
  shieldSections: {channel: true, verification: false, automod: false},
};

let world, version, generation, runtime, pending = false;

function showView() {
  if (!world) return;
  const scroller = $('chat-scroll');
  const scrollBottom = !scroller || scroller.scrollHeight - scroller.clientHeight - scroller.scrollTop < 22;
  const anchor = scroller && !scrollBottom && [...scroller.children].find(child =>
    child.dataset.key && child.offsetTop + child.offsetHeight > scroller.scrollTop
  );
  const anchorGap = anchor ? anchor.offsetTop - scroller.scrollTop : null;
  document.documentElement.classList.toggle('light', ui.light);
  document.documentElement.classList.toggle('large-chat', ui.largeChat);
  const view = ui.page === 'channel' ? channelPage(world, ui) : ui.page === 'mod' ? modView(world, ui)
    : ui.page === 'shield' ? shieldPage(world, ui, title => topBar(world, ui, title)) : dashboard(world, ui);
  paintMarkup($('overlay'), ui.over ? '' : overlay(world, ui));
  paintMarkup($('screen'), view);
  $('screen').inert = Boolean(ui.dialog || ui.over);
  $('session-ended').hidden = !ui.over;
  const next = $('chat-scroll');
  if (next && (!ui.paused && scrollBottom || next !== scroller && !ui.paused)) {
    next.scrollTop = next.scrollHeight;
  } else if (next && anchor?.isConnected && anchorGap !== null) {
    next.scrollTop = anchor.offsetTop - anchorGap;
  }
  refreshForms();
  paintClock();
}

function paintClock() {
  document.querySelectorAll('[data-clock]').forEach(node => {
    const value = clockText(world.clock[node.dataset.clock]);
    if (node.textContent !== value) node.textContent = value;
  });
  document.querySelectorAll('[data-relative]').forEach(node => {
    const age = Math.max(0, Math.floor(world.clock.now - Number(node.dataset.relative)));
    const [amount, unit] = age >= 86400 ? [Math.floor(age / 86400), 'day']
      : age >= 3600 ? [Math.floor(age / 3600), 'hour']
        : age >= 60 ? [Math.floor(age / 60), 'minute'] : [age, 'second'];
    const value = amount ? `${amount} ${unit}${amount === 1 ? '' : 's'} ago` : 'Just now';
    if (node.textContent !== value) node.textContent = value;
  });
  updateVideo($('screen'), world.clock.elapsed);
  if (ui.dialog === 'raid-browser') updateVideo($('overlay'), world.clock.elapsed);
}

function paint(state) {
  const fresh = !world || generation !== state.generation;
  world = state.world;
  if (fresh) {
    generation = state.generation;
    ui.page = world.launch_view;
    ui.icons = world.show_mod_icons;
    ui.modPrefs = world.show_mod_icons;
    ui.settingsNav = ['moderation', 'stream'].includes(ui.page);
  }
  const over = state.phase !== 'active' || state.can_act === false;
  if (fresh || version !== state.version || ui.over !== over) {
    if (ui.over !== over && over) ui.dialog = null;
    ui.over = over;
    version = state.version;
    showView();
  } else {
    paintClock();
  }
}

async function send(command) {
  const id = runtime.newCommandId();
  let result = await runtime.command(command, id);
  for (let tries = 0; tries < 2 && result?.ok === false && result.error === STALE_MESSAGE; tries++) {
    document.querySelector('#rt-toasts .rt-toast:last-child')?.remove();
    try { await runtime.poll(); } catch { return result; }
    result = await runtime.command(command, id);
  }
  return result;
}

async function submitCommand(command, context = {}) {
  if (pending || ui.over) return;
  pending = true;
  try {
    const result = await send(command);
    if (result?.ok) {
      if (context.input && $(context.input)?.value === context.value) $(context.input).value = '';
      if (context.chat) ui.chatError = '';
      if (context.closeDialog) closeDialog();
      if (context.drop) ui.dropdown = null;
      if (context.closeMode) {
        ui.chatMenu = false;
        ui.modeField = null;
      }
      if (command.operation === 'set_raid_policy') {
        ui.raidPolicy = null;
        ui.settingsNote = 'Raid settings saved.';
      }
      if (command.operation === 'set_shield') {
        ui.shieldMenu = false;
        ui.dismissShield = false;
      }
      if (command.operation === 'start_raid' && ui.dialog === 'raid-browser') closeDialog();
      if (command.operation === 'clear_chat') {
        ui.chatMenu = false;
        ui.revealed.clear();
      }
    } else if (result?.error) {
      if (context.chat) ui.chatError = result.error;
      if (ui.dialog) ui.dialogError = result.error;
    }
  } finally {
    pending = false;
    showView();
  }
}

function navigate(page) {
  ui.page = page;
  ui.profile = false;
  ui.chatMenu = false;
  ui.chatRoster = false;
  ui.chatError = '';
  ui.chatCollapsed = false;
  ui.modeField = null;
  ui.selectedUser = null;
  ui.emotes = false;
  ui.layoutMenu = false;
  ui.widgetDraft = null;
  ui.dropdown = null;
  ui.verificationOpen = false;
  ui.settingsNav = ['moderation', 'stream'].includes(page);
  ui.raidPolicy = null;
  ui.settingsNote = '';
  ui.shieldMenu = false;
  ui.shieldTab = 'settings';
  ui.dialog = null;
  ui.dialogError = '';
}

function openDialog(name, origin) {
  ui.dialog = name;
  ui.dialogError = '';
  ui.focusReturn = origin?.id ?? null;
  ui.layoutMenu = false;
  showView();
  $(name === 'raid-browser' ? 'raid-search' : 'dialog-close')?.focus({preventScroll: true});
}

function closeDialog() {
  const focus = ui.focusReturn;
  ui.dialog = null;
  ui.dialogError = '';
  ui.focusReturn = null;
  showView();
  $(focus)?.focus({preventScroll: true});
}

function selectUser(id) {
  ui.selectedUser = id;
  ui.userTab = 'messages';
  ui.usersCollapsed = false;
  ui.chatRoster = false;
  ui.chatMenu = false;
  const history = $('user-history');
  if (history) history.scrollTop = 0;
}

function byName(rows, name) {
  const clean = name.replace(/^@/, '').toLowerCase();
  return Object.values(rows).find(row => row.name.toLowerCase() === clean);
}

function parseChat(text) {
  if (!text.startsWith('/')) return {operation: 'chat', text};
  const [raw, ...args] = text.split(/\s+/);
  const slash = raw.toLowerCase();
  if (slash === '/user') {
    const person = args.length === 1 ? byName(world.users, args[0]) : null;
    return person ? {userCard: person.id} : {error: 'Use /user followed by a username in this channel.'};
  }
  if (slash === '/timeout') {
    const person = args[0] ? byName(world.users, args[0]) : null;
    const match = (args[1] || '600s').match(/^(\d+)([smhd]?)$/i);
    const seconds = match ? Number(match[1]) * ({s: 1, m: 60, h: 3600, d: 86400, '': 1}[match[2].toLowerCase()]) : 0;
    const reason = text.match(/^\/timeout\s+\S+\s+\S+\s+(.*)$/i)?.[1] ?? '';
    return person && seconds >= 1 && seconds <= 1209600
      ? {operation: 'timeout', user: person.id, seconds, reason}
      : {error: 'Use /timeout username [duration] [reason].'};
  }
  if (slash === '/raid' || slash === '/shoutout') {
    const channel = args.length === 1 ? byName(world.channels, args[0]) : null;
    return channel ? {operation: slash === '/raid' ? 'start_raid' : 'shoutout', channel: channel.id}
      : {error: `Use ${slash} followed by a channel name.`};
  }
  if (slash === '/slow' && args.length === 1 && /^\d+$/.test(args[0]) && Number(args[0]) >= 1 && Number(args[0]) <= 3600) {
    return {operation: 'set_mode', field: 'slow', value: Number(args[0])};
  }
  if (args.length === 0) {
    if (slash === '/slowoff') return {operation: 'set_mode', field: 'slow', value: 0};
    if (slash === '/subscribers' || slash === '/subscribersoff')
      return {operation: 'set_mode', field: 'subscribers', value: slash === '/subscribers'};
    if (slash === '/shield' || slash === '/shieldoff')
      return {operation: 'set_shield', active: slash === '/shield'};
  }
  return {error: 'That chat command is not available. Check the command and its arguments.'};
}

function refreshForms() {
  const valid = {
    'chat-submit': 'chat-message',
    'mod-comment-add': 'mod-comment-text',
    'term-add': 'term-value',
    'custom-timeout-submit': 'custom-timeout',
  };
  for (const [control, input] of Object.entries(valid)) {
    const button = $(control);
    const text = $(input)?.value.trim() ?? '';
    if (!button) continue;
    button.disabled = input === 'custom-timeout' ? !/^\d{1,7}$/.test(text) || Number(text) < 1 || Number(text) > 1209600
      : input === 'term-value' ? text.length < 2 : !text;
  }
}

function handleForm(event) {
  const form = event.target;
  if (!world || ui.over || !form.matches('form')) return;
  event.preventDefault();
  if (pending) return;
  if (form.id === 'chat-form') {
    const field = $('chat-message');
    const input = field.value;
    const text = input.trim();
    if (!text) return;
    const command = parseChat(text);
    if (command.error) {
      ui.chatError = command.error;
      showView();
      return;
    }
    if (command.userCard) {
      selectUser(command.userCard);
      field.value = '';
      ui.chatError = '';
      showView();
      return;
    }
    void submitCommand(command, {input: field.id, value: input, chat: true});
    return;
  }
  if (form.id === 'mod-comment-form') {
    const field = $('mod-comment-text');
    if (field.value.trim()) void submitCommand({operation: 'mod_comment', user: ui.selectedUser, text: field.value.trim()},
      {input: field.id, value: field.value});
  }
  if (form.id === 'timeout-form') {
    if ($('custom-timeout-submit').disabled) return;
    const field = $('custom-timeout');
    void submitCommand({operation: 'timeout', user: ui.selectedUser, seconds: Number(field.value.trim()), reason: ''},
      {input: field.id, value: field.value});
  }
  if (form.id === 'term-form') {
    const field = $('term-value');
    if ($('term-add').disabled) return;
    void submitCommand({operation: 'change_term', scope: form.dataset.scope, term: field.value.trim(), add: true},
      {input: field.id, value: field.value});
  }
}

const actions = {
  navigate: value => navigate(value),
  profile: () => { ui.profile = !ui.profile; },
  'dashboard-menu': () => { ui.hideDashboardNav = !ui.hideDashboardNav; },
  'settings-nav': () => { ui.settingsNav = !ui.settingsNav; },
  'chat-settings': (_, element) => {
    ui.chatMenu = element.id !== 'chat-settings-close';
    ui.chatRoster = false;
    if (ui.page !== 'mod') ui.selectedUser = null;
    ui.modeField = null;
  },
  'switch-prefs': () => { ui.modPrefs = !ui.modPrefs; },
  'mode-back': () => { ui.modeField = null; },
  'mode-close': () => { ui.modeField = null; ui.chatMenu = false; },
  'open-mode': data => { ui.modeField = data.field; ui.modeSource = data.source; },
  'mode-choice': data => {
    void submitCommand({operation: 'set_mode', field: data.field, value: data.value}, {closeMode: true});
  },
  preference: name => { ui[name] = !ui[name]; },
  reveal: id => { ui.revealed.add(id); },
  'select-user': id => selectUser(id),
  'close-user': () => { ui.selectedUser = null; ui.userTab = 'messages'; },
  'user-tab': name => {
    ui.userTab = name;
    if ($('user-history')) $('user-history').scrollTop = 0;
  },
  'user-sort': () => { ui.userSort = ui.userSort === 'role' ? 'account' : 'role'; ui.pages.roster = 0; },
  'refresh-roster': () => { void runtime.poll(); },
  'toggle-users': () => { ui.usersCollapsed = !ui.usersCollapsed; },
  'focus-user-search': () => {
    ui.selectedUser = null;
    ui.usersCollapsed = false;
    showView();
    $('user-filter')?.focus({preventScroll: true});
  },
  'channel-actions-toggle': () => {
    ui.actionsCollapsed = !ui.actionsCollapsed;
    if (ui.modeSource === 'actions') ui.modeField = null;
  },
  paginate: data => { ui.pages[data.key] = data.index; },
  'clear-timeout-field': () => { $('custom-timeout').value = ''; },
  'action-filter': () => { ui.actionFilterOpen = !ui.actionFilterOpen; },
  'choose-action-filter': value => { ui.actionFilter = value; ui.actionFilterOpen = false; },
  'shield-banner': () => {
    if (ui.chatCollapsed) ui.chatCollapsed = false;
    ui.shieldMenu = !ui.shieldMenu;
  },
  'dismiss-shield': () => { ui.dismissShield = true; },
  'shield-tab': value => { ui.shieldTab = value; ui.dropdown = null; },
  'shield-section': value => {
    const opened = !ui.shieldSections[value];
    ui.shieldSections = {channel: false, verification: false, automod: false, [value]: opened};
    ui.dropdown = null;
  },
  'verification-page': () => { ui.verificationOpen = !ui.verificationOpen; ui.dropdown = null; },
  dropdown: value => { ui.dropdown = ui.dropdown === value ? null : value; },
  'drop-choice': command => { void submitCommand(command, {drop: true}); },
  'raid-policy': value => { ui.raidPolicy = value; ui.settingsNote = ''; },
  'save-raid-policy': () => { void submitCommand({operation: 'set_raid_policy', policy: ui.raidPolicy ?? world.settings.raid_policy}); },
  'raid-browser': (_, element) => {
    ui.raidSearch = '';
    ui.raidTarget = null;
    openDialog('raid-browser', element);
  },
  'raid-target': id => { ui.raidTarget = id; },
  'dismiss-raid': id => { ui.dismissedRaid = id; },
  'recent-raids': (_, element) => openDialog('recent-raids', element),
  terms: (scope, element) => { ui.termScope = scope; openDialog('terms', element); },
  'close-dialog': () => closeDialog(),
  appearance: (_, element) => openDialog('appearance', element),
  'clear-chat': () => { void submitCommand({operation: 'clear_chat'}); },
  'collapse-chat': () => { ui.chatCollapsed = !ui.chatCollapsed; ui.chatMenu = false; },
  'chat-roster': () => {
    if (ui.page === 'mod') {
      ui.usersCollapsed = false;
      ui.selectedUser = null;
    } else {
      ui.chatRoster = !ui.chatRoster;
      ui.selectedUser = null;
      ui.chatMenu = false;
    }
  },
  emotes: () => { ui.emotes = !ui.emotes; },
  'insert-emote': token => {
    if (!(token in EMOTES)) return;
    const input = $('chat-message');
    input.value = `${input.value.trimEnd()}${input.value.trim() ? ' ' : ''}:${token}: `.slice(0, 500);
    ui.emotes = false;
    input.focus({preventScroll: true});
  },
  'layout-menu': () => { ui.layoutMenu = !ui.layoutMenu; },
  'layout-widgets': () => { ui.widgetDraft = [...ui.widgets]; ui.layoutMenu = false; },
  'layout-reset': () => { ui.widgetDraft = [...DEFAULT_WIDGETS]; },
  'layout-cancel': () => { ui.widgetDraft = null; },
  'layout-save': () => { ui.widgets = ui.widgetDraft; ui.widgetDraft = null; },
  'widget-toggle': name => {
    ui.widgetDraft = ui.widgetDraft.includes(name) ? ui.widgetDraft.filter(key => key !== name) : [...ui.widgetDraft, name];
  },
  dock: (name, element) => {
    if (name === 'chat' || name === 'automod') {
      if (!ui.widgets.includes(name)) ui.widgets = [...ui.widgets, name];
      showView();
      $(name === 'chat' ? 'chat-message' : 'automod-queue')?.focus({preventScroll: true});
    } else {
      ui.dockWidget = name;
      openDialog('dock', element);
    }
  },
  command: value => { void submitCommand(value); },
};

document.addEventListener('submit', handleForm);
document.addEventListener('input', event => {
  if (event.target.id === 'raid-search') { ui.raidSearch = event.target.value; showView(); }
  if (event.target.id === 'user-filter') {
    ui.userFilter = event.target.value;
    ui.pages.roster = 0;
    showView();
  }
  if (event.target.id === 'chat-message' && ui.chatError) { ui.chatError = ''; showView(); }
  refreshForms();
});
document.addEventListener('click', event => {
  if (!world || ui.over) return;
  if (event.target.id === 'modal-backdrop') {
    closeDialog();
    return;
  }
  const element = event.target.closest('button[data-action]');
  if (!element || element.disabled) {
    if (ui.profile && !event.target.closest('#profile-menu')) { ui.profile = false; showView(); }
    return;
  }
  const action = element.dataset.action;
  if (ui.dropdown && !element.closest('.dropdown')) ui.dropdown = null;
  if (ui.profile && action !== 'profile' && !element.closest('#profile-menu')) ui.profile = false;
  const value = element.dataset.value ? JSON.parse(element.dataset.value) : undefined;
  actions[action]?.(value, element);
  showView();
});
document.addEventListener('keydown', event => {
  if (!world || ui.over) return;
  if (ui.dialog && event.key === 'Tab') {
    const items = [...$('overlay').querySelectorAll('button:not(:disabled), input:not(:disabled)')];
    if (!items.length) return;
    if (event.shiftKey && document.activeElement === items[0]) {
      event.preventDefault();
      items.at(-1).focus();
    } else if (!event.shiftKey && document.activeElement === items.at(-1)) {
      event.preventDefault();
      items[0].focus();
    }
  }
  if (event.key !== 'Escape') return;
  if (ui.dialog) { closeDialog(); return; }
  if (ui.dropdown) ui.dropdown = null;
  else if (ui.modeField) ui.modeField = null;
  else if (ui.chatMenu) ui.chatMenu = false;
  else if (ui.selectedUser) ui.selectedUser = null;
  else if (ui.widgetDraft) ui.widgetDraft = null;
  else {
    ui.profile = false;
    ui.chatRoster = false;
    ui.layoutMenu = false;
    ui.shieldMenu = false;
    ui.emotes = false;
  }
  showView();
});

let resize = null;
document.addEventListener('pointerdown', event => {
  if (event.target.id !== 'chat-resize' || ui.layoutLocked) return;
  resize = {at: event.clientX, width: ui.modChatWidth, id: event.pointerId};
  event.target.setPointerCapture(event.pointerId);
});
document.addEventListener('pointermove', event => {
  if (!resize || event.pointerId !== resize.id) return;
  ui.modChatWidth = Math.max(410, Math.min(660, resize.width + resize.at - event.clientX));
  $('mod-view')?.style.setProperty('--mod-chat-width', `${ui.modChatWidth}px`);
});
for (const name of ['pointerup', 'pointercancel']) {
  document.addEventListener(name, () => { resize = null; });
}
document.addEventListener('dragstart', event => {
  const row = event.target.closest('[data-widget]');
  if (row && ui.widgetDraft && !ui.layoutLocked) event.dataTransfer.setData('text/plain', row.dataset.widget);
});
document.addEventListener('dragover', event => {
  if (event.target.closest('[data-widget]') && !ui.layoutLocked) event.preventDefault();
});
document.addEventListener('drop', event => {
  const row = event.target.closest('[data-widget]');
  if (!row || !ui.widgetDraft || ui.layoutLocked) return;
  event.preventDefault();
  const item = event.dataTransfer.getData('text/plain');
  if (!ui.widgetDraft.includes(item) || item === row.dataset.widget) return;
  const list = ui.widgetDraft.filter(name => name !== item);
  list.splice(list.indexOf(row.dataset.widget), 0, item);
  ui.widgetDraft = list;
  showView();
});

runtime = new RealtimeRuntime({
  scenario: window.__taskBootstrap.v0, episode: window.__taskBootstrap.v1, onState: paint,
}).start();
window.addEventListener('pagehide', () => runtime.stop(), {once: true});

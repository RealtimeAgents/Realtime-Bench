import {icon} from './icons.js';
import {avatar, button, datetime, duration, escape, glyph, toggle, video} from './view.js';
import {channelModeRows, chatPanel, modeChooser, userDetails, userRoster, valueRow} from './chat.js';
import {moderation, streamSettings, termBody} from './settings.js';

const ACTIONS = {
  delete: 'Message deleted', timeout: 'Timeout', untimeout: 'Timeout removed', ban: 'Ban', unban: 'Unban',
  allow: 'AutoMod allowed', deny: 'AutoMod denied', mode: 'Channel mode updated', settings: 'Settings updated',
  terms: 'Terms updated', clear: 'Chat cleared', raid: 'Raid',
};
const ACTION_ICONS = {delete: 'trash', timeout: 'clock', untimeout: 'clock', ban: 'ban', unban: 'ban',
  allow: 'shield', deny: 'shield', mode: 'gear', settings: 'gear', terms: 'chat', clear: 'trash', raid: 'spark'};
export const WIDGETS = [
  ['mods', 'Active Mods'], ['activity', 'Activity Feed'], ['actions', 'Mod Actions'], ['automod', 'AutoMod Queue'],
  ['chat', 'Chat'], ['player', 'Player'], ['session', 'Session'],
];

export function topBar(w, ui, title = '') {
  const person = w.users[w.operator];
  const dashboard = ['manager', 'moderation', 'stream'].includes(ui.page);
  return `<header id="topbar" class="topbar ${dashboard ? 'dashboard-topbar' : ''}">
    <div class="top-left">
      ${dashboard ? `${glyph('menu', 'dashboard-menu', 'dashboard-menu', 'Toggle dashboard navigation')}<strong>${escape(title)}</strong>`
        : `<span class="brand"><span class="brand-mark">${icon('mark', 29)}</span>Rushvale</span>`}
    </div>
    <div class="top-right">
      <span class="chrome-icon" aria-hidden="true">${icon('help')}</span>
      <span class="chrome-icon" aria-hidden="true">${icon('spark')}</span>
      <span class="chrome-icon" aria-hidden="true">${icon('inbox')}</span>
      <span class="chrome-icon" aria-hidden="true">${icon('chat')}</span>
      ${glyph('person', 'profile-button', 'profile', 'Profile', undefined, 'profile-button')}
    </div>
    ${ui.profile ? `<section id="profile-menu" class="profile-menu">
      <div class="profile-card">${avatar(person)}<div><strong>${escape(person.name)}</strong>
        <p class="online"><i></i> Online</p></div></div>
      ${button('Channel', 'profile-channel', 'navigate', {glyph: 'person', value: 'channel'})}
      ${button('Creator Dashboard', 'profile-dashboard', 'navigate', {glyph: 'layout', value: 'manager'})}
      ${toggle('Dark Theme', 'profile-theme', !ui.light, 'preference', 'light')}
    </section>` : ''}
  </header>`;
}

function channelTitle(channel) {
  return `<div class="stream-meta">
    <div class="avatar channel-avatar" aria-hidden="true">${icon('mark', 36)}</div>
    <div class="stream-title-block">
      <h1>${escape(channel.name)}</h1>
      <div class="stream-title">${escape(channel.title)}</div>
      <div class="category">${escape(channel.category)}</div>
      <div class="tags">${channel.tags.map(tag => `<span>${escape(tag)}</span>`).join('')}</div>
    </div>
    <div class="stream-numbers">
      <span class="viewer-number">${icon('viewer', 24)} ${channel.viewers.toLocaleString('en-US')}</span>
      <span data-clock="uptime"></span>
    </div>
  </div>`;
}

export function player(w, {title = true, header = false, small = false} = {}) {
  const channel = w.channels[w.home];
  return `<section id="stream-player" class="stream-player ${small ? 'compact-player' : ''}">
    ${header ? `<header class="widget-head player-head">
      <div>${avatar(w.users[w.operator], 'tiny')}<strong>${escape(channel.name)}</strong></div>
      <span class="player-menu" aria-hidden="true">${icon('more')}</span>
    </header>` : ''}
    <div class="video-frame">
      ${video(channel, {id: 'home'})}
      ${channel.live ? '<span class="live-label">LIVE</span>' : ''}
      <div class="video-indicators" aria-hidden="true">${icon('volume', 21)}<span></span>${icon('gear', 21)}${icon('expand', 21)}</div>
    </div>
    ${title ? channelTitle(channel) : ''}
  </section>`;
}

function outgoing(w, ui) {
  const raid = w.raids[w.outgoing];
  if (!raid || ui.dismissedRaid === raid.id) return '';
  const target = w.channels[raid.channel];
  const pending = ['ready', 'countdown'].includes(raid.status);
  const status = {sent: 'Raid sent', cancelled: 'Raid cancelled', failed: 'Raid ended', ready: 'Ready to raid', countdown: 'Raid starting'};
  return `<section id="outgoing-raid" class="outgoing-raid" data-status="${raid.status}">
    <div class="outgoing-text">
      <strong>${status[raid.status]} · ${escape(target.name)}</strong>
      ${pending ? `<div class="raid-live-details">
        ${raid.status === 'countdown' ? '<span>Raid Now in <strong data-clock="raid_ready_in"></strong></span>' : ''}
        <span>Auto-send in <strong data-clock="raid_send_in"></strong></span>
        <span>${w.channels[w.home].viewers.toLocaleString('en-US')} viewers</span>
      </div>` : `<span>${raid.status === 'sent' ? `${raid.viewers.toLocaleString('en-US')} viewers transferred` : escape(raid.reason)}</span>`}
    </div>
    <div class="outgoing-buttons">
      ${pending ? ` ${button('Cancel', 'cancel-raid', 'command', {cls: 'secondary', value: {operation: 'cancel_raid'}})}
        ${raid.status === 'ready' ? button('Raid Now', 'send-raid', 'command',
          {cls: 'primary', value: {operation: 'send_raid'}}) : ''}`
        : glyph('close', 'dismiss-raid', 'dismiss-raid', 'Dismiss raid result', raid.id)}
    </div>
  </section>`;
}

export function channelPage(w, ui) {
  return `<main id="channel-page" class="channel-page">
    ${topBar(w, ui)}
    <div class="channel-layout ${ui.chatCollapsed ? 'chat-is-collapsed' : ''}">
      <div class="channel-content scroll-surface">
        ${player(w)}
        ${outgoing(w, ui)}
      </div>
      ${chatPanel(w, ui, 'STREAM CHAT')}
    </div>
  </main>`;
}

function actionList(w, ui, dock = false) {
  const type = ui.actionFilter;
  const rows = w.actions.filter(row => type === 'all' || row.kind === type).slice(-40).reverse();
  const prefix = dock ? 'dock-action' : 'mod-action';
  return `<section id="${prefix}-list" class="widget mod-actions">
    <header class="widget-head">
      <h2>MOD ACTIONS</h2>
      ${button('Filter', `${prefix}-filter`, 'action-filter', {cls: 'text-button'})}
      <span class="chrome-icon" aria-hidden="true">${icon('more', 19)}</span>
    </header>
    ${ui.actionFilterOpen ? `<div class="action-filter-menu option-menu">
      ${[['all', 'All Actions'], ...Object.entries(ACTIONS)].map(([name, label]) => button(label,
        `${prefix}-filter-${name}`, 'choose-action-filter', {value: name, cls: 'option',
          attributes: `aria-pressed="${type === name}"`})).join('')}
    </div>` : ''}
    <div class="action-count">${type === 'all' ? w.totals.actions : rows.length} Actions
      ${type === 'all' ? '' : ` · ${ACTIONS[type]}`}</div>
    <div class="action-list scroll-surface">
      ${rows.length ? rows.map(row => {
        const username = row.user ? w.users[row.user]?.name : null;
        const actor = row.actor ? w.users[row.actor]?.name : null;
        let text = row.text || '';
        if (row.kind === 'timeout') text = `Timed out for ${duration(row.duration)}${text ? ` · ${text}` : ''}`;
        return `<article class="action-item" data-key="${row.id}">
          ${icon(ACTION_ICONS[row.kind] || 'list', 22)}
          <div><strong>${escape(username || ACTIONS[row.kind])}</strong>
          <p>${actor ? `Updated by ${escape(actor)}` : escape(ACTIONS[row.kind])}
            ${text ? ` · ${escape(text)}` : ''} · <time data-relative="${row.at}">${datetime(row.at)}</time></p></div>
        </article>`;
      }).join('') : `<div class="widget-empty">${icon('list', 36)}<strong>All Caught Up</strong>
        <p>We'll show bans, timeouts, chat mode changes, and other mod actions here.</p></div>`}
    </div>
  </section>`;
}

function autoMod(w) {
  return `<section id="automod-queue" class="widget automod-queue">
    <header class="widget-head"><h2>AUTOMOD QUEUE</h2>
      <span class="chrome-icon" aria-hidden="true">${icon('more', 19)}</span></header>
    <div class="held-list scroll-surface">
      ${w.held_ids.length ? w.held_ids.slice().reverse().map(id => {
        const row = w.messages[id];
        const person = w.users[row.user];
        return `<article class="held-item" data-key="${id}">
          <strong class="${escape(person.color)}">${escape(person.name)}</strong>
          <p>${escape(row.text)}</p><div>
            ${button('Allow', `allow-${id}`, 'command', {cls: 'primary', value: {operation: 'review_message', message: id, allow: true}})}
            ${button('Deny', `deny-${id}`, 'command', {cls: 'secondary', value: {operation: 'review_message', message: id, allow: false}})}
          </div>
        </article>`;
      }).join('') : `<div class="widget-empty">${icon('shield', 40)}<strong>Ready For Caught Messages</strong>
        <p>Messages held by AutoMod will display here.</p>
        ${button("Edit this channel’s AutoMod settings", 'automod-admin', 'navigate', {cls: 'text-button', value: 'moderation'})}
      </div>`}
    </div>
  </section>`;
}

function channelTools(w, ui) {
  return `<aside id="channel-tools" class="channel-tools">
    <header class="widget-head tools-head">${avatar(w.users[w.operator], 'tiny')}<h2>CHANNEL TOOLS</h2></header>
    <section id="users-in-chat-panel" class="channel-tool users-tool">
      <header class="tool-head">
        ${glyph(ui.usersCollapsed ? 'next' : 'down', 'users-in-chat-toggle', 'toggle-users', 'Users In Chat')}
        <h3>Users In Chat</h3>
        ${glyph('search', 'focus-user-search', 'focus-user-search', 'Filter users')}
      </header>
      ${ui.usersCollapsed ? '' : (ui.selectedUser ? userDetails(w, ui, true) : userRoster(w, ui))}
    </section>
    <section id="channel-actions-panel" class="channel-tool actions-tool">
      <header class="tool-head">
        ${glyph(ui.actionsCollapsed ? 'next' : 'down', 'channel-actions-toggle', 'channel-actions-toggle', 'Channel Actions')}
        <h3>Channel Actions</h3>
      </header>
      ${ui.actionsCollapsed ? '' : `<div class="channel-action-rows">
        ${channelModeRows(w, 'actions')}
        <div class="row-group">
          ${valueRow('Blocked Terms', String(w.settings.blocked_terms.length), 'action-blocked-terms', 'terms', 'blocked')}
          ${valueRow('Permitted Terms', String(w.settings.permitted_terms.length), 'action-permitted-terms', 'terms', 'permitted')}
        </div>
        <div class="row-group">
          ${valueRow('Creator Dashboard', '', 'action-dashboard', 'navigate', 'manager', 'arrow')}
          ${valueRow('Review Recent Raids', '', 'action-recent-raids', 'recent-raids')}
        </div>
      </div>`}
      ${ui.modeField && ui.modeSource === 'actions' ? modeChooser(w, ui, 'actions') : ''}
    </section>
  </aside>`;
}

function dock(w, ui) {
  const countMods = Object.values(w.users).filter(row => row.role === 'moderator' && row.present).length;
  const icons = {session: 'live', mods: 'sword', activity: 'bolt', chat: 'chat', actions: 'clock', automod: 'shield', player: 'video'};
  const names = Object.fromEntries(WIDGETS);
  const stats = {mods: countMods, activity: w.activity.length, actions: w.totals.actions, automod: w.held_ids.length};
  return `<nav id="mod-dock" class="mod-dock" aria-label="Mod View dock">
    <span class="brand-mark mini">${icon('mark', 28)}</span>
    <div class="dock-top">
      ${['session', 'mods', 'activity', 'chat', 'actions', 'automod'].filter(key => ui.widgets.includes(key)).map(key => `<div>
        ${glyph(icons[key], `dock-${key}`, 'dock', names[key], key)}
        ${key === 'session' ? `<small ${w.channels[w.home].live ? 'data-clock="uptime"' : ''}>${w.channels[w.home].live ? '' : 'Offline'}</small>`
          : stats[key] !== undefined ? `<small>${stats[key]}</small>` : ''}
      </div>`).join('')}
    </div>
    <div class="dock-bottom">
      ${glyph('pencil', 'layout-edit', 'layout-menu', 'Edit layout')}
      ${glyph('exit', 'go-channel', 'navigate', 'Go to Channel Page', 'channel')}
    </div>
    ${ui.layoutMenu ? `<div class="layout-menu option-menu">
      ${button('Add/Remove Widgets', 'layout-widgets', 'layout-widgets', {glyph: 'layout', cls: 'option'})}
      ${toggle('Lock Layout', 'layout-lock', ui.layoutLocked, 'preference', 'layoutLocked')}
      ${toggle('Dark Theme', 'layout-theme', !ui.light, 'preference', 'light')}
    </div>` : ''}
  </nav>`;
}

function widgetEditor(w, ui) {
  return `<section id="widget-editor" class="widget-editor">
    <header><h2>Add Or Remove Widgets</h2><p>Your Mod View for ${escape(w.channels[w.home].name)}</p></header>
    <div class="widget-editor-body">
      <div class="section-label">DRAG WIDGETS TO ADD</div>
      ${ui.widgetDraft.length === WIDGETS.length ? '<p>All widgets have been added</p>' : ''}
      ${WIDGETS.filter(([id]) => !ui.widgetDraft.includes(id)).map(([id, label]) =>
        button(label, `widget-add-${id}`, 'widget-toggle', {value: id, cls: 'widget-editor-row'})).join('')}
      <div class="section-label">ADDED</div>
      ${ui.widgetDraft.map(id => `<div class="widget-editor-row" draggable="true" data-widget="${id}">
        <span aria-hidden="true">⠿</span><strong>${escape(Object.fromEntries(WIDGETS)[id])}</strong>
        ${glyph('close', `widget-remove-${id}`, 'widget-toggle', `Remove ${Object.fromEntries(WIDGETS)[id]}`, id)}
      </div>`).join('')}
      ${button('Reset layout to default', 'layout-reset', 'layout-reset', {cls: 'secondary'})}
    </div>
    <footer class="dialog-footer">
      ${button('Cancel', 'layout-cancel', 'layout-cancel', {cls: 'secondary'})}
      ${button('Save', 'layout-save', 'layout-save', {cls: 'primary'})}
    </footer>
  </section>`;
}

export function modView(w, ui) {
  const views = {actions: () => actionList(w, ui), automod: () => autoMod(w)};
  const main = ui.widgets.includes('player') ? player(w, {header: true}) : '';
  const grid = ui.widgets.filter(key => ['actions', 'automod'].includes(key)).map(key => views[key]()).join('');
  return `<main id="mod-view" class="mod-view ${ui.widgetDraft ? 'editing-layout' : ''}"
    style="--mod-chat-width:${ui.modChatWidth}px">
    ${dock(w, ui)}
    <section id="mod-center" class="mod-center">
      ${main}
      ${outgoing(w, ui)}
      ${grid ? `<div class="mod-bottom">${grid}</div>` : ''}
    </section>
    ${ui.widgets.includes('chat') ? chatPanel(w, ui, 'CHAT') : '<div class="empty-widget"></div>'}
    ${!ui.layoutLocked ? '<div id="chat-resize" class="chat-resize" aria-hidden="true"></div>' : ''}
    ${ui.widgetDraft ? widgetEditor(w, ui) : channelTools(w, ui)}
  </main>`;
}

function activity(w) {
  return `<header class="widget-head"><h2>Activity Feed</h2></header>
    <div class="activity-list scroll-surface">
      ${w.activity.slice(-22).reverse().map(row => `<article class="activity-item" data-key="${row.id}">
        ${icon(row.kind === 'follow' ? 'heart' : 'spark', 21)}
        <span>${escape(row.text)}</span><time>${datetime(row.at)}</time>
      </article>`).join('') || '<p class="empty-note">No activity yet.</p>'}
    </div>`;
}

function remoteMode(channel) {
  return channel.chat_mode === 'open' ? 'Open chat'
    : channel.chat_mode === 'subscribers' ? 'Subscribers only'
    : channel.follow_min > 0 ? `Followers only · ${duration(channel.follow_min)}` : 'Followers only';
}

function manager(w, ui) {
  const owner = w.users[w.operator].role === 'broadcaster';
  const sources = Object.values(w.channels).filter(channel => channel.id !== w.home);
  const raidPending = ['countdown', 'ready'].includes(w.raids[w.outgoing]?.status);
  return `<div id="manager" class="manager ${ui.chatCollapsed ? 'chat-is-collapsed' : ''}">
    <div class="manager-main scroll-surface">
      ${player(w, {header: true, small: true})}
      ${outgoing(w, ui)}
      <section class="widget collaboration">
        <header class="widget-head"><h2>Collaboration</h2></header>
        ${sources.map(channel => `<div class="collab-row" data-key="${channel.id}">
          <strong>${escape(channel.name)}</strong><span>${escape(channel.category)}</span>
          <span class="${channel.live ? 'remote-live' : 'muted'}">${channel.live ? 'Live' : 'Offline'}</span>
        </div>`).join('')}
      </section>
    </div>
    <div class="manager-side">
      <section class="widget quick-actions">
        <header class="widget-head"><h2>Quick Actions</h2></header>
        <div class="quick-grid">
          ${owner && !raidPending && w.channels[w.home].live
            ? button('Raid Channel', 'raid-channel', 'raid-browser', {glyph: 'spark', cls: 'quick-raid'}) : ''}
          ${owner && w.channels[w.home].live && w.raid_stop_until === null ? button('Stop Raids', 'stop-raids', 'command', {glyph: 'ban',
            cls: 'quick-stop', value: {operation: 'stop_raids'}}) : ''}
          ${button('Shield Mode', 'manager-shield', w.shield.active ? 'shield-banner' : 'command',
            {glyph: 'shield', cls: 'quick-shield', value: w.shield.active ? undefined : {operation: 'set_shield', active: true}})}
        </div>
        ${w.raid_stop_until !== null ? '<div class="stop-timer">Incoming raids paused <strong data-clock="raid_stop_in"></strong></div>' : ''}
      </section>
      <section class="widget activity-feed">${activity(w)}</section>
    </div>
    ${chatPanel(w, ui, 'My Chat')}
  </div>`;
}

function dashboardNav(ui) {
  const row = (label, id, glyphName, value, active = false) => button(label, id, 'navigate',
    {glyph: glyphName, value, cls: active ? 'active' : ''});
  return `<aside id="dashboard-sidebar" class="dashboard-sidebar ${ui.hideDashboardNav ? 'closed' : ''}">
    <header><strong>CREATOR DASHBOARD</strong>${glyph('exit', 'dashboard-channel', 'navigate', 'Go to Channel Page', 'channel')}</header>
    <nav aria-label="Creator Dashboard">
      ${row('Stream Manager', 'dashboard-manager', 'live', 'manager', ui.page === 'manager')}
      <div class="nav-context">${icon('list', 21)} Insights</div>
      <div class="nav-context">${icon('people', 21)} Community</div>
      <div class="nav-context">${icon('video', 21)} Content</div>
      ${button('Settings', 'dashboard-settings-toggle', 'settings-nav', {glyph: 'gear', attributes: `aria-expanded="${ui.settingsNav}"`})}
      ${ui.settingsNav ? `<div class="subnav">
        ${row('Stream', 'dashboard-stream', '', 'stream', ui.page === 'stream')}
        <div class="nav-context">Channel</div>
        ${row('Moderation', 'dashboard-moderation', '', 'moderation', ui.page === 'moderation')}
      </div>` : ''}
      <div class="nav-context">${icon('layout', 21)} Streaming Tools</div>
      <div class="nav-context">${icon('spark', 21)} Extensions</div>
      <div class="nav-context">${icon('shield', 21)} Safety Center</div>
    </nav>
  </aside>`;
}

export function dashboard(w, ui) {
  const heading = {manager: 'Stream Manager', moderation: 'Moderation', stream: 'Stream'}[ui.page];
  return `<main id="dashboard" class="dashboard">
    ${topBar(w, ui, heading)}
    <div class="dashboard-body ${ui.hideDashboardNav ? 'without-nav' : ''}">
      ${dashboardNav(ui)}
      ${ui.page === 'manager' ? manager(w, ui)
        : ui.page === 'moderation' ? moderation(w, ui) : streamSettings(w, ui)}
    </div>
  </main>`;
}

export function raidBrowser(w, ui) {
  const search = ui.raidSearch.trim().toLowerCase();
  const channels = Object.values(w.channels).filter(row => row.id !== w.home);
  const found = channels.filter(row => `${row.name} ${row.category}`.toLowerCase().includes(search));
  const target = w.channels[ui.raidTarget];
  const eligible = target?.live && target.accept_raids;
  return `<div id="raid-browser-body" class="raid-browser">
    <div class="raid-search-row">
      ${icon('search', 24)}<input id="raid-search" value="${escape(ui.raidSearch)}" placeholder="Search channels" aria-label="Search channels">
      <span>${found.length} of ${channels.length} channels</span>
    </div>
    <div class="raid-channels">
      ${found.map(row => `<div class="raid-channel-row" data-key="${row.id}">
        ${video(row, {small: true, id: `raid-${row.id}`})}
        <div class="raid-identity"><strong>${escape(row.name)}</strong><span>${escape(row.category)}</span></div>
        <div class="raid-availability">
          <strong class="${row.live ? 'remote-live' : 'muted'}">${row.live ? `${row.viewers.toLocaleString('en-US')} viewers` : 'Offline'}</strong>
          <span>${row.accept_raids ? remoteMode(row) : 'Raids closed'}</span>
        </div>
        ${row.live && row.accept_raids ? button(row.id === ui.raidTarget ? 'Selected' : 'Select', `raid-select-${row.id}`, 'raid-target',
          {cls: row.id === ui.raidTarget ? 'primary' : 'secondary', value: row.id, attributes: `aria-pressed="${row.id === ui.raidTarget}"`}) : ''}
      </div>`).join('') || '<p class="empty-note">No channels match that search.</p>'}
    </div>
    ${target && (!eligible || target.chat_mode !== 'open') ? `<div class="raid-warning">
      ${icon('info', 23)}${eligible ? `${escape(target.name)} has ${remoteMode(target).toLowerCase()}.`
        : `${escape(target.name)} is no longer available.`}
    </div>` : ''}
    <div class="dialog-footer">
      ${button('Cancel', 'raid-browser-cancel', 'close-dialog', {cls: 'secondary'})}
      ${eligible ? button('Start Raid', 'raid-start', 'command', {cls: 'primary',
        value: {operation: 'start_raid', channel: target.id}}) : '<span class="disabled-label">Start Raid</span>'}
    </div>
  </div>`;
}

function recentRaids(w) {
  const rows = Object.values(w.raids).filter(row => row.direction === 'incoming').reverse();
  return `<div class="raid-history scroll-surface">
    <div class="raid-history-head"><span>Channel</span><span>Time</span><span>Viewers</span><span>Status</span></div>
    ${rows.length ? rows.map(row => `<div class="raid-history-row" data-key="${row.id}">
      <strong>${escape(w.channels[row.channel].name)}</strong><span>${datetime(row.at, true)} · ${datetime(row.at)}</span>
      <span class="raid-count">${row.viewers.toLocaleString('en-US')}</span>
      <span>${row.status === 'settled' ? `${row.remaining.toLocaleString('en-US')} stayed`
        : row.status === 'blocked' ? 'Blocked' : 'Arrived'}${row.reason ? `<small>${escape(row.reason)}</small>` : ''}</span>
    </div>`).join('') : '<p class="empty-note">No recent raids.</p>'}
  </div>`;
}

function dockBody(w, which, ui) {
  if (which === 'session') {
    return `<div class="dock-preview"><p>Uptime <strong data-clock="uptime"></strong></p>
      <p>Viewers <strong>${w.channels[w.home].viewers}</strong></p><p>Video Quality <strong>720p</strong></p></div>`;
  }
  if (which === 'mods') {
    return `<div class="dock-preview">${Object.values(w.users).filter(row => row.role === 'moderator' && row.present)
      .map(row => `<p>${icon('sword')} <strong>${escape(row.name)}</strong></p>`).join('')}</div>`;
  }
  if (which === 'activity') return `<div class="dock-preview">${activity(w)}</div>`;
  if (which === 'actions') return actionList(w, ui, true);
  return '';
}

export function overlay(w, ui) {
  if (!ui.dialog) return '';
  const name = ui.dialog;
  let content = '';
  if (name === 'raid-browser') content = raidBrowser(w, ui);
  if (name === 'recent-raids') content = recentRaids(w);
  if (name === 'terms') content = termBody(w, ui.termScope, false);
  if (name === 'dock') content = dockBody(w, ui.dockWidget, ui);
  if (name === 'appearance') {
    content = `<div class="dock-preview">
      ${toggle('Large Chat Text', 'large-chat-text', ui.largeChat, 'preference', 'largeChat')}
      ${toggle('Dark Theme', 'chat-theme', !ui.light, 'preference', 'light')}
    </div>`;
  }
  const title = {appearance: 'Chat Appearance', 'raid-browser': 'Raid Channel', 'recent-raids': 'Review Recent Raids',
    terms: ui.termScope === 'blocked' ? 'Blocked Terms' : 'Permitted Terms',
    dock: Object.fromEntries(WIDGETS)[ui.dockWidget]}[name];
  return `<div id="modal-backdrop" class="modal-backdrop" data-action="backdrop">
    <section id="dialog-${name}" class="dialog ${name}" role="dialog" aria-modal="true" aria-labelledby="dialog-title">
      <header class="dialog-head"><h2 id="dialog-title">${escape(title)}</h2>
        ${glyph('close', 'dialog-close', 'close-dialog', 'Close')}
      </header>
      ${content}
      ${ui.dialogError ? `<div class="dialog-error" role="status">${escape(ui.dialogError)}</div>` : ''}
    </section>
  </div>`;
}

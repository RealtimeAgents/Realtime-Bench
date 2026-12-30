import {icon} from './icons.js';
import {avatar, button, datetime, duration, escape, glyph, toggle} from './view.js';

export const FOLLOWERS = [
  [0, '0 minutes (Any followers)'], [600, '10 minutes (Most used)'], [1800, '30 minutes'],
  [3600, '1 hour'], [86400, '1 day'], [604800, '1 week'], [2592000, '1 month'], [7776000, '3 months'],
  [-1, 'OFF (Remove followers-only restriction)'],
];
export const SLOW = [
  [3, '3 seconds'], [5, '5 seconds'], [10, '10 seconds'], [20, '20 seconds'], [30, '30 seconds (default)'],
  [60, '60 seconds'], [120, '120 seconds'], [0, 'OFF (Turn off slow mode)'],
];
export const EMOTES = {wave: '✋', clap: '♪', heart: '♥', hype: '✦', gg: '✓', spark: '✧'};
const STATS = [
  ['messages', 'Messages'], ['timeouts', 'Timeouts'], ['bans', 'Bans'], ['comments', 'Mod Comments'],
];

const permitted = person => !['moderator', 'broadcaster'].includes(person.role);

export function emoteText(text) {
  return escape(text).replace(/:(wave|clap|heart|hype|gg|spark):/g,
    (_, token) => `<span class="emote" title="${token}">${EMOTES[token]}</span>`);
}

function badge(user) {
  if (user.role === 'broadcaster') return `<span class="role channel-badge" title="Broadcaster">${icon('video', 17)}</span>`;
  if (user.role === 'moderator') return `<span class="role mod-badge" title="Moderator">${icon('sword', 17)}</span>`;
  if (user.role === 'vip') return `<span class="role vip-badge" title="VIP">${icon('diamond', 16)}</span>`;
  if (user.sub_tier) return `<span class="role sub-badge" title="Subscriber">${icon('star', 17)}</span>`;
  return '';
}

function moderationIcons(row, user, ui) {
  if (!ui.icons || ui.page === 'mod' || ui.over) return '';
  const canTarget = permitted(user) && user.banned_at === null;
  return `<div class="line-actions">
    ${canTarget ? glyph('ban', `ban-${row.id}`, 'command', `Ban ${user.name}`, {operation: 'ban', user: user.id}) : ''}
    ${canTarget ? glyph('clock', `timeout-${row.id}`, 'command', `Timeout ${user.name}`,
      {operation: 'timeout', user: user.id, seconds: 600, reason: ''}) : ''}
    ${glyph('trash', `delete-${row.id}`, 'command', 'Delete Message', {operation: 'delete_message', message: row.id})}
  </div>`;
}

function chatLine(w, row, ui) {
  const id = row.id;
  if (row.system) {
    const raid = row.raid ? w.raids[row.raid] : null;
    return `<div class="system-message ${row.system === 'raid-in' ? 'raid-notice' : ''}" data-key="${id}">
      ${row.system === 'raid-in' ? icon('spark', 25) : row.system === 'mode' ? icon('gear', 20) : ''}
      <span>${escape(row.text)}</span>
      ${raid?.status === 'settled' && row.system === 'raid-in' ? `<small>${raid.remaining} viewers stayed</small>` : ''}
    </div>`;
  }
  const user = w.users[row.user];
  if (!user) return '';
  if (row.status === 'deleted') {
    return `<div class="deleted-line" data-key="${id}">
      ${ui.showActions ? '<div>1 message was deleted by a moderator.</div>' : ''}
      <div>${ui.detailed ? `${escape(w.users[row.removed_by]?.name || 'A moderator')} deleted ${escape(user.name)}'s message:`
        : '&lt;message deleted&gt;'}</div>
      ${ui.revealed.has(id) ? `<div class="revealed">${emoteText(row.text)}</div>` :
        button('<click to show>', `reveal-${id}`, 'reveal', {value: id, cls: 'text-button reveal'})}
    </div>`;
  }
  if (row.status === 'held') {
    return `<div class="held-line" data-key="${id}">
      ${icon('shield', 21)} <strong>${escape(user.name)}</strong>
      <span>Message held by AutoMod</span><div>${emoteText(row.text)}</div>
    </div>`;
  }
  const actions = moderationIcons(row, user, ui);
  const label = ui.over
    ? `<span class="author-static">${escape(user.name)}</span>`
    : button(user.name, `message-user-${id}`, 'select-user', {value: user.id, cls: 'author'});
  return `<div class="chat-line ${actions ? 'with-actions' : ''}" data-key="${id}">
    ${actions}
    <div class="chat-copy">
      <span class="chat-byline ${escape(user.color)}">
        ${ui.timestamps ? `<time>${datetime(row.at)}</time>` : ''}
        ${badge(user)}${label}
      </span><span class="chat-colon">:</span>
      <span class="chat-text">${emoteText(row.text)}</span>
    </div>
  </div>`;
}

export function shieldStrip(w, ui) {
  if (!w.shield.active) return '';
  return `<div class="shield-strip">
    <div class="only-mods">${icon('viewer', 18)} Only visible to Moderators</div>
    ${button('Shield Mode is On', 'shield-banner', 'shield-banner', {glyph: 'shield', cls: 'shield-status',
      attributes: `aria-expanded="${ui.shieldMenu}"`})}
    ${ui.shieldMenu ? `<div class="shield-flyout">
      ${button('Open', 'open-shield-settings', 'navigate', {value: 'shield', cls: 'primary'})}
      ${button('Turn Off', 'shield-turn-off', 'command', {cls: 'secondary',
        value: {operation: 'set_shield', active: false}})}
    </div>` : ''}
  </div>`;
}

export function composer(w, ui) {
  const modes = w.effective;
  const verification = modes.verification;
  const verifiedMode = verification.email.mode !== 'off' || verification.phone.mode !== 'off';
  const viewerBanner = modes.emotes ? 'Emote Only Chat' : verifiedMode ? 'Verified Accounts Only Chat' : '';
  const person = w.users[w.operator];
  return `<div id="composer" class="composer">
    ${shieldStrip(w, ui)}
    ${viewerBanner ? `<div class="mode-banner">${icon('info', 21)} ${viewerBanner}</div>` : ''}
    ${ui.chatError ? `<div class="chat-error" role="status">${escape(ui.chatError)}</div>` : ''}
    <form id="chat-form" class="chat-form" autocomplete="off">
      <div class="chat-input-row">
        <span class="compose-badge">${badge(person)}</span>
        <input id="chat-message" type="text" placeholder="Send a message" aria-label="Send a message" maxlength="500">
        ${glyph('emote', 'chat-emotes', 'emotes', 'Emotes')}
      </div>
      ${ui.emotes ? `<div class="emote-popover">
        ${Object.entries(EMOTES).map(([key, symbol]) => button(symbol, `emote-${key}`, 'insert-emote', {value: key, title: key})).join('')}
      </div>` : ''}
      <div class="chat-toolbar">
        <span class="chat-identity">${avatar(person, 'tiny')} <span aria-hidden="true">∞</span></span>
        <div class="chat-buttons">
          ${glyph('shield', 'shield-button', w.shield.active ? 'shield-banner' : 'command', 'Shield Mode',
            w.shield.active ? undefined : {operation: 'set_shield', active: true}, w.shield.active ? 'active-tool' : '')}
          ${ui.page !== 'mod' ? glyph('sword', 'mod-view-button', 'navigate', 'Mod View', 'mod') : ''}
          ${glyph('gear', 'chat-settings-button', 'chat-settings', 'Chat Settings')}
          <button id="chat-submit" type="submit" class="primary">Chat</button>
        </div>
      </div>
    </form>
  </div>`;
}

export function channelModeRows(w, source) {
  const m = w.effective;
  const prefix = source === 'actions' ? 'action' : 'mode';
  const followers = m.followers < 0 ? 'OFF' : m.followers === 0 ? 'Any followers' : duration(m.followers);
  const slow = m.slow ? duration(m.slow) : 'OFF';
  const subs = toggle('Subscribers-Only Chat', `${prefix}-subscribers`, m.subscribers, 'mode-choice',
    {field: 'subscribers', value: !m.subscribers, source});
  const emotes = toggle('Emotes-Only Chat', `${prefix}-emotes`, m.emotes, 'mode-choice',
    {field: 'emotes', value: !m.emotes, source});
  return `${source === 'actions' ? subs + emotes : emotes + subs}
    ${valueRow('Followers-Only Chat', followers, `${prefix}-followers`, 'open-mode', {field: 'followers', source})}
    ${valueRow('Slow Mode', slow, `${prefix}-slow`, 'open-mode', {field: 'slow', source})}`;
}

export function valueRow(label, value, id, action, args, end = 'next') {
  const encoded = args === undefined ? '' : ` data-value="${escape(JSON.stringify(args))}"`;
  return `<button type="button" class="value-row" id="${id}" data-action="${action}"${encoded}>
      <span>${escape(label)}</span><span class="row-value">${escape(value || '')}${icon(end, 19)}</span>
    </button>`;
}

export function radioOptions(options, selected, prefix, action, payload = value => value) {
  return options.map(([value, label]) => toggle(label, `${prefix}-${value}`, selected === value, action, payload(value), 'radio')).join('');
}

export function modeChooser(w, ui, source) {
  const field = ui.modeField;
  const followers = field === 'followers';
  return `<section id="mode-chooser" class="chat-menu chooser">
    <header class="panel-title">
      ${source === 'chat' ? glyph('back', 'mode-back', 'mode-back', 'Back to Chat Settings') : ''}
      <h3>${source === 'chat' ? 'Chat Settings' : followers ? 'Followers-Only Chat' : 'Slow Mode'}</h3>
      ${glyph('close', 'mode-close', 'mode-close', 'Close')}
    </header>
    <div class="menu-body" role="radiogroup" aria-label="${followers ? 'Minimum follow time' : 'Slow mode wait'}">
      <p class="menu-intro">${followers ? 'Followers can chat if they have followed for at least' :
        'Require users to wait between sending messages. Subscribers can be exempted via Partner/Affiliate settings.'}</p>
      ${radioOptions(followers ? FOLLOWERS : SLOW, w.effective[field], 'choose-mode', 'mode-choice',
        value => ({field, value, source}))}
    </div>
  </section>`;
}

function nonModPreferences(w, ui) {
  return `<div class="menu-section">
    <div class="section-label">IDENTITY</div>
    <div class="read-row"><span>${badge(w.users[w.operator])} ${escape(w.users[w.operator].name)}</span></div>
  </div>
  <div class="menu-section">
    <div class="section-label">MY PREFERENCES</div>
    <div class="read-row"><span>Chat Filters</span><span class="muted">Off</span></div>
    ${valueRow('Pause Chat', ui.paused ? 'Paused' : 'Scroll Only', 'pause-chat', 'preference', 'paused')}
    ${valueRow('Chat Appearance', '', 'chat-appearance', 'appearance')}
    ${valueRow('Hide Chat', '', 'hide-chat', 'collapse-chat')}
  </div>`;
}

function preferences(w, ui) {
  return `<div class="menu-section preferences">
    <div class="section-label">MY PREFERENCES</div>
    ${toggle('Show Mod Icons', 'show-mod-icons', ui.icons, 'preference', 'icons')}
    ${toggle('Show Moderation Actions', 'show-moderation-actions', ui.showActions, 'preference', 'showActions')}
    ${toggle('Show Messages Caught by AutoMod', 'show-automod', ui.showHeld, 'preference', 'showHeld')}
    ${toggle('Show Timestamp', 'show-timestamp', ui.timestamps, 'preference', 'timestamps')}
    ${valueRow('Deleted Messages', ui.detailed ? 'Detailed' : 'Brief', 'deleted-messages', 'preference', 'detailed')}
  </div>
  <div class="menu-section">
    <div class="section-label">CHANNEL MODES</div>
    ${channelModeRows(w, 'chat')}
  </div>
  <div class="menu-section">
    <div class="section-label">TASKS</div>
    ${valueRow('Review Recent Raids', '', 'chat-recent-raids', 'recent-raids')}
    ${valueRow('Manage Moderation Settings', '', 'manage-moderation', 'navigate', 'moderation', 'arrow')}
    ${button('Clear Chat', 'clear-chat', 'clear-chat', {cls: 'danger-text menu-button'})}
  </div>`;
}

export function chatSettings(w, ui) {
  if (ui.modeField && ui.modeSource === 'chat') return modeChooser(w, ui, 'chat');
  return `<section id="chat-settings" class="chat-menu">
    <header class="panel-title"><h3>Chat Settings</h3>${glyph('close', 'chat-settings-close', 'chat-settings', 'Close')}</header>
    <div class="menu-body">${ui.modPrefs ? preferences(w, ui) : nonModPreferences(w, ui)}</div>
    <footer class="menu-footer">
      ${button(ui.modPrefs ? 'Switch to Non-Mod Settings' : 'Switch to Mod Settings', 'switch-mod-settings', 'switch-prefs',
        {glyph: 'people', cls: 'text-button'})}
    </footer>
  </section>`;
}

function detailMeta(user, full) {
  return `<div class="user-meta">
    <span>${icon('calendar', 19)} Account Created ${datetime(user.created_at, true)}</span>
    ${full ? `<span>${icon('heart', 19)} ${user.follow_at === null ? 'Not following' : `Following Since ${datetime(user.follow_at, true)}`}</span>
      <span>${icon('star', 19)} ${user.sub_tier ? `Tier ${user.sub_tier} · Subscribed since ${datetime(user.sub_since, true)}` : 'Not subscribed'}</span>` : ''}
  </div>`;
}

function detailList(w, user, ui) {
  const active = ui.userTab;
  if (active === 'messages') {
    const ids = [...new Set([...w.history_ids, ...w.chat_ids, ...w.held_ids])].reverse()
      .filter(id => w.messages[id]?.user === user.id);
    if (!ids.length) return '<p class="empty-note">No recent messages.</p>';
    return ids.map(id => {
      const row = w.messages[id];
      return `<div class="user-history-row" data-key="user-${id}"><time>${datetime(row.at)}</time>
        <span class="${escape(user.color)} user-history-name">${escape(user.name)}</span>
        <span>${emoteText(row.text)}</span>
        ${['deleted', 'denied', 'held'].includes(row.status) ? `<small>${escape(row.status)}</small>` : ''}
      </div>`;
    }).join('');
  }
  if (active === 'comments') {
    const rows = w.comments.filter(row => row.user === user.id).reverse();
    if (!rows.length) return '<p class="empty-note">No moderator comments.</p>';
    return rows.map(row => `<article class="comment-row" data-key="${row.id}">
      ${icon('chat', 20)}<div><p>${escape(row.text)}</p>
      <small>${escape(w.users[row.actor]?.name)} · ${datetime(row.at, true)} at ${datetime(row.at)}</small></div>
    </article>`).join('');
  }
  const rows = w.actions.filter(row => row.user === user.id &&
    (active === 'bans' ? ['ban', 'unban'].includes(row.kind) : ['timeout', 'untimeout'].includes(row.kind))).reverse();
  if (!rows.length) return `<p class="empty-note">No recent ${active}.</p>`;
  return rows.map(row => `<article class="user-history-row" data-key="${row.id}">
    <time>${datetime(row.at, true)}</time>
    <strong>${row.kind === 'ban' ? 'Banned' : row.kind === 'unban' ? 'Unbanned' :
      row.kind === 'untimeout' ? 'Timeout ended' : `Timed out for ${duration(row.duration)}`}</strong>
    <span>${escape(w.users[row.actor]?.name)}${row.text ? ` · ${escape(row.text)}` : ''}</span>
  </article>`).join('');
}

function detailActions(user, full) {
  if (!permitted(user) || user.banned_at !== null) return '';
  const command = user.timeout_until === null || !full
    ? {operation: 'timeout', user: user.id, seconds: 600, reason: ''}
    : {operation: 'cancel_timeout', user: user.id};
  const ban = glyph('ban', 'user-ban', 'command', `Ban ${user.name}`, {operation: 'ban', user: user.id});
  const timeout = glyph('clock', 'user-timeout', 'command', user.timeout_until && full ? 'Remove timeout' : `Timeout ${user.name}`, command);
  return `<div class="user-actions">${full ? timeout + ban : ban + timeout}</div>`;
}

function timeoutLengths(user) {
  if (!permitted(user) || user.banned_at !== null) return '';
  return `<div class="timeout-length">
    <div class="timeout-presets"><span>Timeout:</span>
      ${[[10, '10s'], [60, '1m'], [600, '10m'], [1800, '30m']].map(([seconds, label]) =>
        button(label, `user-timeout-${seconds}`, 'command', {value: {operation: 'timeout', user: user.id, seconds, reason: ''}})).join('')}
    </div>
    <form id="timeout-form" class="inline-form">
      ${glyph('close', 'custom-timeout-clear', 'clear-timeout-field', 'Clear custom duration')}
      <input id="custom-timeout" inputmode="numeric" autocomplete="off" placeholder="Set custom length of timeout" aria-label="Timeout duration in seconds" maxlength="7">
      <button id="custom-timeout-submit" type="submit" class="icon-button" aria-label="Apply timeout">${icon('clock')}</button>
    </form>
  </div>`;
}

export function userDetails(w, ui, full = false) {
  const user = w.users[ui.selectedUser];
  if (!user) return '';
  const totals = w.totals.per_user[user.id] || {};
  const status = user.banned_at !== null ? 'Banned' : user.timeout_until !== null ? 'Timed out' : '';
  return `<section id="user-details" class="user-details ${full ? 'mod-detail' : 'user-card'}">
    <header class="user-head">
      ${avatar(user)}
      <div><h3 class="${escape(user.color)}">${escape(user.name)}</h3>${detailMeta(user, full)}</div>
      ${glyph('close', 'user-details-close', 'close-user', 'Close user details')}
    </header>
    ${status ? `<div class="user-status">${status}${user.timeout_until ? ` · until ${datetime(user.timeout_until)}` : ''}</div>` : ''}
    ${full ? '' : detailActions(user, full)}
    <div class="user-tabs" role="tablist" aria-label="Channel history">
      ${STATS.map(([name, label]) => `<button type="button" role="tab" aria-selected="${ui.userTab === name}"
        id="user-tab-${name}" data-action="user-tab" data-value="&quot;${name}&quot;">
        <strong>${totals[name] ?? 0}</strong><span>${!full && name === 'bans' ? 'Ban' : label}</span>
      </button>`).join('')}
    </div>
    <div id="user-history" class="user-history">${detailList(w, user, ui)}</div>
    ${ui.userTab === 'comments' ? `<form id="mod-comment-form" class="inline-form">
      <input id="mod-comment-text" aria-label="Moderator comment" placeholder="Comment on ${escape(user.name)}" maxlength="300">
      <button id="mod-comment-add" type="submit" class="primary">Add</button>
    </form>` : ''}
    ${full ? detailActions(user, full) : ''}
    ${full && ui.actionsCollapsed ? timeoutLengths(user) : ''}
  </section>`;
}

function pagination(index, count, key) {
  return `<div class="pagination">
    ${index > 0 ? glyph('back', `${key}-previous`, 'paginate', 'Previous page', {key, index: index - 1}) : '<span></span>'}
    <span>${Math.min(index + 1, count)} / ${Math.max(1, count)}</span>
    ${index + 1 < count ? glyph('next', `${key}-next`, 'paginate', 'Next page', {key, index: index + 1}) : '<span></span>'}
  </div>`;
}

export function userRoster(w, ui) {
  const filter = ui.userFilter.trim().toLowerCase();
  const active = Object.values(w.users).filter(person => person.present || person.role === 'broadcaster');
  const roles = ['broadcaster', 'moderator', 'vip', 'viewer'];
  const sorted = active.filter(person => person.name.toLowerCase().includes(filter)).sort((a, b) => {
    if (ui.userSort === 'account') return a.created_at - b.created_at || a.name.localeCompare(b.name);
    return roles.indexOf(a.role) - roles.indexOf(b.role) || a.name.localeCompare(b.name);
  });
  const size = ui.actionsCollapsed || ui.page !== 'mod' ? 9 : 5;
  const count = Math.ceil(sorted.length / size);
  const index = Math.max(0, Math.min(ui.pages.roster || 0, count - 1));
  const visible = sorted.slice(index * size, index * size + size);
  let lastRole;
  return `<div id="user-roster" class="user-roster">
    <div class="inline-form roster-search">
      <input id="user-filter" placeholder="Filter" aria-label="Filter users" value="${escape(ui.userFilter)}">
      ${glyph('sort', 'user-sort', 'user-sort', ui.userSort === 'account' ? 'Sort by role and name' : 'Sort by account age')}
      ${glyph('refresh', 'users-refresh', 'refresh-roster', 'Refresh users')}
    </div>
    <div class="roster-count">${sorted.length} of ${w.totals.present} in chat</div>
    <div class="roster-list">
      ${visible.map(person => {
        const label = {broadcaster: 'Broadcaster', moderator: 'Moderators', vip: 'VIPs', viewer: 'Users'};
        const changed = ui.userSort !== 'account' && lastRole !== person.role;
        lastRole = person.role;
        return `${changed ? `<div class="section-label">${label[person.role]}</div>` : ''}
          ${button(person.name, `roster-${person.id}`, 'select-user', {value: person.id,
            cls: `roster-name ${person.color}`})}`;
      }).join('') || '<p class="empty-note">No users match your filter.</p>'}
    </div>
    ${count > 1 ? pagination(index, count, 'roster') : ''}
  </div>`;
}

export function chatPanel(w, ui, heading) {
  if (ui.chatCollapsed) {
    return `<aside id="chat-panel" class="chat-panel collapsed-chat">
      ${glyph('collapse', 'chat-collapse', 'collapse-chat', 'Expand chat')}
    </aside>`;
  }
  const held = ui.showHeld && ui.page !== 'mod' ? w.held_ids : [];
  const displayedHeld = held.filter(id => w.mod_cleared_at === null || w.messages[id].at > w.mod_cleared_at);
  const rows = [...w.chat_ids, ...displayedHeld].map(id => w.messages[id]).filter(Boolean);
  const showingMenu = ui.chatMenu || ui.selectedUser && ui.page !== 'mod' || ui.chatRoster;
  return `<aside id="chat-panel" class="chat-panel ${ui.icons && ui.page !== 'mod' ? 'moderator-lines' : ''}">
    <div class="chat-heading">
      ${ui.page !== 'mod' ? glyph('collapse', 'chat-collapse', 'collapse-chat', 'Collapse chat') : ''}
      <h2>${heading === 'LIVE CHAT' && w.channels[w.home].live ? '<span class="live-label small">LIVE</span> CHAT' : heading}</h2>
      ${glyph('people', 'chat-users', 'chat-roster', 'Users in Chat')}
    </div>
    <div class="chat-middle">
      <div id="chat-scroll" class="chat-scroll" role="log" aria-label="Chat messages" ${showingMenu ? 'inert' : ''}>
        <p class="chat-welcome">Welcome to the chat room!</p>
        ${rows.map(row => chatLine(w, row, ui)).join('')}
      </div>
      ${ui.chatMenu ? chatSettings(w, ui) : ''}
      ${ui.selectedUser && ui.page !== 'mod' ? userDetails(w, ui) : ''}
      ${ui.chatRoster && ui.page !== 'mod' ? `<section id="chat-roster" class="chat-menu">
        <header class="panel-title"><h3>Users in Chat</h3>${glyph('close', 'chat-users-close', 'chat-roster', 'Close')}</header>
        ${userRoster(w, ui)}
      </section>` : ''}
    </div>
    ${composer(w, ui)}
  </aside>`;
}

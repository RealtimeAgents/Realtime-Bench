import {icon} from './icons.js';
import {button, datetime, duration, escape, glyph, toggle} from './view.js';
import {chatPanel, FOLLOWERS, radioOptions, SLOW, valueRow} from './chat.js';

const AGES = [3600, 86400, 172800, 259200, 604800, 1209600, 2592000, 7776000, 15552000];
const FOLLOW_AGES = [600, 1800, 3600, 21600, 86400, 259200, 604800, 2592000, 7776000];
const FOLLOW_VALUES = FOLLOWERS.slice(0, -1).map(([value]) => [value, value === 0 ? 'Any followers' : duration(value)]);
const SLOW_VALUES = SLOW.slice(0, -1);
const DELAYS = [[0, 'Off'], [2, '2 seconds'], [4, '4 seconds'], [6, '6 seconds']];
const LEVELS = [[0, 'Level 0: No Moderation'], [1, 'Level 1: A Little Moderation'],
  [2, 'Level 2: Some Moderation'], [3, 'Level 3: More Moderation'], [4, 'Level 4: Most Moderation']];
const POLICY = [
  ['all', 'Allow all raids'], ['connections', 'Only allow raids from friends, teammates, and followed channels'],
  ['none', 'Block all raids'],
];

function dropdown(ui, id, options, selected, makeCommand, accessibleLabel) {
  const open = ui.dropdown === id;
  const label = options.find(([value]) => value === selected)?.[1] ?? (typeof selected === 'number' ? duration(selected) : 'Off');
  return `<div class="dropdown">
    ${valueRow(label, '', `drop-${id}`, 'dropdown', id, open ? 'up' : 'down')}
    ${open ? `<div id="options-${id}" class="option-menu" role="group" aria-label="${escape(accessibleLabel)}">
      ${options.map(([value, text]) => button(text, `pick-${id}-${value}`, 'drop-choice', {
        cls: 'option', value: makeCommand(value), attributes: `aria-pressed="${selected === value}"`
      })).join('')}
    </div>` : ''}
  </div>`;
}

function infoRow(label, help, content) {
  return `<div class="setting-row">
    <strong>${escape(label)}</strong>
    <div>${content}${help ? `<p class="setting-help">${escape(help)}</p>` : ''}</div>
  </div>`;
}

function staticRow(label, value = '') {
  return `<div class="setting-row muted"><strong>${escape(label)}</strong><span>${escape(value)}</span></div>`;
}

function termsRows(w) {
  return `${valueRow('Blocked terms and phrases', String(w.settings.blocked_terms.length), 'moderation-blocked-terms', 'terms', 'blocked')}
    <p>Messages containing these terms or phrases will be blocked from chat.</p>
    ${valueRow('Permitted terms and phrases', String(w.settings.permitted_terms.length), 'moderation-permitted-terms', 'terms', 'permitted')}
    <p>Messages containing these terms, and no other blocked terms, will not be caught by AutoMod.</p>`;
}

function verificationCommand(scope, field, value) {
  return {operation: 'set_verification', scope, field, value};
}

function verificationSection(ui, id, data, scope) {
  const phone = id === 'phone';
  const type = phone ? 'phone number' : 'email';
  const command = (field, value) => verificationCommand(scope, `${id}.${field}`, value);
  const options = [['all', `All chatters must have a verified ${type}`], ['some', `Some chatters must have a verified ${type}`],
    ['off', `${phone ? 'Phone number' : 'Email'} verification is off`]];
  const modeRadio = ([mode, label]) => toggle(label, `verify-${scope}-${id}-${mode}`, data.mode === mode, 'command',
    command('mode', mode), 'radio');
  return `<section class="verify-box">
    <h3>${id.toUpperCase()} VERIFICATION ${icon('help', 18)}</h3>
    ${modeRadio(options[0])}${modeRadio(options[1])}
    <div class="verify-dependencies ${data.mode === 'some' ? '' : 'verify-preview'}">
      ${data.mode === 'some' ? toggle(`First-time chatters in my channel must have a verified ${type}`,
        `verify-${scope}-${id}-first`, data.first, 'command', command('first', !data.first), 'checkbox')
        : `<p>${icon('check', 18)} First-time chatters in my channel must have a verified ${type}</p>`}
      ${[['age', AGES, 'have accounts older than', 604800], ['follow', FOLLOW_AGES, 'have followed for more than', phone ? 600 : 86400]].map(
        ([field, values, label, initial]) => `<div class="verify-detail">
          ${data.mode === 'some'
            ? toggle(`Chatters without a verified ${type} must ${label}`, `verify-${scope}-${id}-${field}`,
              data[field] !== null, 'command', command(field, data[field] === null ? initial : null), 'checkbox')
            : `<p>Chatters without a verified ${type} must ${label}</p>`}
          ${data.mode === 'some' && data[field] !== null
            ? dropdown(ui, `${scope}-${id}-${field}`, values.map(v => [v, duration(v)]), data[field],
              value => command(field, value), label)
            : `<span class="inactive-value">${duration(initial)}</span>`}
        </div>`
      ).join('')}
    </div>
    ${modeRadio(options[2])}
  </section>`;
}

const VERIFY_DEFAULT = {
  email: {mode: 'off', first: true, age: null, follow: null},
  phone: {mode: 'off', first: true, age: null, follow: null},
  exemptions: {subscribers: false, vips: false, moderators: false},
};

export function verification(w, ui, scope) {
  const config = (scope === 'shield' ? w.shield.preset.verification : w.settings.verification) ?? VERIFY_DEFAULT;
  const rating = ['phone', 'email'].filter(key => config[key].mode !== 'off').length;
  return `<div class="verification-body" id="verification-${scope}">
    <div class="verification-rating"><strong>Your Overall Safety Rating</strong>
      <div class="safety-meter" data-rating="${rating}" aria-label="${rating} of 2 verification methods enabled">
        ${icon('shield', 23)}<i></i><i></i><i></i>
      </div>
    </div>
    ${verificationSection(ui, 'email', config.email, scope)}${verificationSection(ui, 'phone', config.phone, scope)}
    <div class="verify-exemptions">
      <h3>Verification Exemptions <span>(Will not be required to verify)</span></h3>
      <div>${[['subscribers', 'Subscribers'], ['vips', 'VIPs'], ['moderators', 'Moderators']].map(([key, label]) =>
        toggle(label, `verify-${scope}-exempt-${key}`, config.exemptions[key], 'command',
          verificationCommand(scope, `exemptions.${key}`, !config.exemptions[key]), 'checkbox')).join('')}</div>
    </div>
    ${button('Set All to Rushvale minimum recommendation', `verify-${scope}-minimum`, 'command', {
      value: {operation: 'verification_minimum', scope}, cls: 'secondary minimum-button'
    })}
  </div>`;
}

export function moderation(w, ui) {
  const settings = w.settings;
  const mode = (field, value) => ({operation: 'set_mode', field, value});
  if (ui.verificationOpen) {
    return `<div id="moderation-verify" class="dashboard-settings scroll-surface">
      <div class="section-head">
        ${glyph('back', 'verification-back', 'verification-page', 'Back to Moderation')}
        <h1>Chat Verification</h1>
      </div>
      ${verification(w, ui, 'normal')}
    </div>`;
  }
  return `<div id="moderation-settings" class="dashboard-settings scroll-surface">
    <section class="setting-group">
      <h2>AutoMod Controls</h2>
      <div class="setting-box">
        ${infoRow('AutoMod Rulesets', 'Automatically hold risky messages for moderators to review.',
          dropdown(ui, 'automod', LEVELS, settings.automod, value => mode('automod', value), 'AutoMod level'))}
        <div class="term-links">${termsRows(w)}</div>
      </div>
    </section>
    <section class="setting-group">
      <h2>Chat Options</h2>
      <div class="setting-box">
        ${infoRow('Block Hyperlinks', "Your channel's chat will automatically delete posted URLs except for ones posted by you, moderators, admins, and VIPs.",
          toggle(settings.block_links ? 'On' : 'Off', 'block-hyperlinks', settings.block_links, 'command',
            mode('block_links', !settings.block_links), 'switch', 'aria-label="Block Hyperlinks"'))}
        ${infoRow('Non-Mod Chat Delay', 'Adds a short delay before non-mods see messages. Any message that is timed out or banned during the delay is removed from chat completely.',
          dropdown(ui, 'delay', DELAYS, settings.delay, value => mode('delay', value), 'Non-Mod Chat Delay'))}
      </div>
    </section>
    <section class="setting-group">
      <h2>Channel Privileges</h2>
      <div class="setting-box">
        ${infoRow('Followers-only mode', 'Chatters must follow you for the specified amount of time before they are allowed to post messages in your chat.',
          dropdown(ui, 'followers', [[-1, 'Off'], ...FOLLOW_VALUES], settings.followers, value => mode('followers', value), 'Followers-only mode'))}
        ${valueRow('Chat Verification', '', 'open-verification', 'verification-page')}
      </div>
    </section>
  </div>`;
}

export function streamSettings(w, ui) {
  const policy = ui.raidPolicy ?? w.settings.raid_policy;
  const owner = w.users[w.operator].role === 'broadcaster';
  return `<div id="stream-settings" class="dashboard-settings scroll-surface">
    <section class="setting-group">
      <h2>Clips</h2>
      <div class="setting-box">
        ${staticRow('Enable Clips', 'On')}
        ${staticRow('Exclude categories', 'No categories excluded')}
        ${staticRow('Followers-only', '1 Hour')}
        ${staticRow('Subscriber-only', 'Off')}
      </div>
    </section>
    <section class="setting-group">
      <h2>Permissions</h2>
      <div class="setting-box">
        ${staticRow('Channels you can manage as an editor')}
        ${staticRow('People who can stream to your channel')}
      </div>
    </section>
    <section class="setting-group">
      <h2>Raids</h2>
      <div class="setting-box raid-policy" id="raid-policy">
        <strong>Raid</strong>
        <div class="raid-policy-options">
          ${owner ? `<div role="radiogroup" aria-label="Incoming raids">
            ${radioOptions(POLICY, policy, 'raid-policy', 'raid-policy')}
          </div>
          ${button('Save', 'raid-policy-save', 'save-raid-policy', {cls: 'primary'})}`
          : `<p>${escape(POLICY.find(row => row[0] === policy)?.[1])}</p>`}
          ${ui.settingsNote ? `<span class="settings-note" role="status">${escape(ui.settingsNote)}</span>` : ''}
        </div>
      </div>
    </section>
    <section class="setting-group"><h2>Drops</h2></section>
  </div>`;
}

function presetRow(w, ui, field, label, options = null) {
  const value = w.shield.preset[field];
  const active = options ? value !== null : value;
  const set = v => ({operation: 'set_shield_preset', field, value: v});
  return `<div class="shield-setting">
    ${toggle(label, `preset-${field}`, active, 'command',
      set(options ? active ? null : (field === 'followers' ? 600 : field === 'delay' ? 6 : 30) : !value), 'checkbox')}
    ${options && active ? dropdown(ui, `shield-${field}`, options, value, set, label) : ''}
  </div>`;
}

function shieldSettings(w, ui) {
  const preset = w.shield.preset;
  const all = preset.no_first && preset.emotes && preset.subscribers && preset.followers !== null &&
    preset.slow !== null && preset.delay !== null && preset.clear;
  const some = preset.no_first || preset.emotes || preset.subscribers || preset.followers !== null ||
    preset.slow !== null || preset.delay !== null || preset.clear;
  const summary = preset.verification ? `Email: ${preset.verification.email.mode} · Phone: ${preset.verification.phone.mode}` : 'Off';
  return `<div class="shield-settings-box">
    <div class="shield-section-intro"><h2>Settings</h2><p>Will only be applied when Shield Mode is active.</p></div>
    ${valueRow('Channel Modes', '', 'shield-channel-modes', 'shield-section', 'channel', ui.shieldSections.channel ? 'up' : 'down')}
    ${ui.shieldSections.channel ? `<div class="shield-modes">
      ${toggle('Select All', 'preset-all', all, 'command', {operation: 'set_shield_preset', field: 'all', value: !all},
        'checkbox', some && !all ? 'data-mixed="true"' : '')}
      <div class="shield-children">
        ${presetRow(w, ui, 'no_first', 'No First-Time Chatters')}
        ${presetRow(w, ui, 'emotes', 'Emote-Only Chat')}
        ${presetRow(w, ui, 'subscribers', 'Sub-Only Chat')}
        ${presetRow(w, ui, 'followers', 'Followers-Only Chat', FOLLOW_VALUES)}
        ${presetRow(w, ui, 'slow', 'Slow Mode', SLOW_VALUES)}
        ${presetRow(w, ui, 'delay', 'Non-Mod Chat Delay', DELAYS.slice(1))}
      </div>
      <div class="clear-shield">${presetRow(w, ui, 'clear', 'Clear Chat from View for Non-Mods')}</div>
    </div>` : ''}
    ${valueRow('Chat Verification', summary, 'shield-verification', 'shield-section', 'verification', ui.shieldSections.verification ? 'up' : 'down')}
    ${ui.shieldSections.verification ? `<div class="shield-section-inner">
      ${toggle('Use Chat Verification in Shield Mode', 'preset-verification-enabled', preset.verification !== null,
        'command', {operation: 'set_shield_preset', field: 'verification', value: preset.verification === null}, 'checkbox')}
      ${verification(w, ui, 'shield')}
    </div>` : ''}
    ${valueRow('AutoMod', preset.automod === null ? 'Off' : `Level ${preset.automod}`, 'shield-automod', 'shield-section', 'automod',
      ui.shieldSections.automod ? 'up' : 'down')}
    ${ui.shieldSections.automod ? `<div class="shield-section-inner">
      ${dropdown(ui, 'shield-automod', [[null, 'Use regular AutoMod level'], ...LEVELS], preset.automod,
        value => ({operation: 'set_shield_preset', field: 'automod', value}), 'Shield AutoMod level')}
    </div>` : ''}
  </div>`;
}

export function shieldPage(w, ui, topbar) {
  const editor = w.users[w.shield.modified_by];
  return `<main id="shield-page" class="shield-page">
    ${topbar('Shield Mode')}
    <div class="shield-layout">
      <section class="shield-content scroll-surface">
        <div class="shield-header"><h1>Shield Mode</h1><p>Last Modified by <strong>${escape(editor?.name)}</strong></p></div>
        <div class="shield-master">
          ${toggle(w.shield.active ? 'Shield Mode is On' : 'Shield Mode is Off', 'shield-master', w.shield.active, 'command',
            {operation: 'set_shield', active: !w.shield.active})}
          <p>Quickly activate powerful safety settings to stop hateful and harassing messages from being spammed in your channel.</p>
        </div>
        ${w.shield.active && !ui.dismissShield ? `<div class="shield-welcome">
          ${icon('shield', 32)}
          <p><strong>Shield is up!</strong> Add harmful terms and phrases to instantly ban chatters who use them.</p>
          ${glyph('close', 'shield-dismiss-banner', 'dismiss-shield', 'Dismiss')}
        </div>` : ''}
        <nav class="shield-tabs" aria-label="Shield Mode">
          ${[['settings', 'Settings'], ['terms', 'Terms and Phrases'], ['review', 'Review']].map(([value, label]) =>
            button(label, `shield-tab-${value}`, 'shield-tab', {cls: ui.shieldTab === value ? 'active' : '', value})).join('')}
        </nav>
        ${ui.shieldTab === 'settings' ? shieldSettings(w, ui)
          : ui.shieldTab === 'terms' ? termBody(w, 'shield') : termReview(w)}
      </section>
      ${chatPanel(w, ui, 'LIVE CHAT')}
    </div>
  </main>`;
}

export function termBody(w, scope, showTitle = true) {
  const terms = scope === 'shield' ? w.shield.terms : w.settings[scope + '_terms'];
  const title = scope === 'shield' ? 'Terms and Phrases' : scope === 'blocked' ? 'Blocked Terms' : 'Permitted Terms';
  const details = {shield: 'Add terms to ban chatters who used them recently or use them while Shield Mode is on.',
    blocked: 'Messages containing these terms or phrases will be blocked from chat.',
    permitted: 'Messages containing these terms will bypass AutoMod unless a blocked term also appears.'};
  return `<section class="term-body">
    ${showTitle ? `<h2>${title}</h2>` : ''}<p>${details[scope]}</p>
    <form id="term-form" class="inline-form" data-scope="${scope}">
      <input id="term-value" placeholder="Enter a term or phrase" aria-label="Term or phrase" maxlength="80">
      <button id="term-add" type="submit" class="primary">Add</button>
    </form>
    <div class="term-list scroll-surface">${terms.length ? terms.map((term, index) => `<div class="term-row" data-key="term-${index}">
      <span>${escape(term)}</span>${glyph('trash', `remove-term-${index}`, 'command', `Remove ${term}`,
      {operation: 'change_term', scope, term, add: false})}</div>`).join('') : '<p class="empty-note">No terms added.</p>'}</div>
  </section>`;
}

function termReview(w) {
  return `<section class="term-body">
    <h2>Review</h2>
    ${w.term_bans.length ? w.term_bans.slice().reverse().map(row => `<div class="term-review-row">
      <div><strong>${escape(w.users[row.user]?.name)}</strong>
      <span>${escape(row.term)} · ${datetime(row.at, true)}</span></div>
      ${row.unbanned_at !== null ? '<span>Unbanned</span>' :
        button('Unban', `unban-${row.user}`, 'command', {cls: 'secondary',
          value: {operation: 'unban', user: row.user}})}
    </div>`).join('') : '<p class="empty-note">No chatters have been banned by Shield Mode terms.</p>'}
  </section>`;
}

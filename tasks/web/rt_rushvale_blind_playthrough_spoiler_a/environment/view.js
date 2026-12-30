import {icon} from './icons.js';

export const escape = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
})[char]);
export const asset = path => `/assets/${window.__taskBootstrap.v0}/${path}`;

export function button(label, id, action, options = {}) {
  const {glyph, cls = '', value, attributes = '', title = label} = options;
  const encoded = value === undefined ? '' : ` data-value="${escape(JSON.stringify(value))}"`;
  return `<button type="button" ${id ? `id="${escape(id)}"` : ''} class="${cls}" data-action="${action}"${encoded} ${attributes}
    ${glyph ? `aria-label="${escape(title)}" title="${escape(title)}"` : ''}>
      ${glyph ? icon(glyph) : ''}${escape(label)}</button>`;
}

export const glyph = (iconName, id, action, title, value, cls = '') =>
  button('', id, action, {glyph: iconName, title, value, cls: `icon-button ${cls}`});

export function toggle(label, id, active, action, value, type = 'switch', extra = '') {
  return `<button type="button" id="${id}" class="toggle-row" aria-checked="${!!active}" role="${type}"
    data-action="${action}" data-value="${escape(JSON.stringify(value))}" ${extra}>
    <span>${escape(label)}</span><i class="${type}" aria-hidden="true"></i>
  </button>`;
}

export function datetime(seconds, date = false) {
  if (seconds == null) return '—';
  const value = new Date(seconds * 1000);
  return date
    ? value.toLocaleDateString('en-US', {month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC'})
    : value.toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit', timeZone: 'UTC'});
}

export function duration(seconds) {
  if (seconds == null) return 'Off';
  if (seconds === 0) return '0 seconds';
  for (const [size, word] of [[2592000, 'month'], [604800, 'week'], [86400, 'day'], [3600, 'hour'], [60, 'minute']]) {
    if (seconds >= size && seconds % size === 0) return `${seconds / size} ${word}${seconds === size ? '' : 's'}`;
  }
  return `${seconds} second${seconds === 1 ? '' : 's'}`;
}

export function clockText(seconds) {
  if (seconds === null) return '—';
  const hours = Math.floor(seconds / 3600);
  const mins = Math.floor(seconds / 60) % 60;
  const secs = seconds % 60;
  const two = n => String(n).padStart(2, '0');
  return hours ? `${hours}:${two(mins)}:${two(secs)}` : `${two(mins)}:${two(secs)}`;
}

export function avatar(user, size = '') {
  return `<span class="avatar ${escape(user.color || 'mint')} ${size}" aria-hidden="true">${icon('person', 26)}</span>`;
}

export function video(channel, {small = false, id = channel.id, moving = true} = {}) {
  const fit = small ? 'thumbnail' : 'footage';
  const source = moving && channel.live ? `data-media="${channel.media}"` : '';
  if (!channel.live && !small) {
    return '<div class="footage offline"><span>OFFLINE</span></div>';
  }
  return `<video id="video-${id}" class="${fit}" ${source}
    poster="${asset(`media/${channel.media}.jpg`)}" preload="metadata" muted playsinline aria-label="${escape(channel.name)} stream"></video>`;
}

const media = new Map();
const sourceByVideo = new WeakMap();
const currentByVideo = new WeakMap();

function seek(element) {
  const elapsed = currentByVideo.get(element);
  if (!Number.isFinite(elapsed) || !Number.isFinite(element.duration) || element.duration <= 0) return;
  const count = Math.max(1, Math.round(element.duration * 30));
  const time = (Math.floor(elapsed * 30) % count) / 30;
  // Seek into the intended frame, away from its exact timestamp boundary.
  const target = Math.min(element.duration - 0.001, time + 0.003);
  if (Math.abs(element.currentTime - target) > 0.009) element.currentTime = target;
}

export function updateVideo(root, elapsed) {
  for (const element of root.querySelectorAll('video[data-media]')) {
    currentByVideo.set(element, elapsed);
    const key = element.dataset.media;
    if (sourceByVideo.get(element) === key) {
      seek(element);
      continue;
    }
    sourceByVideo.set(element, key);
    element.muted = true;
    element.addEventListener('loadedmetadata', () => seek(element), {once: true});
    if (!media.has(key)) {
      media.set(key, import(asset(`media/${key}.js`)).then(({default: encoded}) =>
        URL.createObjectURL(new Blob([Uint8Array.from(atob(encoded), ch => ch.charCodeAt(0))], {type: 'video/webm'}))
      ).catch(error => {
        media.delete(key);
        throw error;
      }));
    }
    media.get(key).then(url => {
      if (element.isConnected && element.dataset.media === key) element.src = url;
    }).catch(() => {
      sourceByVideo.delete(element);
    });
  }
}

// Keyed updates keep chat items, scrollers, forms and video elements stable across polls.
function key(node) {
  return node.nodeType === Node.ELEMENT_NODE ? node.id || node.dataset.key || '' : '';
}

function compatible(a, b) {
  return a && b && a.nodeType === b.nodeType && a.nodeName === b.nodeName && key(a) === key(b);
}

function sync(target, source) {
  if (target.nodeType === Node.TEXT_NODE) {
    if (target.data !== source.data) target.data = source.data;
    return;
  }
  if (target.nodeType !== Node.ELEMENT_NODE) return;
  for (const attr of [...target.attributes]) {
    if (!source.hasAttribute(attr.name) && !(target.tagName === 'VIDEO' && attr.name === 'src'))
      target.removeAttribute(attr.name);
  }
  for (const attr of source.attributes) {
    if (target.getAttribute(attr.name) !== attr.value) target.setAttribute(attr.name, attr.value);
  }
  if (target.matches('input, textarea, video')) return;
  patch(target, source);
}

function patch(target, source) {
  const existing = new Map([...target.children].filter(key).map(node => [key(node), node]));
  let cursor = target.firstChild;
  for (const node of source.childNodes) {
    const ident = key(node);
    let next = ident ? existing.get(ident) : cursor;
    if (!compatible(next, node)) next = node.cloneNode(true);
    else sync(next, node);
    if (next !== cursor) target.insertBefore(next, cursor);
    cursor = next.nextSibling;
  }
  while (cursor) {
    const old = cursor;
    cursor = old.nextSibling;
    old.remove();
  }
}

export function paintMarkup(container, html) {
  const template = document.createElement('template');
  template.innerHTML = html;
  patch(container, template.content);
}

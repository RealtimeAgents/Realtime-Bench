// The public views share the captured desktop scrollbar. The wheel and keyboard
// still scroll the document directly, and the gutter also supports clicks and dragging.
const gutter = document.getElementById('page-scrollbar');
const thumb = gutter.firstElementChild;
const page = document.documentElement;
const trackInset = 24;
const captures = {
  campground: {height: 44},
  availability: {height: 44, inset: 33},
  selection: {height: 44, inset: 46},
  seasons: {height: 265, inset: 173, scroll: 80},
  site: {height: 107},
  timed: {height: 290},
  ticket: {height: 119},
};
let capture;
let drag;

export function refreshScrollbar(view, focusedSelection) {
  capture = captures[view === 'availability' && focusedSelection ? 'selection' : view];
  page.classList.toggle('captured-scrollbar', Boolean(capture));
  gutter.hidden = !capture;
  paintScrollbar();
}

function dimensions() {
  const viewport = page.clientHeight;
  const maxScroll = Math.max(0, page.scrollHeight - viewport);
  const track = Math.max(0, viewport - 2 * trackInset);
  const height = Math.min(capture.height, track);
  const travel = track - height;
  const inset = Math.min(capture.inset || 0, travel / 2);
  const anchor = Math.min(capture.scroll || 0, maxScroll);
  return {viewport, maxScroll, height, travel, inset, anchor};
}

function paintScrollbar() {
  if (!capture || !gutter.clientHeight) return;
  const {maxScroll, height, travel, inset, anchor} = dimensions();
  const scroll = Math.min(Math.max(window.scrollY, 0), maxScroll);
  const ratio = (scroll - anchor) / (maxScroll - anchor || 1);
  const top = anchor && scroll < anchor ? inset * scroll / anchor : inset + ratio * (travel - inset);
  thumb.style.top = (trackInset + top) + 'px';
  thumb.style.height = height + 'px';
  thumb.hidden = !maxScroll;
}

gutter.addEventListener('pointerdown', event => {
  if (event.button !== 0) return;
  event.preventDefault();
  const y = event.clientY;
  const {viewport} = dimensions();
  if (event.target === thumb) {
    drag = {pointer: event.pointerId, offset: y - thumb.offsetTop};
    gutter.setPointerCapture(event.pointerId);
  } else {
    const distance = y < trackInset || y > viewport - trackInset ? 40 : viewport * 0.9;
    const direction = y < thumb.offsetTop ? -1 : 1;
    window.scrollBy({top: distance * direction, behavior: 'instant'});
  }
});

gutter.addEventListener('pointermove', event => {
  if (!capture || drag?.pointer !== event.pointerId) return;
  const {maxScroll, travel, inset, anchor} = dimensions();
  const position = Math.max(0, event.clientY - trackInset - drag.offset);
  const top = position < inset ? anchor * position / inset
    : anchor + (maxScroll - anchor) * (position - inset) / (travel - inset || 1);
  window.scrollTo({top, behavior: 'instant'});
});
gutter.addEventListener('lostpointercapture', () => { drag = null; });

window.addEventListener('scroll', paintScrollbar, {passive: true});
const resizeObserver = new ResizeObserver(paintScrollbar);
resizeObserver.observe(document.body);
resizeObserver.observe(page);

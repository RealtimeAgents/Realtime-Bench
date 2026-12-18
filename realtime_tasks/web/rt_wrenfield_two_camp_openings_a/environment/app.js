/* The runtime stores the world. The browser holds navigation, filters and unsent form values. */
(() => {
  'use strict';

  const $ = id => document.getElementById(id);
  const page = $('view');
  const tray = $('selected-tray');
  const V = window.WrenViews;
  const blankFilters = () => ({ number: '', keyword: '', type: new Set(), age: new Set(), gender: new Set() });
  const blankAnswers = () => ({ coaching: '', sponsoring: '', referral: '', agreed: false });

  let world = null;
  let sections = new Map();
  let activities = new Map();
  let members = new Map();
  let screen = '';
  let viewKey = '';
  let over = false;
  let operation = '';
  let openMenu = '';
  let dialog = '';
  let dialogFocus = null;
  let receiptId = '';
  let historyPage = 0;
  let answer = blankAnswers();
  let form = null;
  let assignments = new Map();
  let selections = new Map();

  const filters = {
    draft: blankFilters(), applied: blankFilters(), area: '', page: 0, sort: '',
    openFilters: new Set(['number', 'type']), typeFilter: '',
  };

  const choices = { Available: 'Enroll', Waitlist: 'Waitlist' };
  const transactionScreens = new Set(['family', 'questions', 'cart', 'checkout']);

  function closeMenus() {
    if (!openMenu) return;
    if ($(openMenu)) $(openMenu).hidden = true;
    document.querySelector(`[aria-controls="${openMenu}"]`)?.setAttribute('aria-expanded', 'false');
    openMenu = '';
  }

  function toggleMenu(id, trigger) {
    const opening = openMenu !== id;
    closeMenus();
    if (opening && $(id)) {
      openMenu = id;
      $(id).hidden = false;
      trigger.setAttribute('aria-expanded', 'true');
    }
  }

  function clearFeedback() {
    const output = $('feedback');
    output.hidden = true;
    output.textContent = '';
  }

  function showError(message) {
    const output = dialog ? $('modal-error') : $('feedback');
    if (output) {
      output.textContent = message;
      output.hidden = false;
    }
  }

  function freshForm() {
    return {
      method: 'Credit Card Web', billing: { ...world.household.billing }, payment: {},
      verified: false,
    };
  }

  function navigate(target, { keepFeedback = false, force = false } = {}) {
    closeMenus();
    if (dialog) hideDialog();
    if (!keepFeedback) clearFeedback();
    if (screen === target && !force) return;
    if (target === 'checkout' && screen !== 'checkout') form = freshForm();
    screen = target;
    page.scrollTop = 0;
    viewKey = '';
    render();
  }

  function flowKey(registration) {
    return !registration ? '' : JSON.stringify([registration.index, registration.sections, registration.assignments]);
  }

  function cartCount(state) {
    return state.cart.length + state.balance_selection.length;
  }

  function initialScreen(state) {
    if (state.registration) return state.registration.index === null ? 'family' : 'questions';
    if (state.checkout.status === 'Authorizing' || state.checkout.status === 'Declined' && state.checkout.reason === 'payment_declined') return 'checkout';
    if (state.checkout.status === 'Confirmed' && !cartCount(state)) return 'receipt';
    if (cartCount(state) || state.landing === 'cart') return 'cart';
    return state.landing;
  }

  function paint(state) {
    const last = world;
    const wasOver = over;
    world = state.world;
    over = state.phase !== 'active' || state.can_act === false;
    sections = new Map(world.sections.map(row => [row.id, row]));
    activities = new Map(world.activities.map(row => [row.id, row]));
    members = new Map(world.household.members.map(member => [member.id, member]));
    const locked = Boolean(world.registration || world.checkout.status === 'Authorizing');
    $('topnav').inert = locked;
    $('account-nav').inert = locked;
    $('shell').classList.toggle('is-ended', over);
    $('session-ended').hidden = !over;
    $('office-time').textContent = V.clock(world.clock.now);
    const items = cartCount(world);
    $('cart-count').textContent = `CART (${items} ${items === 1 ? 'ITEM' : 'ITEMS'})`;
    $('household-contact').textContent = world.household.members[0].name.split(' ')[0].toUpperCase();
    $('household-label').textContent = `${world.household.name.toUpperCase()} #${world.household.id}`;
    $('system-notice').hidden = !world.notice;
    $('system-notice').textContent = world.notice;

    if (!last) {
      receiptId = world.checkout.receipt_id || '';
      navigate(initialScreen(world));
      return;
    }

    if (over && !wasOver) {
      closeMenus();
      if (dialog) hideDialog();
      viewKey = '';
    }

    if (world.notice && world.notice !== last.notice) {
      selections.clear();
      assignments.clear();
      answer = blankAnswers();
      navigate('cart');
    } else if (flowKey(world.registration) !== flowKey(last.registration)) {
      if (!world.registration) {
        navigate(cartCount(world) > cartCount(last) ? 'cart' : 'search');
      } else if (world.registration.index === null) {
        assignments = new Map();
        selections = new Map();
        navigate('family');
      } else {
        answer = blankAnswers();
        navigate('questions', { force: true });
      }
    }

    const paymentChanged = world.checkout.id !== last.checkout.id || world.checkout.status !== last.checkout.status;
    if (paymentChanged) {
      if (world.checkout.status === 'Authorizing') navigate('checkout');
      if (world.checkout.status === 'Confirmed') {
        receiptId = world.checkout.receipt_id;
        navigate('receipt', { force: true });
      }
      if (world.checkout.status === 'Declined') {
        if (form) {
          form.payment = {};
          form.verified = false;
        }
        navigate(world.checkout.reason === 'payment_declined' ? 'checkout' : 'cart', { force: true });
      }
    }
    render();
  }

  const runtime = new RealtimeRuntime({
    scenario: window.__taskBootstrap.v0, episode: window.__taskBootstrap.v1, onState: paint,
  }).start();
  window.addEventListener('pagehide', () => runtime.stop());
  window.addEventListener('pageshow', event => {
    if (event.persisted) {
      runtime.stopped = false;
      runtime.start();
    }
  });

  const STALE_MESSAGE = 'The registration page changed. Refreshing your activity information.';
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

  async function runCommand(command) {
    if (operation || over) return;
    clearFeedback();
    operation = command.operation;
    try {
      const answer = await send(command);
      if (answer?.ok) {
        if (dialog) hideDialog();
      } else {
        showError(answer?.error || 'Your change could not be confirmed. Please try again.');
      }
    } finally {
      operation = '';
    }
  }

  function searchWindow() {
    const banner = $('window-note');
    if (!banner) return;
    banner.hidden = !world.window;
    if (!world.window) return;
    const remaining = world.clock.seconds_to_window;
    const mins = Math.floor(remaining / 60);
    const secs = String(remaining % 60).padStart(2, '0');
    const label = world.window.kind === 'Opening' ? 'Next posted opening' : 'Next posted cutoff';
    banner.textContent = `${label} for ${world.window.section_id} at ${V.clock(world.window.at)} · ${mins}:${secs} remaining`;
  }

  function relevantKey() {
    if (screen === 'family') return flowKey(world.registration);
    if (screen === 'questions') return flowKey(world.registration);
    if (screen === 'cart') return JSON.stringify([world.cart, world.balance_selection, world.charges, world.checkout.reason, world.checkout.message]);
    if (screen === 'checkout') return JSON.stringify([world.charges, world.checkout.status, world.checkout.message]);
    if (screen === 'registrations') return JSON.stringify(world.registrations);
    if (screen === 'receipts') return `${historyPage}/${world.receipts.length}`;
    if (screen === 'receipt') return receiptId;
    return screen;
  }

  function render() {
    if (!world || !screen) return;
    const key = `${screen}/${over}/${relevantKey()}`;
    if (key !== viewKey) {
      viewKey = key;
      const standardScroll = page.querySelector('.standard-page')?.scrollTop ?? 0;
      const cartScroll = page.querySelector('.cart-scroll')?.scrollTop ?? 0;
      page.innerHTML = buildScreen();
      if (screen === 'search') {
        refreshTypes();
        refreshResults();
      }
      if (screen === 'cart' && page.querySelector('.cart-scroll')) page.querySelector('.cart-scroll').scrollTop = cartScroll;
      if (page.querySelector('.standard-page')) page.querySelector('.standard-page').scrollTop = standardScroll;
      if (screen === 'family') validateFamily();
      if (screen === 'questions') validateQuestions();
      if (screen === 'checkout') validateCheckout();
    }
    if (screen === 'search') {
      searchWindow();
      syncAvailability();
    }
    paintSelections();
    if (over && transactionScreens.has(screen)) {
      page.querySelectorAll('button, input').forEach(element => { element.disabled = true; });
    }
  }

  function buildScreen() {
    if (screen === 'search') return V.search(world, filters);
    if (screen === 'home' || screen === 'youth') return V.home(screen === 'youth');
    if (screen === 'family' && world.registration) return V.family(world, sections, assignments);
    if (screen === 'questions' && world.registration) {
      const entry = world.registration.assignments[world.registration.index];
      const section = sections.get(entry.section_id);
      return V.questions(world, section, activities.get(section.activity_id), members.get(entry.member_id), entry, answer);
    }
    if (screen === 'cart') return V.cart(world, V.cartLines(world, sections, members));
    if (screen === 'checkout') return V.checkout(world, form);
    if (screen === 'receipt') return V.receipt(world.receipts.find(item => item.id === receiptId));
    if (screen === 'receipts') return V.history(world, historyPage);
    if (screen === 'registrations') return V.registrations(world, members);
    return '';
  }

  function assignmentReady() {
    const covered = new Set(Array.from(assignments.values(), item => item.section_id));
    return world.registration?.sections.every(item => covered.has(item.section_id));
  }

  function validateFamily() {
    if ($('family-continue')) $('family-continue').disabled = !assignmentReady() || over;
  }

  function validateQuestions() {
    const entry = world.registration?.assignments[world.registration.index];
    if (!entry || !$('questions-continue')) return;
    const activity = activities.get(sections.get(entry.section_id).activity_id);
    $('questions-continue').disabled = over || (activity.questions && !answer.referral) || (activity.waiver && !answer.agreed);
  }

  function digits(value) {
    return (value || '').replace(/[ -]/g, '');
  }

  function validCard(value) {
    const number = digits(value);
    if (!/^[0-9]{13,19}$/.test(number) || /^0+$/.test(number)) return false;
    return [...number].reverse().reduce((sum, digit, i) => {
      const doubled = Number(digit) * (i % 2 ? 2 : 1);
      return sum + (doubled > 9 ? doubled - 9 : doubled);
    }, 0) % 10 === 0;
  }

  function validExpiration(value) {
    if (!/^(0[1-9]|1[0-2])\/[0-9]{2}$/.test(value)) return false;
    const [month, year] = value.split('/').map(Number);
    const now = new Date(world.clock.now * 1000);
    return (2000 + year) * 12 + month >= now.getUTCFullYear() * 12 + now.getUTCMonth() + 1;
  }

  function validRouting(value) {
    const routing = digits(value);
    return /^[0-9]{9}$/.test(routing) && !/^0+$/.test(routing)
      && [...routing].reduce((sum, digit, index) => sum + Number(digit) * [3, 7, 1][index % 3], 0) % 10 === 0;
  }

  function paymentValidity() {
    const billing = form.billing;
    const payment = form.payment;
    return {
      'billing-name': Boolean(billing.name.trim()),
      'billing-street': Boolean(billing.street.trim()),
      'billing-city': Boolean(billing.city.trim()),
      'billing-state': /^[a-z]{2}$/i.test(billing.state.trim()),
      'billing-postal': /^[0-9]{5}(-[0-9]{4})?$/.test(billing.postal.trim()),
      ...(form.method === 'eCheck' ? {
        'payment-routing': validRouting(payment.routing),
        'payment-account': /^[0-9]{4,17}$/.test(digits(payment.account)) && !/^0+$/.test(digits(payment.account)),
      } : {
        'payment-number': validCard(payment.number),
        'payment-expiration': validExpiration(payment.expiration),
        'payment-security': /^[0-9]{3,4}$/.test(payment.security || ''),
      }),
    };
  }

  function validateCheckout() {
    const submit = $('checkout-continue');
    if (!submit || !form) return;
    const valid = !world.charges.due || Object.values(paymentValidity()).every(Boolean);
    submit.disabled = !valid || !form.verified || over;
  }

  function copyFilters() {
    const { number, keyword, type, age, gender } = filters.draft;
    return { number: number.trim(), keyword: keyword.trim(), type: new Set(type), age: new Set(age), gender: new Set(gender) };
  }

  function inAgeRange(section, value) {
    const ages = value.match(/\d+/g).map(Number);
    const low = ages[0];
    const high = ages[1] ?? (value.includes('+') ? 120 : low);
    return section.min_age <= high && low <= section.max_age;
  }

  function fillSearch() {
    const applied = filters.applied;
    const keyword = applied.keyword.toLocaleLowerCase();
    const tokens = keyword.split(/\s+/).filter(Boolean);
    const byActivity = new Map();
    for (const row of world.sections) {
      const program = activities.get(row.activity_id);
      if (filters.area && !program.areas.includes(filters.area)) continue;
      if (applied.number && !row.id.includes(applied.number)) continue;
      if (applied.type.size && !applied.type.has(program.type)) continue;
      if (applied.age.size && !Array.from(applied.age).some(value => inAgeRange(row, value))) continue;
      if (applied.gender.size && !applied.gender.has(row.gender)) continue;
      const haystack = [program.name, program.type, ...program.areas, ...program.notes, row.name, row.location].join(' ').toLocaleLowerCase();
      if (tokens.some(token => !haystack.includes(token))) continue;
      if (!byActivity.has(row.activity_id)) byActivity.set(row.activity_id, []);
      byActivity.get(row.activity_id).push(row);
    }
    const results = world.activities.filter(activity => byActivity.has(activity.id))
      .map(activity => ({ activity, sections: byActivity.get(activity.id) }));
    if (filters.sort === 'Activity Number') results.sort((a, b) => a.activity.id.localeCompare(b.activity.id));
    if (filters.sort === 'Activity Name') results.sort((a, b) => a.activity.name.localeCompare(b.activity.name));
    if (filters.sort === 'First Class Date') {
      const firstClass = entry => entry.sections.reduce((first, row) => first < row.start_date ? first : row.start_date, '9999-99-99');
      results.sort((a, b) => firstClass(a).localeCompare(firstClass(b)) || a.activity.id.localeCompare(b.activity.id));
    }
    return results;
  }

  function refreshResults() {
    if (!$('results-list')) return;
    const results = fillSearch();
    const max = Math.max(1, Math.ceil(results.length / V.pageSize));
    filters.page = Math.max(0, Math.min(filters.page, max - 1));
    const start = filters.page * V.pageSize;
    const end = Math.min(start + V.pageSize, results.length);
    $('results-count').textContent = results.length ? `Showing results ${start + 1}–${end} of ${results.length}` : 'Showing 0 results';
    $('results-pager').innerHTML = V.paging('results', filters.page, max);
    $('results-area').textContent = filters.area;
    $('results-area').hidden = !filters.area;
    $('results-sort').title = filters.sort || 'Default order';
    const list = $('results-list');
    list.innerHTML = V.activityCards(results.slice(start, end), selections);
    list.scrollTop = 0;
  }

  function syncAvailability() {
    for (const row of page.querySelectorAll('[data-section-row]')) {
      const section = sections.get(row.dataset.sectionRow);
      const tag = row.querySelector('.availability');
      if (tag.dataset.status !== section.availability) {
        tag.dataset.status = section.availability;
        tag.textContent = section.availability;
      }
      const cell = row.querySelector('[data-picker]');
      const available = Boolean(choices[section.availability]);
      if (!available && !selections.has(section.id) && cell.firstElementChild) {
        cell.replaceChildren();
      }
      if (available && !cell.firstElementChild) cell.innerHTML = V.sectionPicker(section, selections.has(section.id));
    }
  }

  function filteredTypes() {
    const query = filters.typeFilter.trim().toLowerCase();
    return world.type_options.filter(type => type.toLowerCase().includes(query));
  }

  function refreshTypes({ keepScroll = false } = {}) {
    const list = $('type-options');
    if (!list) return;
    const oldScroll = list.scrollTop;
    const matching = filteredTypes();
    list.innerHTML = matching.length ? V.filterOptions('type', matching, filters.draft.type)
      : '<p class="empty-copy">No matching types.</p>';
    if (keepScroll) list.scrollTop = oldScroll;
  }

  function filterCount(key) {
    const count = $(`count-${key}`);
    if (count) count.textContent = `(${filters.draft[key].size})`;
  }

  function searchNow() {
    clearFeedback();
    filters.applied = copyFilters();
    filters.page = 0;
    refreshResults();
  }

  function resetSearch(area = '') {
    filters.area = area;
    filters.draft = blankFilters();
    filters.applied = blankFilters();
    filters.typeFilter = '';
    filters.sort = '';
    filters.page = 0;
    filters.openFilters = new Set(['number', 'type']);
    navigate('search', { force: true });
  }

  let selectedKey = '';
  function paintSelections() {
    const visible = screen === 'search' && selections.size > 0 && !over;
    tray.hidden = !visible;
    if (!visible) {
      selectedKey = '';
      return;
    }
    const key = JSON.stringify(Array.from(selections, ([id, intent]) => [id, intent, sections.get(id).availability]));
    if (key === selectedKey) return;
    selectedKey = key;
    tray.innerHTML = V.tray(selections, sections);
  }

  function hideDialog() {
    dialog = '';
    $('modal-root').replaceChildren();
    $('shell').inert = false;
    if (dialogFocus?.isConnected) dialogFocus.focus({ preventScroll: true });
    dialogFocus = null;
  }

  function showDialog(kind, details, opener) {
    closeMenus();
    clearFeedback();
    dialog = kind;
    dialogFocus = opener;
    $('modal-root').innerHTML = V.modal(kind, details);
    $('shell').inert = true;
    $('modal-title').focus();
  }

  function toggleArea(area) {
    if (area === 'Youth Sports') navigate('youth');
    else resetSearch(area === 'All Activities' ? '' : area);
  }

  function answerCurrent() {
    const pair = world.registration.assignments[world.registration.index];
    runCommand({ operation: 'complete_questions', section_id: pair.section_id, member_id: pair.member_id, ...answer });
  }

  function requestPayment() {
    if (!$('checkout-continue') || $('checkout-continue').disabled) return;
    if (!world.charges.due) {
      runCommand({ operation: 'submit_checkout', method: 'Free transaction', billing: {}, payment: {}, verified: form.verified });
      return;
    }
    const billing = Object.fromEntries(Object.entries(form.billing).map(([key, value]) => [key, value.trim()]));
    runCommand({ operation: 'submit_checkout', method: form.method, billing, payment: { ...form.payment }, verified: form.verified });
  }

  function downloadReceipt() {
    const item = world.receipts.find(receipt => receipt.id === receiptId);
    if (!item) return;
    const contents = [
      'Wrenfield Parks & Recreation', `Confirmation Receipt ${item.id}`,
      `${V.date(item.at)} · ${V.hour(item.at)}`, item.method,
      ...item.lines.map(line => [line.section_name, line.section_id, line.member_name, line.status,
        line.position !== null ? `Waitlist position ${line.position}` : '', V.dollars(line.fee)].filter(Boolean).join(' | ')),
      `Total paid ${V.dollars(item.total)}`, '',
    ].join('\n');
    const url = URL.createObjectURL(new Blob([contents], { type: 'text/plain;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `Wrenfield-${item.id}.txt`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  }

  const operations = {
    'header-home': () => navigate('home'),
    'header-search': button => toggleMenu('search-menu', button),
    'header-account': button => toggleMenu('account-menu', button),
    'header-activity-search': () => resetSearch(),
    'header-cart': () => navigate('cart'),
    'header-contact': button => showDialog('contact', null, button),
    'account-receipts': () => { historyPage = 0; navigate('receipts', { force: true }); },
    'account-registrations': () => navigate('registrations'),
    'search-reset': () => { selections.clear(); resetSearch(); paintSelections(); },
    'types-all': () => { filteredTypes().forEach(type => filters.draft.type.add(type)); refreshTypes({ keepScroll: true }); filterCount('type'); },
    'types-clear': () => { filters.draft.type.clear(); refreshTypes({ keepScroll: true }); filterCount('type'); },
    'results-prev': () => { filters.page--; refreshResults(); },
    'results-next': () => { filters.page++; refreshResults(); },
    'clear-selection': () => {
      selections.clear();
      page.querySelectorAll('[data-pick]').forEach(box => { box.checked = false; });
      syncAvailability();
      paintSelections();
    },
    'add-to-cart': () => runCommand({ operation: 'begin_registration',
      selections: Array.from(selections, ([section_id, intent]) => ({ section_id, intent })) }),
    'family-continue': () => runCommand({ operation: 'assign_participants', assignments: Array.from(assignments.values()) }),
    'questions-continue': answerCurrent,
    'registration-cancel': () => runCommand({ operation: 'cancel_registration' }),
    'continue-shopping': () => navigate('search'),
    'proceed-checkout': () => navigate('checkout'),
    'back-to-cart': () => navigate('cart'),
    'checkout-continue': requestPayment,
    'empty-cart': button => showDialog('empty', null, button),
    'confirm-empty': () => runCommand({ operation: 'empty_cart' }),
    'pay-balances': button => showDialog('balances',
      world.balances.filter(balance => !world.balance_selection.includes(balance.id)), button),
    'confirm-balances': () => runCommand({ operation: 'add_old_balances',
      balance_ids: Array.from(document.querySelectorAll('[data-balance]:checked'), input => input.dataset.balance) }),
    'modal-close': hideDialog,
    'receipt-prev': () => { historyPage--; render(); },
    'receipt-next': () => { historyPage++; render(); },
    'save-receipt': downloadReceipt,
  };

  document.addEventListener('submit', event => {
    if (event.target.id === 'search-form') {
      event.preventDefault();
      searchNow();
    }
  });

  document.addEventListener('input', event => {
    const input = event.target;
    if (input.id === 'activity-number') filters.draft.number = input.value;
    if (input.id === 'keyword-search') filters.draft.keyword = input.value;
    if (input.id === 'type-filter') {
      filters.typeFilter = input.value;
      refreshTypes();
    }
    if (input.id === 'question-coaching') answer.coaching = input.value;
    if (input.id === 'question-sponsoring') answer.sponsoring = input.value;
    if (input.id.startsWith('billing-')) form.billing[input.id.slice(8)] = input.value;
    if (input.id.startsWith('payment-') && input.type === 'text') form.payment[input.id.slice(8)] = input.value;
    if (screen === 'checkout' && input.type === 'text') {
      if (input.hasAttribute('aria-invalid')) input.setAttribute('aria-invalid', String(!paymentValidity()[input.id]));
      validateCheckout();
    }
  });

  document.addEventListener('focusout', event => {
    const element = event.target;
    if (screen !== 'checkout' || element.tagName !== 'INPUT' || element.type !== 'text' || !element.value) return;
    element.setAttribute('aria-invalid', String(!paymentValidity()[element.id]));
  });

  document.addEventListener('change', event => {
    const input = event.target;
    const { filterOption, optionValue, pick, member, memberSection } = input.dataset;
    if (filterOption) {
      const state = filters.draft[filterOption];
      if (input.checked) state.add(optionValue);
      else state.delete(optionValue);
      filterCount(filterOption);
    }
    if (pick) {
      const intent = choices[sections.get(pick).availability];
      if (input.checked && intent && selections.size < 16) selections.set(pick, intent);
      else {
        input.checked = false;
        selections.delete(pick);
      }
      syncAvailability();
      paintSelections();
    }
    if (member) {
      const key = `${memberSection}/${member}`;
      if (input.checked) assignments.set(key, { section_id: memberSection, member_id: member });
      else assignments.delete(key);
      validateFamily();
    }
    if (input.id === 'waiver-agreement') {
      answer.agreed = input.checked;
      validateQuestions();
    }
    if (input.id === 'payment-verified') {
      form.verified = input.checked;
      validateCheckout();
    }
    if (input.hasAttribute('data-balance')) $('confirm-balances').disabled = !document.querySelector('[data-balance]:checked');
  });

  document.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button) {
      if (!event.target.closest('.menu-wrap')) closeMenus();
      return;
    }
    if (button.disabled || !world) return;
    const data = button.dataset;
    if (data.menu) {
      toggleMenu(data.menu, button);
      return;
    }
    if (!['header-search', 'header-account'].includes(button.id)) closeMenus();
    if (data.areaNav) {
      const areas = { youth: 'Youth Sports', golf: 'Golf', all: 'All Activities' };
      if (data.areaNav === 'home') navigate('home');
      else toggleArea(areas[data.areaNav]);
    }
    if (data.area) toggleArea(data.area);
    if (data.filter) {
      const key = data.filter;
      const opening = !filters.openFilters.delete(key);
      if (opening) filters.openFilters.add(key);
      button.setAttribute('aria-expanded', String(opening));
      const contents = $(`filter-${key}-content`);
      contents.hidden = !opening;
      if (opening) {
        const scroller = button.closest('.filter-scroll');
        const clipped = contents.getBoundingClientRect().bottom - scroller.getBoundingClientRect().bottom;
        if (clipped > 0) scroller.scrollTop += clipped + 4;
      }
    }
    if (data.sort) {
      filters.sort = data.sort;
      filters.page = 0;
      refreshResults();
    }
    if (data.select === 'referral') {
      answer.referral = data.value;
      $('referral-value').textContent = data.value;
      $('referral').focus();
      validateQuestions();
    }
    if (data.select === 'payment-method') {
      form.method = data.value;
      form.payment = {};
      form.verified = false;
      viewKey = '';
      render();
      $('payment-method').focus();
    }
    if (data.remove) runCommand({ operation: 'remove_cart_item', item_id: data.remove });
    if (data.cartDetails) {
      const lines = V.cartLines(world, sections, members);
      showDialog('details', lines.find(row => row.id === data.cartDetails), document.querySelector(`[data-menu="cart-menu-${data.cartDetails}"]`));
    }
    if (data.receipt) {
      receiptId = data.receipt;
      navigate('receipt', { force: true });
    }
    if (Object.hasOwn(operations, button.id)) operations[button.id](button);
  });

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && dialog) hideDialog();
    else if (event.key === 'Escape') {
      const owner = openMenu && document.querySelector(`[aria-controls="${openMenu}"]`);
      closeMenus();
      owner?.focus();
    }
    if (dialog && event.key === 'Tab') {
      const controls = [...$('modal-root').querySelectorAll('button:enabled, input:enabled')];
      if (event.shiftKey && (document.activeElement === controls[0] || document.activeElement === $('modal-title'))) {
        event.preventDefault();
        controls.at(-1)?.focus();
      } else if (!event.shiftKey && document.activeElement === controls.at(-1)) {
        event.preventDefault();
        controls[0]?.focus();
      }
    }
  });
})();

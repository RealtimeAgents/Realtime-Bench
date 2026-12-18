/* Wrenfield's view templates. Every value coming from a world or form is escaped. */
(() => {
  'use strict';

  const images = new URL('images/', document.currentScript.src);
  const entities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const h = value => String(value ?? '').replace(/[&<>"']/g, char => entities[char]);
  const currency = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
  const officeTime = new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', hour: 'numeric', minute: '2-digit', second: '2-digit' });
  const officeHour = new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', hour: 'numeric', minute: '2-digit' });
  const officeDate = new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric' });
  const dollars = cents => currency.format(cents / 100);
  const clock = seconds => officeTime.format(seconds * 1000);
  const hour = seconds => officeHour.format(seconds * 1000);
  const date = seconds => officeDate.format(seconds * 1000);
  const localDay = iso => iso.split('-').slice(1).concat(iso.slice(0, 4)).join('/');
  const localHour = hhmm => {
    const [h, m] = hhmm.split(':');
    return `${(Number(h) % 12) || 12}:${m} ${Number(h) >= 12 ? 'pm' : 'am'}`;
  };

  function button(label, id, options = {}) {
    const { primary = false, size = '', type = 'button', disabled = false, action = '', title = '' } = options;
    return `<button type="${type}" class="button ${primary ? 'primary' : ''} ${size}" ${id ? `id="${id}"` : ''}
      ${action} ${title ? `aria-label="${h(title)}"` : ''} ${disabled ? 'disabled' : ''}>${h(label)}</button>`;
  }

  function field(id, label, value, attributes = '', required = false) {
    return `<div class="field"><label for="${id}"${required ? ' class="required"' : ''}>${h(label)}${required ? ' *' : ''}</label>
      <input type="text" id="${id}" value="${h(value)}" autocomplete="off" ${attributes}></div>`;
  }

  function panel(title, contents, name = '', bodyClass = 'panel-body') {
    return `<section class="panel ${name}"><h2 class="panel-heading">${h(title)}</h2>
      <div class="${bodyClass}">${contents}</div></section>`;
  }

  function checkbox(id, label, attributes = '', checked = false, className = '') {
    return `<label class="check-line ${className}" for="${id}">
      <input id="${id}" type="checkbox" class="check" ${attributes} ${checked ? 'checked' : ''}><span>${h(label)}</span>
    </label>`;
  }

  function selection(id, label, value, choices, required = false) {
    return `<div class="field"><label id="${id}-label"${required ? ' class="required"' : ''}>${h(label)}${required ? ' *' : ''}</label>
      <div class="select-wrap menu-wrap">
        <div id="${id}-menu" class="menu" hidden>
          ${choices.map(choice => `<button type="button" data-select="${id}" data-value="${h(choice)}">${h(choice)}</button>`).join('')}
        </div>
        <button type="button" class="select-trigger caret" id="${id}" data-menu="${id}-menu" aria-labelledby="${id}-label ${id}-value"
          aria-expanded="false" aria-controls="${id}-menu"><span id="${id}-value">${h(value)}</span></button>
      </div></div>`;
  }

  const youthAreas = [
    ['development', 'ABC Developmental Programs', 'Beginner skills, team play and youth leagues.'],
    ['winter', 'Winter Sports', 'Seasonal clinics and indoor training for young athletes.'],
    ['tennis', 'Tennis', 'Junior tennis instruction and match play at neighborhood courts.'],
    ['gymnastics', 'Gymnastics', 'Balance, apparatus and tumbling for a range of ages.'],
    ['aquatics', 'Aquatics', 'Swim lessons at the Wrenfield pools.'],
    ['camps', 'Camps and Clinics', 'Weekly day camps, outdoor programs and summer clinics.'],
  ];
  const topAreas = [
    ['development', 'Youth Sports', 'Leagues, lessons, camps and clinics for children and teens.'],
    ['tennis', 'Adult Sports', 'Adult classes and recreational sports.'],
    ['camps', 'All Activities', 'Search the full Wrenfield activity catalog.'],
    ['park', 'Golf', 'Golf lessons and junior programs.'],
  ];

  function home(isYouth) {
    const title = isYouth ? 'Youth Sports' : 'Wrenfield Activities';
    const cards = isYouth ? youthAreas : topAreas;
    const rail = [['Home', 'home'], ['Youth Sports', 'youth'], ['Golf', 'golf'], ['Activities', 'all']];
    return `<div class="home-view ${isYouth ? 'youth-breakdown' : 'home-landing'}"><div class="home-layout">
      <nav class="area-rail" aria-label="Activity areas">
        ${rail.map(([label, key]) => button(label, `rail-${key}`, { action: `data-area-nav="${key}"` })).join('')}
      </nav>
      <div class="area-container">
        <h1 class="area-title">${title}</h1>
        <div class="area-grid">
          ${cards.map(([key, label, description], idx) => `
            <button type="button" class="area-card ${idx < 2 || !isYouth ? 'large' : ''}" id="area-${key}"
              data-area="${h(label)}" aria-label="${h(label)}" aria-describedby="area-${key}-description">
              <img src="${images}${key}.jpg" alt=""><strong>${h(label)}</strong>
              <span class="area-description" id="area-${key}-description">${h(description)}</span>
            </button>`).join('')}
        </div>
      </div></div>
    </div>`;
  }

  const sorts = ['Activity Number', 'Activity Name', 'First Class Date'];
  const genders = ['Any Gender', 'Female', 'Male'];
  const ages = [
    ...Array.from({ length: 23 }, (_, index) => index),
    '23–29 years', '30–39 years', '40–54 years', '55–64 years', '65+ years',
  ];
  const pageSize = 12;

  function filterBox(key, title, body, open, count) {
    return `<section class="panel filter-box"><button class="filter-trigger" id="filter-${key}" type="button" data-filter="${key}"
      aria-expanded="${open}" aria-controls="filter-${key}-content">${title}${count !== undefined ? ` <span id="count-${key}">(${count})</span>` : ''}</button>
      <div class="filter-content" id="filter-${key}-content" ${open ? '' : 'hidden'}>${body}</div></section>`;
  }

  function filterOptions(category, records, selected) {
    return records.map(record => {
      const value = typeof record === 'number' ? String(record) : record;
      const label = typeof record === 'number' ? `${record} ${record === 1 ? 'year' : 'years'}` : record;
      const slug = value.toLowerCase().replace(/[^a-z0-9]+/g, '-');
      return checkbox(`filter-${category}-${slug}`, label,
        `data-filter-option="${category}" data-option-value="${h(value)}"`, selected.has(value));
    }).join('');
  }

  function search(world, ui) {
    const { draft, openFilters } = ui;
    return `<div class="search-page">
      <section class="search-notice" aria-label="Attention">
        <strong>Attention</strong>
        <p>Before selecting your Youth Sport, please verify that you have selected the area of Wrenfield where you want to play.</p>
        <p>Youth Sports has 5 areas. Alderbank, Driftwood, Fern Hollow, Hawthorn and Millcross. Some activities are offered in more than one area.</p>
        <p id="window-note" ${world.window ? '' : 'hidden'}></p>
      </section>
      <div class="search-workspace">
        <aside class="search-sidebar" aria-label="Activity Search filters">
          <form id="search-form"><div class="filter-scroll">
            ${filterBox('number', 'Activity Number',
              `<div class="field"><input id="activity-number" aria-label="Activity Number" type="text" maxlength="32" autocomplete="off"
                inputmode="numeric" value="${h(draft.number)}"></div>`, openFilters.has('number'))}
            ${filterBox('type', 'Type',
              `<div class="field"><input id="type-filter" aria-label="Filter Types" type="text" placeholder="Filter"
                maxlength="60" autocomplete="off" value="${h(ui.typeFilter)}"></div>
                <div class="option-scroll" id="type-options"></div>
                <div class="option-links"><button type="button" id="types-all">Select All</button>
                <button type="button" id="types-clear">Clear Selection</button></div>`, openFilters.has('type'), draft.type.size)}
            ${filterBox('age', 'Age', `<div class="option-scroll">${filterOptions('age', ages, draft.age)}</div>`,
              openFilters.has('age'), draft.age.size)}
            ${filterBox('gender', 'Gender', `<div class="option-scroll">${filterOptions('gender', genders, draft.gender)}</div>`,
              openFilters.has('gender'), draft.gender.size)}
            ${filterBox('keyword', 'Keyword Search', field('keyword-search', 'Keyword', draft.keyword, 'maxlength="120"'), openFilters.has('keyword'))}
            </div><div class="search-buttons">
              ${button('Search', 'search-submit', { primary: true, type: 'submit' })}${button('Reset', 'search-reset')}
            </div>
          </form>
        </aside>
        <section class="search-results" aria-label="Activity Search results">
          <h1>Activity Search</h1>
          <div class="panel results-panel">
            <div class="panel-heading results-bar">
              <h2>Search Results</h2>
              <span id="results-area" hidden></span>
              <div class="menu-wrap">
                <div class="menu" id="sort-menu" hidden>
                  ${sorts.map(value => `<button type="button" data-sort="${value}">${value}</button>`).join('')}
                </div>
                <button type="button" class="button caret" id="results-sort" data-menu="sort-menu" aria-controls="sort-menu" aria-expanded="false">Sort By</button>
              </div>
              <span class="results-count" id="results-count"></span>
              <div class="pager" id="results-pager"></div>
            </div>
            <div class="results-scroll" id="results-list"></div>
          </div>
        </section>
      </div>
    </div>`;
  }

  function paging(prefix, page, totalPages) {
    return [
      page > 0 ? `<button id="${prefix}-prev" type="button" aria-label="Previous page">‹</button>`
        : '<span class="pager-placeholder" aria-hidden="true"></span>',
      page + 1 < totalPages ? `<button id="${prefix}-next" type="button" aria-label="Next page">›</button>`
        : '<span class="pager-placeholder" aria-hidden="true"></span>',
    ].join('');
  }

  function sectionPicker(section, selected) {
    if (!selected && !['Available', 'Waitlist'].includes(section.availability)) return '';
    return `<input id="section-${section.id}" type="checkbox" class="check transaction" data-pick="${section.id}"
      aria-label="Select ${h(section.name)} (${section.id})" ${selected ? 'checked' : ''}>`;
  }

  function sectionRows(sections, selections) {
    return sections.map(section => {
      const to = section.end_date !== section.start_date ? `<span class="short-stack">– ${localDay(section.end_date)}</span>` : '';
      const displayedFee = section.resident_fee === section.nonresident_fee ? dollars(section.resident_fee)
        : `${dollars(section.resident_fee)}/<wbr>${dollars(section.nonresident_fee)}`;
      return `<tr data-section-row="${section.id}">
        <td data-picker>${sectionPicker(section, selections.has(section.id))}</td><td>${section.id}</td>
        <td>${h(section.name)}</td><td>${h(section.days)}</td><td>${localDay(section.start_date)}${to}</td>
        <td>${localHour(section.start_time)}<span class="short-stack">– ${localHour(section.end_time)}</span></td>
        <td>${h(section.location)}</td><td>${section.min_age}–${section.max_age}</td>
        <td class="pair-fee">${displayedFee}</td><td><span class="availability" data-status="${section.availability}">${section.availability}</span></td>
      </tr>`;
    }).join('');
  }

  function activityCards(results, selections) {
    if (!results.length) return '<div class="empty-copy">No activities match your search. Change the filters or select Reset.</div>';
    return results.map(({ activity, sections }) => `
      <article class="activity-card" id="activity-${activity.id}">
        <div class="activity-intro"><h2>${h(activity.name)} - <em>${activity.id}</em></h2>
          ${activity.notes.length ? `<ul class="activity-notes">${activity.notes.map(line => `<li>${h(line)}</li>`).join('')}</ul>` : ''}
          <p class="section-count">${sections.length} Sections</p>
        </div>
        <table class="section-table" aria-label="Sections of ${h(activity.name)}">
          <thead><tr><th class="select-cell">Add To<br>Cart</th><th class="number-cell">Activity #</th>
          <th class="description-cell">Description</th><th class="days-cell">Days</th><th class="dates-cell">Dates</th>
          <th class="times-cell">Times</th><th class="location-cell">Location</th><th class="ages-cell">Ages</th>
          <th class="cost-cell">Cost</th><th class="status-cell">Availability</th></tr></thead>
          <tbody>${sectionRows(sections, selections)}</tbody>
        </table>
      </article>`).join('');
  }

  function tray(selections, sections) {
    const entries = Array.from(selections, ([sid, intent]) => {
      const section = sections.get(sid);
      const matches = (intent === 'Enroll' && section.availability === 'Available')
        || (intent === 'Waitlist' && section.availability === 'Waitlist');
      const change = matches ? '' : ` · Now ${h(section.availability)}`;
      return { html: `<p><strong>${h(section.name)}</strong> (${sid})${change}</p>`, matches };
    });
    return `<h2 class="selected-heading"><span class="selected-count">${entries.length}</span> Selected Items</h2>
      <div class="selected-items">${entries.map(entry => entry.html).join('')}</div>
      <div class="selected-buttons">
        ${button('Clear Selection', 'clear-selection', { size: 'long' })}
        ${button('Add To Cart', 'add-to-cart', { primary: true, size: 'long', disabled: entries.some(entry => !entry.matches) })}
      </div>`;
  }

  function family(world, sections, assignments) {
    const { members } = world.household;
    const selected = world.registration.sections;
    const existing = new Set([...world.registrations, ...world.cart].map(row => `${row.section_id}/${row.member_id}`));
    const filtered = selected.map(entry => sections.get(entry.section_id));
    const groups = members.map(person => {
      const choices = filtered.filter(section => person.age >= section.min_age && person.age <= section.max_age
        && [person.gender, 'Any Gender'].includes(section.gender)
        && !existing.has(`${section.id}/${person.id}`));
      if (!choices.length) return '';
      return panel(`${person.name} (age ${person.age})`, choices.map(section => checkbox(
        `participant-${section.id}-${person.id}`, `${section.name} (${section.id})`,
        `data-member="${person.id}" data-member-section="${section.id}"`,
        assignments.has(`${section.id}/${person.id}`)
      )).join(''), 'family-panel');
    }).filter(Boolean);
    const blocked = filtered.filter(section =>
      !members.some(person => person.age >= section.min_age && person.age <= section.max_age
        && [person.gender, 'Any Gender'].includes(section.gender) && !existing.has(`${section.id}/${person.id}`))
    );
    const empty = blocked.map(section => `<p class="empty-copy">There are no eligible family members for ${h(section.name)} (${section.id}).</p>`).join('');
    return `<div class="standard-page"><h1>Family Member Selection</h1>
      <div class="family-scroll"><div class="family-grid">${groups.join('')}${empty}</div></div>
      <div class="panel action-bar">
        ${button('Continue', 'family-continue', { primary: true, disabled: true })}
        ${button('Cancel', 'registration-cancel')}
      </div></div>`;
  }

  function questions(world, section, activity, person, entry, answer) {
    const intent = entry.intent === 'Enroll' ? 'Purchase' : 'Waitlist';
    const title = `${section.name} (${section.id}) for ${person.name} (${intent})`;
    const fields = activity.questions ? panel('Questions', `<div class="questions-fields">
      ${field('question-coaching', 'Are you interested in Coaching?', answer.coaching, 'maxlength="120"')}
      ${field('question-sponsoring', 'Are you interested in Sponsoring a team?', answer.sponsoring, 'maxlength="120"')}
      ${selection('referral', 'How did you hear about our program?', answer.referral, world.referral_options, true)}
    </div>`, 'question-panel', 'panel-body question-body') : '';
    const waiver = activity.waiver ? `<section class="panel">
      <h2 class="panel-heading">Waiver</h2>
      <div class="waiver-copy">${world.waivers[activity.waiver].map(line => `<p>${h(line)}</p>`).join('')}</div>
      <div class="waiver-agreement required">${checkbox('waiver-agreement', 'I agree with the above *', '', answer.agreed)}</div>
    </section>` : '';
    return `<div class="standard-page">
      <h1>${h(title)}</h1><p class="subtitle">${h(title)}</p>
      ${fields}${waiver}
      <div class="panel action-bar">
        ${button('Continue', 'questions-continue', { primary: true, disabled: true })}
        ${button('Cancel', 'registration-cancel')}
      </div></div>`;
  }

  function cartLines(world, sections, roster) {
    return [
      ...world.cart.map(item => ({ ...item, name: sections.get(item.section_id).name, participant: roster.get(item.member_id).name })),
      ...world.balance_selection.map(id => {
        const balance = world.balances.find(item => item.id === id);
        return { id, name: balance.name, participant: roster.get(balance.member_id)?.name || '',
          fee: balance.amount, status: 'Old Balance', section_id: balance.section_id };
      }),
    ];
  }

  function cart(world, rows) {
    const { charges, checkout } = world;
    const body = rows.map(row => {
      const status = row.status === 'Unavailable' ? `Unavailable · ${row.availability}` : row.status;
      return `<tr data-cart-row="${row.id}">
        <td>${button('Remove', null, { action: `data-remove="${row.id}"`, title: `Remove ${row.name}` })}</td>
        <td>${h(row.name)}${row.section_id ? ` (${row.section_id})` : ''} <span class="cart-status" data-status="${row.status}">(${h(status)})</span></td>
        <td>${h(row.participant)}</td><td class="money">${dollars(row.fee)}</td>
        <td class="menu-wrap">
          <div class="menu" id="cart-menu-${row.id}" hidden>
            <button type="button" data-cart-details="${row.id}">Details</button>
          </div>
          <button type="button" class="icon-button" data-menu="cart-menu-${row.id}" aria-expanded="false"
            aria-controls="cart-menu-${row.id}" aria-label="Actions for ${h(row.name)}"><span class="dot-icon" aria-hidden="true">⋮</span></button>
        </td></tr>`;
    }).join('');
    const bodyOrEmpty = body || '<tr><td></td><td colspan="4">Your shopping cart is empty.</td></tr>';
    const table = `<div class="cart-scroll"><table class="cart-table">
      <thead><tr><th class="remove-cell" aria-label="Remove"></th><th>Description</th><th class="name-cell">Name</th>
      <th class="total-cell">Total Fees</th><th class="menu-cell" aria-label="Actions"></th></tr></thead>
      <tbody>${bodyOrEmpty}</tbody>
      <tfoot>
        <tr><td></td><td colspan="2">Grand Total Fees Due</td><td class="money">${dollars(charges.due)}</td><td></td></tr>
        <tr><td></td><td colspan="2">Total Old Balances Not in Shopping Cart</td><td class="money">${dollars(charges.outstanding - charges.old)}</td><td></td></tr>
      </tfoot>
    </table></div>`;
    const error = checkout.status === 'Declined' && checkout.reason === 'section_unavailable'
      && rows.some(row => row.status === 'Unavailable') ? checkout.message : '';
    const balancesAvailable = world.balances.length > world.balance_selection.length;
    return `<div class="standard-page"><h1>Shopping Cart</h1>
      ${panel('Shopping Cart', table, 'cart-panel', 'cart-body')}
      ${error ? `<p class="inline-warning" role="status">${h(error)}</p>` : ''}
      <div class="panel action-bar">
        ${button('Proceed To Checkout', 'proceed-checkout', { primary: true, size: 'extra-long', disabled: !rows.length })}
        ${button('Continue Shopping', 'continue-shopping', { size: 'long' })}
        ${button('Pay Old Balances', 'pay-balances', { size: 'long', disabled: !balancesAvailable })}
        ${button('Empty Cart', 'empty-cart', { disabled: !rows.length })}
      </div></div>`;
  }

  const billingFields = [
    ['name', 'Billing Name', 'maxlength="80"'],
    ['street', 'Street Address', 'maxlength="100"'],
    ['city', 'City', 'maxlength="60"'],
    ['state', 'State', 'maxlength="2"'],
    ['postal', 'ZIP Code', 'maxlength="10" inputmode="numeric"'],
  ];

  function checkout(world, form) {
    const { charges, checkout: attempt } = world;
    const amount = `<dl class="charge-lines">
      <div><dt>New Charges In Shopping Cart:</dt><dd>${dollars(charges.new)}</dd></div>
      <div><dt>Old Balances In Shopping Cart:</dt><dd>${dollars(charges.old)}</dd></div>
      <div><dt>Total Balance for household:</dt><dd>${dollars(charges.total)}</dd></div>
      <div><dt>Amount To Be Paid Today:</dt><dd class="amount-today">${dollars(charges.due)}</dd></div>
    </dl>`;
    const processing = attempt.status === 'Authorizing';
    const paymentPanel = charges.due && !processing ? panel(
      'The Following Information is Required to Complete Your Transaction',
      `${selection('payment-method', 'Using This Payment Method:', form.method, ['Credit Card Web', 'eCheck'], true)}
      <div class="payment-grid">${billingFields.map(([key, label, attributes]) =>
        field(`billing-${key}`, label, form.billing[key], attributes, true)).join('')}</div>
      ${paymentFields(world, form)}`, 'payment-required'
    ) : '';
    const failed = attempt.status === 'Declined' && attempt.reason === 'payment_declined';
    const footer = processing ? `<p class="processing" role="status">${h(attempt.message)}</p>` : `<div class="checkout-footer">
      ${checkbox('payment-verified', "I'm not a robot", '', form.verified, 'checkout-verify')}
      <p>Click 'Continue' to initiate the payment authorization process and generate a confirmation receipt.</p>
      <div class="checkout-actions">
        ${button('Continue', 'checkout-continue', { primary: true, disabled: true })}
        ${button('Back To Cart', 'back-to-cart')}
      </div>
    </div>`;
    return `<div class="standard-page checkout-page"><h1>Checkout</h1>
      ${panel('Summary of Charges', amount, 'summary-panel', 'charge-summary')}
      ${failed ? `<p class="inline-warning" role="status">${h(attempt.message)}</p>` : ''}
      ${paymentPanel}${footer}
    </div>`;
  }

  function paymentFields(world, form) {
    const values = form.payment;
    const expiry = `12/${String(Math.min(2099, new Date(world.clock.now * 1000).getUTCFullYear() + 3)).slice(-2)}`;
    if (form.method === 'eCheck') {
      return `<div class="credentials echeck">
        ${field('payment-routing', 'Routing Number', values.routing, 'maxlength="14" inputmode="numeric"', true)}
        ${field('payment-account', 'Account Number', values.account, 'maxlength="23" inputmode="numeric"', true)}
      </div>
      <p class="payment-hint">Practice payment details · Routing 110000000 · Account 0002468024</p>`;
    }
    return `<div class="credentials">
      ${field('payment-number', 'Card Number', values.number, 'maxlength="27" inputmode="numeric"', true)}
      ${field('payment-expiration', 'Expiration (MM/YY)', values.expiration, 'maxlength="5" inputmode="numeric"', true)}
      ${field('payment-security', 'Security Code', values.security, 'maxlength="4" inputmode="numeric"', true)}
    </div>
    <p class="payment-hint">Practice payment details · Card 4242 4242 4242 4242 · Expiration ${expiry} · Security code 123</p>`;
  }

  function receipt(item) {
    if (!item) return '<div class="standard-page"><h1>Confirmation Receipt</h1><p>No receipt is available.</p></div>';
    const meta = `<dl class="receipt-meta">
      <div><dt>Receipt</dt><dd>${h(item.id)}</dd></div>
      <div><dt>Date and Time</dt><dd>${date(item.at)} · ${clock(item.at)}</dd></div>
      <div><dt>Payment Method</dt><dd>${h(item.method)}</dd></div>
      <div><dt>Total Paid</dt><dd>${dollars(item.total)}</dd></div>
    </dl>`;
    const table = `<div class="data-scroll"><table class="receipt-table">
      <thead><tr><th>Description</th><th class="member-cell">Name</th><th class="status-cell">Status</th><th class="total-cell">Total Fees</th></tr></thead>
      <tbody>${item.lines.map(line => `
        <tr><td>${h(line.section_name)}${line.section_id && !line.balance_id ? ` (${line.section_id})` : ''}</td>
          <td>${h(line.member_name ?? '')}</td>
          <td class="status-text">${h(line.status)}${line.position === null ? '' : ` · #${line.position}`}</td>
          <td class="money">${dollars(line.fee)}</td></tr>`).join('')}</tbody>
    </table></div>`;
    return `<div class="standard-page"><h1>Confirmation Receipt</h1>
      ${panel('Transaction Summary', meta, '', 'receipt-summary')}
      ${panel('Registration and Payment', table)}
      <div class="panel action-bar">
        ${button('Continue Shopping', 'continue-shopping', { primary: true, size: 'long' })}
        ${button('Save Receipt', 'save-receipt', { size: 'long' })}
      </div></div>`;
  }

  function history(world, page) {
    const pageLength = 7;
    const first = page * pageLength;
    const last = Math.min(first + pageLength, world.receipts.length);
    const entries = world.receipts.slice(first, last).map(item => `
      <tr><td>${h(item.id)}</td><td>${date(item.at)}</td><td>${h(item.method)}</td><td>${dollars(item.total)}</td>
        <td>${button('View Receipt', null, { action: `data-receipt="${h(item.id)}"` })}</td></tr>`).join('');
    return `<div class="standard-page"><h1>Receipt History</h1><section class="panel history-panel">
      <div class="panel-heading"><span>Showing receipts ${first + 1}–${last} of ${world.receipts.length}</span>
        <div class="pager">${paging('receipt', page, Math.ceil(world.receipts.length / pageLength))}</div></div>
      <div class="panel-body"><table class="history-table"><thead><tr><th>Receipt</th><th>Date</th><th>Payment Method</th>
        <th class="history-total">Total Paid</th><th class="history-action" aria-label="Actions"></th></tr></thead>
        <tbody>${entries}</tbody></table></div>
    </section></div>`;
  }

  function registrations(world, roster) {
    const body = world.registrations.map(row => `
      <tr><td>${h(row.section_name)} (${row.section_id})</td><td>${h(roster.get(row.member_id).name)}</td>
        <td class="status-text">${row.status}${row.position === null ? '' : ` · #${row.position}`}</td><td></td></tr>`).join('')
      || '<tr><td colspan="4">No current activity registrations.</td></tr>';
    const table = `<div class="data-scroll"><table class="receipt-table">
      <thead><tr><th>Description</th><th class="member-cell">Name</th><th class="status-cell">Status</th><th class="total-cell"></th></tr></thead>
      <tbody>${body}</tbody></table></div>`;
    return `<div class="standard-page"><h1>Activity Registrations</h1>${panel('Current Registrations', table)}</div>`;
  }

  function modalFrame(title, contents, footer) {
    return `<div class="modal-scrim"><section class="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      <header><h2 id="modal-title" tabindex="-1">${h(title)}</h2></header>
      <div class="modal-copy">${contents}</div><p id="modal-error" class="modal-error" role="alert" hidden></p>
      <div class="modal-actions">${footer}</div>
    </section></div>`;
  }

  function modal(kind, info) {
    const close = button('Close', 'modal-close');
    const cancel = button('Cancel', 'modal-close');
    if (kind === 'contact') {
      return modalFrame('Contact Us', `<p>Wrenfield Recreation Office</p>
        <p>Telephone (503) 555-0142</p><p>recreation@wrenfield.example</p>
        <p>Office hours Monday–Friday, 8:00 am–5:00 pm</p>`, close);
    }
    if (kind === 'empty') {
      return modalFrame('Empty Cart', '<p>Remove all items from your shopping cart?</p>',
        button('Empty Cart', 'confirm-empty', { primary: true }) + cancel);
    }
    if (kind === 'balances') {
      const rows = info.map(balance => `<div class="modal-balance">
        ${checkbox(`balance-${balance.id}`, balance.name, `data-balance="${balance.id}"`)}
        <strong>${dollars(balance.amount)}</strong></div>`).join('');
      return modalFrame('Pay Old Balances', rows,
        button('Continue', 'confirm-balances', { primary: true, disabled: true }) + cancel);
    }
    return modalFrame('Item Details', `<dl class="details-grid">
      <dt>Description</dt><dd>${h(info.name)}${info.section_id ? ` (${info.section_id})` : ''}</dd>
      <dt>Name</dt><dd>${h(info.participant)}</dd><dt>Status</dt><dd>${h(info.status)}</dd>
      <dt>Total Fees</dt><dd>${dollars(info.fee)}</dd>
    </dl>`, close);
  }

  window.WrenViews = {
    home, search, family, questions, cart, checkout, receipt, history, registrations, modal,
    cartLines, activityCards, tray, paging, sectionPicker, filterOptions, pageSize,
    dollars, clock, hour, date,
  };
})();

(function () {
  const CFG = window.APP_CONFIG || {};
  const CATEGORIES = ['Wszystko', 'Elektronika', 'RTV i AGD', 'Dom', 'Ogród i narzędzia', 'Moda', 'Dzieci',
    'Sport i turystyka', 'Motoryzacja', 'Zdrowie i uroda', 'Spożywcze', 'Gry i konsole',
    'Książki i multimedia', 'Zwierzęta', 'Podróże i rozrywka', 'Inne'];
  const state = { min: 25, category: 'Wszystko', sort: 'discount', q: '', sources: null, allSources: [], user: null, open: null };
  const $ = (id) => document.getElementById(id);
  const configured = CFG.SUPABASE_URL && CFG.SUPABASE_URL.startsWith('http') && CFG.SUPABASE_ANON_KEY && !CFG.SUPABASE_ANON_KEY.startsWith('WKLEJ');
  const sb = configured && window.supabase ? window.supabase.createClient(CFG.SUPABASE_URL, CFG.SUPABASE_ANON_KEY) : null;

  function el(tag, props, children) {
    const n = document.createElement(tag);
    if (props) for (const k in props) {
      if (k === 'class') n.className = props[k];
      else if (k === 'text') n.textContent = props[k];
      else if (k.startsWith('on')) n.addEventListener(k.slice(2), props[k]);
      else n.setAttribute(k, props[k]);
    }
    (children || []).forEach((c) => c && n.appendChild(c));
    return n;
  }
  const money = (v) => v == null ? '' : Number(v).toLocaleString('pl-PL', { minimumFractionDigits: v % 1 ? 2 : 0, maximumFractionDigits: 2 }) + ' zł';
  function ago(iso) {
    if (!iso) return '';
    const s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (s < 3600) return Math.max(1, Math.round(s / 60)) + ' min temu';
    if (s < 86400) return Math.round(s / 3600) + ' godz. temu';
    return Math.round(s / 86400) + ' dni temu';
  }
  const stars = (n) => '★'.repeat(n) + '☆'.repeat(5 - n);
  const safeUrl = (u) => (typeof u === 'string' && /^https?:\/\//i.test(u)) ? u : '#';
  function niceError(e) {
    const m = (e && e.message) || '';
    if (/already registered|already been registered/i.test(m)) return 'Konto z tym e-mailem już istnieje.';
    if (/invalid login/i.test(m)) return 'Nieprawidłowy e-mail lub hasło.';
    if (/password/i.test(m) && /6|8|short|weak/i.test(m)) return 'Hasło jest za krótkie (min. 8 znaków).';
    if (/rate limit|too many/i.test(m)) return 'Za dużo prób. Spróbuj za kilka minut.';
    if (/Poczekaj/i.test(m) || /Zaloguj/i.test(m)) return m;
    if (/confirm/i.test(m)) return 'Potwierdź adres e-mail (sprawdź skrzynkę).';
    return m || 'Coś poszło nie tak. Spróbuj ponownie.';
  }

  // ---------- filtry ----------
  function renderCats() {
    const box = $('cats'); box.textContent = '';
    CATEGORIES.forEach((c) => box.appendChild(el('button', {
      type: 'button', text: c, class: c === state.category ? 'on' : '',
      onclick: () => { state.category = c; renderCats(); load(); }
    })));
  }
  function renderSources() {
    const box = $('sources'); box.textContent = '';
    state.allSources.forEach((s) => {
      const cb = el('input', { type: 'checkbox' });
      cb.checked = !state.sources || state.sources.has(s);
      cb.addEventListener('change', () => {
        const set = new Set(state.sources || state.allSources);
        cb.checked ? set.add(s) : set.delete(s);
        state.sources = set.size === state.allSources.length ? null : set;
        load();
      });
      box.appendChild(el('label', null, [cb, el('span', { text: s })]));
    });
  }

  // ---------- oferty ----------
  let timer;
  function load() { clearTimeout(timer); timer = setTimeout(doLoad, 150); }

  async function doLoad() {
    const empty = $('empty'), grid = $('grid');
    if (!sb) {
      $('count').textContent = '';
      empty.hidden = false;
      empty.textContent = 'Strona nie jest jeszcze połączona z bazą danych (uzupełnij plik config.js).';
      grid.textContent = '';
      return;
    }
    const cutoff = new Date(Date.now() - (CFG.MAX_AGE_DAYS || 3) * 86400000).toISOString();
    let q = sb.from('deals').select('*, opinions(count)')
      .gte('discount', state.min).gte('last_seen', cutoff).limit(60);
    if (state.category !== 'Wszystko') q = q.eq('category', state.category);
    if (state.q) q = q.ilike('title', '%' + state.q.replace(/[%_,()]/g, ' ') + '%');
    if (state.sources) q = q.in('source', [...state.sources]);
    if (state.sort === 'new') q = q.order('first_seen', { ascending: false });
    else if (state.sort === 'price') q = q.order('price', { ascending: true });
    else if (state.sort === 'votes') q = q.order('votes', { ascending: false }).order('discount', { ascending: false });
    else q = q.order('discount', { ascending: false }).order('votes', { ascending: false });
    const { data, error } = await q;
    if (error) { $('count').textContent = 'Nie udało się pobrać ofert.'; return; }
    const deals = (data || []).map((d) => Object.assign(d, { opinion_count: d.opinions && d.opinions[0] ? d.opinions[0].count : 0 }));
    $('count').textContent = 'Pokazano ' + deals.length + ' ofert, rabat od ' + state.min + '%';
    empty.hidden = deals.length > 0;
    empty.textContent = 'Brak ofert dla tych filtrów. Obniż próg rabatu, zmień kategorię albo wróć za kilka minut.';
    grid.textContent = '';
    deals.forEach((d) => grid.appendChild(card(d)));
  }

  async function loadSources() {
    if (!sb) return;
    const { data } = await sb.from('deals').select('source').order('first_seen', { ascending: false }).limit(500);
    state.allSources = [...new Set((data || []).map((r) => r.source))].sort();
    renderSources();
  }

  const ICON = '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#0B6B43" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7l9-4 9 4-9 4-9-4z"/><path d="M3 7v10l9 4 9-4V7"/><path d="M12 11v10"/></svg>';

  function card(d) {
    const thumb = el('div', { class: 'thumb' });
    if (/^https?:\/\//i.test(d.image || '')) thumb.appendChild(el('img', { src: d.image, alt: '', loading: 'lazy', referrerpolicy: 'no-referrer' }));
    else thumb.innerHTML = ICON;

    const panel = el('div', { class: 'panel' + (state.open === d.id ? ' open' : '') });
    const toggle = el('button', {
      type: 'button', class: 'btn-op', 'aria-expanded': state.open === d.id ? 'true' : 'false',
      text: (state.open === d.id ? 'Ukryj opinie' : 'Opinie') + ' (' + d.opinion_count + ')',
      onclick: () => {
        const open = state.open !== d.id;
        state.open = open ? d.id : null;
        document.querySelectorAll('.panel.open').forEach((p) => p.classList.remove('open'));
        document.querySelectorAll('.btn-op').forEach((b) => { b.setAttribute('aria-expanded', 'false'); b.textContent = b.textContent.replace('Ukryj opinie', 'Opinie'); });
        if (open) { toggle.setAttribute('aria-expanded', 'true'); toggle.textContent = 'Ukryj opinie (' + d.opinion_count + ')'; panel.classList.add('open'); fillPanel(panel, d); }
      }
    });
    if (state.open === d.id) fillPanel(panel, d);

    const tags = el('div', { class: 'tags' }, [
      d.votes > 0 ? el('span', { class: 'tag tag-comm', text: 'Społeczność: ' + d.votes + ' głosów' }) : null,
      el('span', { class: 'tag tag-src', text: d.source }),
      el('span', { class: 'ago', text: ago(d.published || d.first_seen) })
    ]);

    return el('div', { class: 'card' }, [
      el('div', { class: 'card-top' }, [thumb, el('div', { class: 'badge', text: '-' + d.discount + '%' })]),
      el('div', { class: 'title', text: d.title }),
      el('div', { class: 'prices' }, [el('span', { class: 'price', text: money(d.price) }), el('span', { class: 'old', text: money(d.old_price) })]),
      el('div', { class: 'meta' }, [
        d.merchant ? el('span', null, [document.createTextNode('Sklep: '), el('b', { text: d.merchant }), el('br')]) : null,
        document.createTextNode('Cena regularna wg ogłoszenia: ' + money(d.old_price))
      ]),
      tags, toggle, panel,
      el('a', { class: 'btn-go', href: safeUrl(d.url), target: '_blank', rel: 'noopener nofollow', text: 'Przejdź do oferty' })
    ]);
  }

  async function fillPanel(panel, d) {
    panel.textContent = '';
    const inner = el('div', { class: 'panel-in' });
    panel.appendChild(inner);
    let ops = [];
    try {
      const r = await sb.from('opinions').select('stars,text,nick,created').eq('deal_id', d.id).order('created', { ascending: false }).limit(3);
      ops = r.data || [];
    } catch (e) { /* pusto */ }
    if (!ops.length) inner.appendChild(el('div', { class: 'op-text', text: 'Brak opinii. Dodaj pierwszą.' }));
    ops.forEach((o) => inner.appendChild(el('div', null, [
      el('div', { class: 'op-head' }, [el('b', { text: o.nick }), el('span', { text: ago(o.created) })]),
      el('div', { class: 'stars', 'aria-label': 'Ocena ' + o.stars + ' na 5', text: stars(o.stars) }),
      el('div', { class: 'op-text', text: o.text })
    ])));
    if (state.user) {
      const ta = el('textarea', { id: 'op-text-' + d.id, rows: '3', maxlength: '1000', placeholder: 'Napisz, jak wyglądał zakup' });
      const sel = el('select', { 'aria-label': 'Ocena' }, [5, 4, 3, 2, 1].map((n) => el('option', { value: n, text: stars(n) })));
      const msg = el('div', { class: 'op-text' });
      inner.appendChild(el('div', { class: 'op-form' }, [
        el('label', { for: 'op-text-' + d.id, text: 'Twoja opinia' }), sel, ta,
        el('button', { type: 'button', class: 'btn-sm', text: 'Dodaj opinię', onclick: async () => {
          const { error } = await sb.from('opinions').insert({ deal_id: d.id, stars: Number(sel.value), text: ta.value });
          if (error) { msg.textContent = niceError(error); return; }
          d.opinion_count += 1; fillPanel(panel, d);
        } }), msg
      ]));
    } else {
      inner.appendChild(el('button', { type: 'button', class: 'btn-login-op', text: 'Zaloguj się, aby dodać opinię', onclick: () => openModal('login') }));
    }
  }

  // ---------- konto ----------
  let mode = 'login';
  function openModal(m) {
    mode = m;
    const reg = m === 'register';
    $('m-title').textContent = reg ? 'Załóż konto' : 'Zaloguj się';
    $('m-submit').textContent = reg ? 'Zarejestruj się' : 'Zaloguj się';
    $('m-switch-text').textContent = reg ? 'Masz już konto?' : 'Nie masz konta?';
    $('m-switch').textContent = reg ? 'Zaloguj się' : 'Zarejestruj się';
    $('m-nick-row').hidden = !reg;
    $('m-pass').autocomplete = reg ? 'new-password' : 'current-password';
    $('m-error').hidden = true;
    $('modal').hidden = false;
    (reg ? $('m-nick') : $('m-mail')).focus();
  }
  const closeModal = () => { $('modal').hidden = true; };
  function setUser(user) {
    state.user = user;
    const nick = user ? ((user.user_metadata && user.user_metadata.nick) || user.email) : null;
    $('auth-out').hidden = !!user; $('auth-in').hidden = !user;
    if (nick) $('nick').textContent = nick;
  }
  function showError(msg) { $('m-error').textContent = msg; $('m-error').hidden = false; }

  $('btn-login').onclick = () => openModal('login');
  $('btn-register').onclick = () => openModal('register');
  $('m-close').onclick = closeModal;
  $('modal').addEventListener('click', (e) => { if (e.target === $('modal')) closeModal(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('modal').hidden) closeModal(); });
  $('m-switch').onclick = () => openModal(mode === 'login' ? 'register' : 'login');
  $('m-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!sb) { showError('Strona nie jest jeszcze połączona z bazą danych.'); return; }
    const email = $('m-mail').value.trim(), password = $('m-pass').value;
    if (mode === 'register') {
      const nick = $('m-nick').value.trim();
      if (!/^[\w.\-]{3,24}$/.test(nick)) { showError('Nazwa użytkownika: 3–24 znaki (litery, cyfry, _ . -).'); return; }
      if (password.length < 8) { showError('Hasło jest za krótkie (min. 8 znaków).'); return; }
      const { data, error } = await sb.auth.signUp({ email, password, options: { data: { nick } } });
      if (error) { showError(niceError(error)); return; }
      if (!data.session) { showError('Konto utworzone. Potwierdź adres e-mail (sprawdź skrzynkę), potem zaloguj się.'); return; }
    } else {
      const { error } = await sb.auth.signInWithPassword({ email, password });
      if (error) { showError(niceError(error)); return; }
    }
    closeModal();
  });
  $('btn-logout').onclick = async () => { if (sb) await sb.auth.signOut(); };

  // ---------- start ----------
  $('disc').addEventListener('input', (e) => { state.min = Number(e.target.value); $('disc-val').textContent = state.min + '%'; load(); });
  $('sort').addEventListener('change', (e) => { state.sort = e.target.value; load(); });
  $('q').addEventListener('input', (e) => { state.q = e.target.value.trim(); load(); });
  // wyszukiwarka i suwak zawsze działają; opinie i konta wymagają Supabase

  renderCats();
  setUser(null);
  if (sb) {
    sb.auth.getSession().then(({ data }) => setUser(data.session ? data.session.user : null));
    sb.auth.onAuthStateChange((_evt, session) => { setUser(session ? session.user : null); doLoad(); });
  }
  loadSources();
  doLoad();
  setInterval(doLoad, 5 * 60 * 1000);
})();

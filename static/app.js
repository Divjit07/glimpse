'use strict';
// Glimpse front end. The URL holds the whole state (?p client, q, label, person, file, t, view), so any view can be
// linked, reloaded, or opened directly by Claude.

const $ = (sel, root = document) => root.querySelector(sel);
const KIND = { custom: 'Yours', use: 'Offer', about: 'Shows', shot: 'Shot', format: 'Format', sound: 'Sound', people: 'People', year: 'Filmed' };
// One colour per kind of label, the same on tiles, filters, the clip panel and the Labels page.
const HUE = { custom: 'yours', use: 'offer', about: 'shows', shot: 'shot', year: 'filmed', format: 'details', sound: 'details', people: 'details' };
const TILE_ROWS = [['offer', 'Offer', ['use']], ['yours', 'Yours', ['custom']], ['shows', 'Shows', ['about']],
  ['shot', 'Shot', ['shot']], ['filmed', 'Filmed', ['year']], ['details', 'Details', ['format', 'sound', 'people']]];
const ROW_TAGS = 3;  // tags in a tile row before "+N"
const KIND_ORDER = Object.keys(KIND);
const AI = new Set(['about', 'shot']);
const FACTS = ['format', 'sound', 'people', 'year', 'use'];
const FILE_KIND = { video: 'Video', image: 'Photo', audio: 'Audio' };
const KEYS = ['p', 'view', 'show', 'only', 'sort', 'like', 'q', 'label', 'person', 'file', 't', 'take', 'to'];
const ONLY = [['', 'All'], ['A', 'A-roll'], ['B', 'B-roll'], ['yes', 'Ready'], ['voiceover', 'Picture only'], ['no', 'Not usable'], ['unchecked', 'Not checked']];
// A take's verdict (checks.py): ready to use; good picture but words you can't make out (use it under a voiceover); not usable.
const VERDICT = { ready: 'Ready', voiceover: 'Picture only', no: 'Not usable' };
const CHECKS = [['eyes', 'Eyes on the lens', 'A'], ['focus', 'Faces sharp', 'AB'], ['clear', 'Words clear', 'A']];
const WHY = [['eyes', 'Eyes off the lens'], ['focus', 'Out of focus'], ['sound', 'Can’t hear the words'], ['other', 'Something else']];
const VIEWS = ['library', 'upload', 'labels', 'new'];
const reduceQ = matchMedia('(prefers-reduced-motion: reduce)');
const lang = new Intl.DisplayNames(['en'], { type: 'language' });

let labels = [], people = [], results = [], byId = new Map(), lib = null;
let lastKey = null, openId = null, openKey = null, openFile = null, booted = false, searchSeq = 0;
let clients = [], shownP = null, pollTimer = null;

// ---------- small helpers ----------
function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else if (k === 'class') n.className = v;
    else if (k === 'value') n.value = v;
    else n.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat(Infinity)) if (kid != null && kid !== false) n.append(kid.nodeType ? kid : String(kid));
  return n;
}
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', 'i'); svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', '#i-' + name); svg.append(use);
  return svg;
}
const clock = s => { s = Math.max(0, Math.floor(s || 0)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
const pct = v => Math.round(v * 100) + '%';
const stem = name => name.replace(/\.[^.]+$/, '').trim();
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const enc = encodeURIComponent;
const current = () => clients.find(c => c.slug === shownP) || null;
const dataSrc = rel => `/data/${enc(shownP)}/${rel}`;  // previews and face crops, from this client's library
const mediaSrc = id => `/media/${id}?p=${enc(shownP)}`;
const takeSrc = id => `/take/${id}?p=${enc(shownP)}`;  // a take's own full-quality cut
const home = path => path.replace(/^\/Users\/[^/]+/, '~');

async function api(url, opts = {}) {
  if (shownP && url.startsWith('/api/') && !url.startsWith('/api/projects')) url += (url.includes('?') ? '&' : '?') + 'p=' + enc(shownP);
  const init = { method: opts.method || 'GET' };
  if (opts.body) { init.headers = { 'Content-Type': 'application/json' }; init.body = JSON.stringify(opts.body); }
  const r = await fetch(url, init);
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = typeof j.detail === 'string' ? j.detail : (j.detail?.[0]?.msg || msg); } catch { /* keep statusText */ }
    throw Object.assign(new Error(msg), { status: r.status });
  }
  return r.json();
}

// ---------- motion: GSAP when present, resting under reduced motion ----------
const full = () => !!window.gsap && !reduceQ.matches;
function enter(inner) {
  if (!window.gsap || !booted) return;
  if (!full()) { gsap.fromTo(inner, { opacity: 0 }, { opacity: 1, duration: .15 }); return; }
  gsap.fromTo(inner, { opacity: 0, x: 16 }, { opacity: 1, x: 0, duration: .32, ease: 'power3.out', clearProps: 'transform' });
  // the label prints: each share fills to its real value, strongest first
  const bars = inner.querySelectorAll('.meter i');
  if (bars.length) gsap.fromTo(bars, { scaleX: 0 }, { scaleX: (i, t) => +t.dataset.v, duration: .6, ease: 'power3.out', stagger: .05, delay: .12 });
}
function flash(node) {
  if (!node || !full()) return;
  const rgb = getComputedStyle(document.documentElement).getPropertyValue('--amber-tint').match(/\w\w/g).map(h => parseInt(h, 16)).join(',');
  gsap.fromTo(node, { backgroundColor: `rgb(${rgb})` }, { backgroundColor: `rgba(${rgb},0)`, duration: 1.2, ease: 'power2.out', clearProps: 'backgroundColor' });
}

// ---------- state in the URL ----------
function readState() {
  const p = new URLSearchParams(location.search);
  return Object.fromEntries(KEYS.map(k => [k, p.get(k) || '']));
}
function href(changes) {
  const s = { ...readState(), ...changes }, p = new URLSearchParams();
  for (const k of KEYS) if (s[k]) p.set(k, s[k]);
  const qs = p.toString();
  return '/' + (qs ? '?' + qs : '');
}
function go(changes, { replace = false, focus = false } = {}) {
  history[replace ? 'replaceState' : 'pushState'](null, '', href(changes));
  route({ focus });
}

async function route({ focus = false } = {}) {
  let s = readState();
  if (s.view !== 'new' && !clients.some(c => c.slug === s.p)) {  // no client in the address: the last one used, else the first
    const last = localStorage.getItem('glimpse-client');
    const p = (clients.find(c => c.slug === last) || clients[0])?.slug;
    history.replaceState(null, '', p ? href({ p }) : href({ p: '', view: 'new' }));
    s = readState();
  }
  if (s.p && s.p !== shownP) await switchClient(s.p);
  const view = VIEWS.includes(s.view) ? s.view : 'library';
  document.body.dataset.view = view;
  for (const v of VIEWS) $('#' + v).hidden = v !== view;
  for (const a of document.querySelectorAll('.views a')) {
    a.href = href({ view: a.dataset.view === 'library' ? '' : a.dataset.view, file: '', t: '' });
    if (a.dataset.view === view) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
  renderClients();
  if (document.activeElement !== $('#q')) $('#q').value = s.q;
  if (view === 'new') {
    setPanelOpen(false); noFile();
    document.title = 'New client · Glimpse';
    if (focus || !clients.length) $('#new-client input[name="name"]').focus();
    return;
  }
  if (!lib) await loadLib();
  renderSide(s);
  if (view === 'labels') renderLabels();
  else if (view === 'upload') renderUpload();
  else {
    renderTakebar(s);
    const key = [s.q, s.label, s.person, s.show, s.only, s.sort, s.like].join('\u0000');
    if (key !== lastKey) { lastKey = key; runSearch(s); } else markOpen(s);
  }
  setPanelOpen(!!s.file);
  if (s.file) await showFile(s.file, s, focus); else noFile();
  document.title = [openFile && s.file ? stem(openFile.name) : view === 'labels' ? 'Labels' : view === 'upload' ? 'Upload' : s.q, current()?.name, 'Glimpse'].filter(Boolean).join(' · ');
}

// ---------- footage: filters, search, grid ----------
function renderFilters(s) {
  const n = lib?.files || Math.max(1, ...labels.map(l => l.files));
  const kids = [];
  for (const kind of KIND_ORDER) {
    const ls = labels.filter(l => l.kind === kind && l.files > 0).sort((a, b) => b.files - a.files);
    if (!ls.length) continue;
    kids.push(el('div', { class: 'fgroup', role: 'group', 'aria-labelledby': 'g-' + kind, 'data-c': HUE[kind] },
      el('h3', { class: 'gname', id: 'g-' + kind }, KIND[kind]),
      el('ul', {}, ls.map(l => {
        const on = s.label.toLowerCase() === l.tag.toLowerCase();
        return el('li', {}, el('button', { type: 'button', class: 'frow', 'aria-pressed': String(on),
          onclick: () => go({ label: on ? '' : l.tag, t: '', view: '' }) },
          el('span', { class: 'nm' }, l.tag),
          el('span', { class: 'meter', 'aria-hidden': 'true' }, el('i', { style: `--v:${l.files / n}` })),
          el('span', { class: 'n' }, String(l.files), el('span', { class: 'sr' }, l.files === 1 ? ' file' : ' files'))));
      }))));
  }
  if (people.length) {
    kids.push(el('div', { class: 'fgroup', role: 'group', 'aria-labelledby': 'g-faces' },
      el('h3', { class: 'gname', id: 'g-faces' }, 'Faces'),
      el('div', { class: 'faces' }, people.map(p => {
        const on = s.person === String(p.id), name = p.name || `Person ${p.id}`;
        return el('button', { type: 'button', class: 'face', 'aria-pressed': String(on), title: name,
          'aria-label': `${name}, ${plural(p.files, 'file')}`, onclick: () => go({ person: on ? '' : String(p.id), t: '', view: '' }) },
          el('img', { src: dataSrc(p.crop), alt: '' }));
      }))));
  }
  $('#filters').replaceChildren(...kids);
  const active = [s.label, s.person].filter(Boolean).length;
  $('#filters-toggle').textContent = active ? `Filters (${active} on)` : 'Filters';
  $('#side-toggle').toggleAttribute('data-filtering', active > 0);
  paintSide();
}

// The sidebar: what is in the library, its labels as filters, and where to change them.
function renderSide(s) {
  $('#side-h').textContent = current()?.name || 'Your library';
  $('#lib-meta').textContent = lib ? [plural(lib.files, 'file'), lib.videos && plural(lib.videos, 'video'),
    lib.photos && plural(lib.photos, 'photo'), lib.audio && `${lib.audio} audio`,
    lib.seconds && `${clock(lib.seconds)} of footage`].filter(Boolean).join(' · ') : '';
  renderFilters(s);
  const count = test => labels.filter(l => test(l.kind)).length;
  $('#side-foot').replaceChildren(
    lib ? el('dl', { class: 'specs' }, spec('People', String(lib.people)), spec('Labels', String(labels.length))) : null,
    el('p', { class: 'meta' }, `${count(k => AI.has(k))} labels found by looking, ${count(k => FACTS.includes(k))} read from the files, `
      + `${count(k => k === 'custom')} added by you.`),
    s.view === 'labels' ? null : el('a', { class: 'btn quiet', href: href({ view: 'labels', file: '', t: '' }) }, 'Manage labels'));
}
async function loadLib() { try { lib = await api('/api/library'); } catch { lib = null; } }

async function runSearch(s) {
  const seq = ++searchSeq, grid = $('#grid');
  grid.setAttribute('aria-busy', 'true');
  const ghostTimer = grid.children.length ? null : setTimeout(() => grid.replaceChildren(...ghosts()), 150);
  try {
    const p = new URLSearchParams();
    if (s.q) p.set('q', s.q);
    if (s.label) p.set('tag', s.label);
    if (s.person) p.set('person', s.person);
    const takes = s.show === 'takes';
    if (takes && s.only) p.set(/^[AB]$/.test(s.only) ? 'kind' : 'use', s.only);
    if (takes && s.sort) p.set('sort', s.sort);
    if (takes && s.like) p.set('like', s.like);
    const items = await api((takes ? '/api/takes?' : '/api/search?') + p);
    if (seq !== searchSeq) return;
    results = items; byId = takes ? new Map() : new Map(items.map(it => [String(it.id), it]));
    renderGrid(readState());
  } catch (e) {
    if (seq !== searchSeq) return;
    grid.replaceChildren(); $('#count').value = '';
    notice(`Glimpse is not answering (${e.message}). Check that `, el('code', {}, 'uv run glimpse.py serve'), ' is still running, then reload.');
  } finally {
    clearTimeout(ghostTimer);
    if (seq === searchSeq) grid.removeAttribute('aria-busy');
  }
}

function ghosts() {
  return Array.from({ length: 10 }, () => el('li', { class: 'ghost', 'aria-hidden': 'true' },
    el('div', { class: 'plate' }, el('span', { class: 'frame' }), el('span', { class: 'cap' }, '–'))));
}

function notice(...parts) {
  const n = $('#notice');
  n.hidden = !parts.length;
  n.replaceChildren(...parts);
}

function renderGrid(s) {
  const takes = s.show === 'takes', grid = $('#grid'), nodes = results.map(it => (takes ? takeCard : card)(it, s));
  const moments = s.q && !takes ? results.reduce((sum, it) => sum + (it.moments?.length || 0), 0) : 0;
  $('#count').value = results.length ? [plural(results.length, takes ? 'take' : 'file'), moments && plural(moments, 'moment')].filter(Boolean).join(' · ') : '';
  if (results.length) notice();
  else if (!s.q && !s.label && !s.person) notice(`No footage for ${current()?.name || 'this client'} yet. `, el('a', { href: href({ view: 'upload' }) }, 'Upload the shoot'), ' and Glimpse indexes it by itself.');
  else notice(`Nothing matches${s.q ? ` “${s.q}”` : ''}${s.label ? ` with the label “${s.label}”` : ''}${s.person ? ' with that person' : ''}. `,
    s.q ? 'Try fewer words, or describe what is in the shot. ' : '', el('a', { href: '/' }, 'Show all footage'));

  const canFlip = full() && window.Flip && booted && grid.children.length && !grid.querySelector('.ghost');
  const state = canFlip ? Flip.getState([...grid.children]) : null;
  grid.replaceChildren(...nodes);
  if (state) {
    Flip.from(state, { targets: [...grid.children], duration: .45, ease: 'power3.out',
      onEnter: els => gsap.fromTo(els, { opacity: 0, y: 12 }, { opacity: 1, y: 0, duration: .35, ease: 'power3.out', stagger: { amount: .2 } }) });
  } else if (window.gsap && booted && nodes.length) gsap.fromTo(nodes, { opacity: 0 }, { opacity: 1, duration: .2 });
}

function card(it, s) {
  const m = it.moments || [], said = m.find(x => x.why === 'said');
  let hit = null;
  if (s.q && said) hit = el('span', { class: 'hit' }, el('b', {}, clock(said.t)), ` said “${said.text}”`);
  else if (s.q && m.length) hit = el('span', { class: 'hit' }, el('b', {}, m.map(x => clock(x.t)).join(', ')), m.length > 1 ? ' look closest' : ' looks closest');
  const t = s.q && it.t ? String(+it.t.toFixed(1)) : '';
  const res = resClass(it.kind, it.specs), tech = techLine(it);
  return el('li', { 'data-flip-id': 'f' + it.id },
    el('a', { class: 'plate', href: href({ file: String(it.id), t, take: '', to: '', view: '' }), 'data-id': it.id, 'aria-current': s.file === String(it.id) ? 'true' : null },
      el('span', { class: 'frame' }, it.thumb
        ? el('img', { src: dataSrc(it.thumb), alt: '', loading: 'lazy', decoding: 'async' })
        : el('span', { class: 'kind' }, FILE_KIND[it.kind] || it.kind),
        res ? el('span', { class: 'badge res' }, res) : null,
        el('span', { class: 'badge dur' }, it.kind === 'image' ? 'Photo' : clock(it.duration))),
      el('span', { class: 'cap' }, el('span', { class: 'name' }, stem(it.name))),
      tech ? el('span', { class: 'tech' }, tech) : null,
      tileLabels(it, s),
      hit));
}

// Files or takes: a take is one pickable stretch of a file (A-roll: someone talking; B-roll: the rest).
function renderTakebar(s) {
  const show = (v, text) => el('a', { class: 'chip', href: href({ show: v, only: '', file: '', t: '' }),
    'aria-current': (s.show || '') === v ? 'page' : null }, text);
  const bars = el('p', { class: 'bars' });
  $('#takebar').replaceChildren(show('', 'Files'), show('takes', 'Takes'), ...(s.show !== 'takes' ? [] :
    [el('span', { class: 'gap', 'aria-hidden': 'true' }), ...ONLY.map(([v, text]) => el('a', { class: 'chip',
      href: href({ only: v, file: '', t: '' }), 'aria-current': s.only === v ? 'true' : null }, text)),
     el('span', { class: 'gap', 'aria-hidden': 'true' }),
     el('a', { class: 'chip', href: href({ sort: s.sort ? '' : 'best' }), 'aria-pressed': String(!!s.sort) }, 'Best first'),
     s.like && el('a', { class: 'chip', href: href({ like: '' }), 'aria-pressed': 'true', title: 'Show every take again' },
       'Like the take you picked ', icon('x')),
     bars]));
  if (s.show === 'takes') api('/api/bars').then(b => bars.replaceChildren(
    `Ready: talking takes with eyes on the lens ${pct(b.bars.eyes)} of the time, faces sharp ${pct(b.bars.focus)}, words clear ${pct(b.bars.clear)} or better. `,
    b.marks ? `Set by your ${plural(b.marks, 'mark')}.` : 'Mark takes Good or Bad and these move to match you.')).catch(() => {});
}

function checkText(it) {
  return CHECKS.filter(([k, , kinds]) => kinds.includes(it.kind) && it[k] != null).map(([k, name]) => `${name} ${pct(it[k])}`).join(' · ');
}

// A take is named for what it holds: the reviewed title, else her first sentence, else what the picture shows.
function takeTitle(it) {
  if (it.about) return it.about;
  const said = (it.said || '').trim();
  if (said) { const first = (said.match(/^.*?[.!?](?=\s|$)/) || [said])[0]; return `“${first.length > 90 ? first.slice(0, 90) + '…' : first}”`; }
  return it.labels.slice(0, 2).join(' · ') || 'No talking';
}

function takeCard(it, s) {
  const row = (hue, name, ...kids) => el('div', { class: 'row', 'data-c': hue }, el('dt', {}, name), el('dd', {}, kids));
  return el('li', { 'data-flip-id': 't' + it.id },
    el('a', { class: 'plate', href: href({ file: String(it.file_id), t: String(it.start), take: String(it.id), to: String(it.stop), view: '' }), 'data-id': it.file_id,
      'data-start': it.start, 'data-stop': it.stop, 'aria-current': s.file === String(it.file_id) && +s.t >= it.start && +s.t <= it.stop ? 'true' : null },
      el('span', { class: 'frame' }, it.thumb
        ? el('img', { src: dataSrc(it.thumb), alt: '', loading: 'lazy', decoding: 'async' })
        : el('span', { class: 'kind' }, 'Audio'),
        el('span', { class: 'badge res' }, it.kind === 'A' ? 'A-roll' : 'B-roll'),
        el('span', { class: 'badge dur' }, `${clock(it.start)}–${clock(it.stop)}`)),
      el('span', { class: 'cap' }, el('span', { class: 'name' }, takeTitle(it)), it.best ? ' · best' : null),
      el('span', { class: 'tech' }, `from ${stem(it.name)} at ${clock(it.start)}`),
      el('dl', { class: 'rows' },
        row('details', 'Use', el('span', { class: 'tag verdict', 'data-v': it.verdict }, VERDICT[it.verdict] + (it.reason ? `: ${it.reason}` : ''))),
        checkText(it) ? row('details', 'Checks', checkText(it)) : null,
        it.notes && !(it.reason || '').includes(it.notes) ? row('shot', 'Notes', el('span', { class: 'quote' }, it.notes)) : null,
        it.said ? row('offer', 'Said', el('span', { class: 'quote' }, `“${it.said.length > 140 ? it.said.slice(0, 140) + '…' : it.said}”`)) : null)));
}

// What a tile says without opening it, like a small label: one named, colour-coded row per category.
function tileLabels(it, s) {
  const on = t => !!s.label && t.tag.toLowerCase() === s.label.toLowerCase();
  const filmed = it.specs?.filmed;
  const rows = TILE_ROWS.map(([hue, name, kinds]) => {
    const tags = (it.tags || []).filter(t => kinds.includes(t.kind));
    let shown = hue === 'filmed' && filmed ? [{ tag: day(filmed), on: tags.some(on) }]  // the day, not just the month
      : tags.map(t => ({ tag: t.tag, on: on(t) })).sort((a, b) => b.on - a.on);
    const quote = hue === 'offer' && it.offer;
    if (quote) shown = shown.filter(t => t.tag.toLowerCase() !== 'offer');  // the row already says Offer
    if (!shown.length && !quote && hue !== 'filmed') return null;  // a missing date is worth saying; other empty rows are not
    const more = shown.length - ROW_TAGS;
    return el('div', { class: 'row', 'data-c': hue }, el('dt', {}, name),
      el('dd', {}, shown.length || quote
        ? [shown.slice(0, ROW_TAGS).map(t => el('span', { class: 'tag' + (t.on ? ' on' : '') }, t.tag)),
           more > 0 ? el('span', { class: 'more' }, `+${more}`, el('span', { class: 'sr' }, ' more')) : null,
           quote ? el('span', { class: 'quote' }, `“${quote}”`) : null]
        : el('span', { class: 'none' }, 'not recorded')));
  }).filter(Boolean);
  return rows.length ? el('dl', { class: 'rows' }, rows) : null;
}

// How a photographer names a frame size: 4K, 1080p, SD, or megapixels for a photo.
function resClass(kind, sp) {
  if (!sp?.width) return null;
  if (kind === 'image') return `${+(sp.width * sp.height / 1e6).toFixed(1)} MP`;
  const short = Math.min(sp.width, sp.height);
  return short >= 2160 ? '4K' : short >= 1440 ? '1440p' : short >= 1080 ? '1080p' : short >= 720 ? '720p' : 'SD';
}
const day = iso => new Date(iso + 'T00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
const nb = t => t.replace(/ /g, '\u00a0');  // keep "2160 × 3840" and "30 fps" on one line
function techLine(it) {
  const sp = it.specs || {};
  return [sp.width && `${sp.width} × ${sp.height}`, sp.rate, sp.codec,
    it.kind === 'image' ? sp.camera : sp.audio === false ? 'no audio' : null].filter(Boolean).map(nb).join(' · ');
}
const bytes = n => n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : `${(n / 1e6).toFixed(1)} MB`;
function specRows(f) {
  const sp = f.specs || {}, res = resClass(f.kind, sp);
  return [
    ['Resolution', sp.width && `${sp.width} × ${sp.height}${res ? ` · ${res}` : ''}`],
    ['Frame rate', sp.rate && (sp.rate.startsWith('≈') ? `${sp.rate}, variable` : sp.rate)],
    ['Codec', sp.codec],
    ['Sound track', f.kind === 'image' ? null : (f.meta.audio_codec || 'none').toUpperCase().replace('NONE', 'None')],
    ['Camera', sp.camera],
    ['Filmed', sp.filmed && day(sp.filmed)],
    ['File size', f.size && bytes(f.size)],
  ].filter(([, v]) => v).map(([k, v]) => el('div', {}, el('dt', {}, k), el('dd', { class: 'num' }, v)));
}

function markOpen(s) {
  for (const a of document.querySelectorAll('.plate[data-id]')) {
    const here = a.dataset.start === undefined || (+s.t >= +a.dataset.start && +s.t <= +a.dataset.stop);  // a take: only the one playing
    if (a.dataset.id === s.file && here) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
  }
}

// ---------- the label panel ----------
function block(title, note, ...body) {
  return el('section', { class: 'block' }, el('h3', {}, title, note && el('small', {}, note)), body);
}
function spec(term, ...value) {
  return el('div', {}, el('dt', {}, term), el('dd', {}, value), el('span'));
}

function noFile() { openId = null; openKey = null; openFile = null; $('#panel').replaceChildren(); }

// The panel is there only while a clip is open; the tiles glide to their new columns instead of jumping.
function setPanelOpen(open) {
  if (document.body.classList.contains('has-file') === open) return;
  const st = full() && window.Flip && booted && innerWidth > 960 ? Flip.getState('#grid > li') : null;
  document.body.classList.toggle('has-file', open);
  if (st) Flip.from(st, { duration: .45, ease: 'power3.inOut' });
}

async function showFile(id, s, focus) {
  const key = `${id}/${s.take || ''}`;
  if (openId === id && openFile && openKey === key) {
    if (s.t && !s.take) seek(+s.t, false);
    markOpen(s);
    return;
  }
  openId = id;
  openKey = key;
  let f;
  try { f = await api('/api/file/' + enc(id)); } catch (e) {
    if (openId !== id) return;
    openFile = null;
    $('#panel').replaceChildren(el('div', { class: 'band', 'aria-hidden': 'true' }), el('div', { class: 'inner' },
      el('div', { class: 'panel-top' }, closeButton()),
      el('h2', { class: 'title' }, 'This file is not in the library'),
      el('p', { class: 'meta' }, `${e.message}. It may have been removed or re-indexed.`)));
    return;
  }
  if (openId !== id) return;
  openFile = f;
  const at = +s.t || 0;
  const near = f.frames.reduce((a, b) => (!a || Math.abs(b.t - at) < Math.abs(a.t - at) ? b : a), null);
  const poster = near ? dataSrc(near.image) : null;
  const player = f.kind === 'image'
    ? el('img', { src: poster || mediaSrc(f.id), alt: stem(f.name) })
    : el(f.kind === 'video' ? 'video' : 'audio', { src: mediaSrc(f.id), controls: true, preload: 'metadata', playsinline: true, poster });
  const take = s.take && f.kind === 'video' ? { from: +s.t || 0, to: +s.to || f.meta.duration || 0 } : null;
  if (take) {  // a take plays its own cut, so it stops where the take does
    Object.assign(player.dataset, { from: take.from, to: take.to });
    player.src = takeSrc(s.take);
    player.addEventListener('error', () => {  // not cut yet: the file, from the take's start to its end
      delete player.dataset.from;
      player.src = mediaSrc(f.id);
      seek(take.from, false);
      player.stopper = () => { if (player.currentTime >= take.to) { player.pause(); player.removeEventListener('timeupdate', player.stopper); } };
      player.addEventListener('timeupdate', player.stopper);
    }, { once: true });
  } else if (s.t && f.kind !== 'image') player.addEventListener('loadedmetadata', () => { player.currentTime = +s.t; }, { once: true });
  const inner = el('div', { class: 'inner' },
    el('div', { class: 'panel-top' }, closeButton()),
    el('div', { class: 'player' }, player),
    el('h2', { class: 'title', id: 'file-title', tabindex: '-1' }, stem(f.name)),
    el('p', { class: 'meta' }, [take && `Take ${clock(take.from)}–${clock(take.to)}`, FILE_KIND[f.kind], f.kind !== 'image' && f.meta.duration && clock(f.meta.duration),
      resClass(f.kind, f.specs), f.specs?.rate].filter(Boolean).join(' · ')),  // the file's own size, not the preview's
    take && el('div', { id: 'take-check' }),
    el('div', { id: 'file-label' }),
    el('p', { class: 'status', id: 'file-status', role: 'status' }));
  const panel = $('#panel');
  panel.replaceChildren(el('div', { class: 'band', 'aria-hidden': 'true' }), inner);
  panel.scrollTop = 0;
  renderFileLabel(f, s);
  if (take) api('/api/takes/' + enc(s.take)).then(t => renderTakeCheck(t, s)).catch(() => {});
  markOpen(s);
  enter(inner);
  if (focus) $('#file-title').focus({ preventScroll: true });
}

// The take's checks, its verdict, and your own call on it (which wins, and teaches the bars).
function renderTakeCheck(t, s) {
  const box = $('#take-check');
  if (!box || readState().take !== String(t.id)) return;
  const mark = async (m, why) => {
    try {
      renderTakeCheck(await api(`/api/takes/${t.id}/mark`, { method: 'POST', body: { mark: m, why } }), s);
      lastKey = null; runSearch(readState());
    } catch (e) { $('#file-status').textContent = `Couldn’t save your mark: ${e.message}`; }
  };
  const pressed = (m, why) => String(t.mark === m && (why == null || t.why === why));
  box.replaceChildren(block('This take', null,
    el('p', { class: 'verdict-line' }, el('span', { class: 'tag verdict', 'data-v': t.verdict }, VERDICT[t.verdict]), t.reason ? ` ${t.reason}` : ''),
    el('dl', { class: 'specs' }, CHECKS.filter(([k, , kinds]) => kinds.includes(t.kind)).map(([k, name]) =>
      el('div', {}, el('dt', {}, name), el('dd', {}, t[k] == null ? 'not checked' : `${pct(t[k])} of the take`, el('small', {}, ` · bar ${pct(t.bars[k])}`))))),
    el('div', { class: 'marks', role: 'group', 'aria-label': 'Your call on this take' },
      el('button', { type: 'button', class: 'chip', 'aria-pressed': pressed(1), onclick: () => mark(t.mark === 1 ? null : 1) }, 'Good'),
      ...WHY.map(([why, text]) => el('button', { type: 'button', class: 'chip', 'aria-pressed': pressed(0, why),
        onclick: () => mark(t.mark === 0 && t.why === why ? null : 0, why) }, `Bad: ${text}`))),
    el('a', { class: 'more-like', href: href({ show: 'takes', like: String(t.id), only: '', q: '', label: '', person: '', file: '', t: '', take: '', to: '' }) },
      'More like this')));
}

function closeButton() {
  return el('button', { type: 'button', class: 'tbtn close', 'aria-label': 'Close this file', onclick: closeFile }, icon('x'));
}
function closeFile() {
  const id = readState().file;
  go({ file: '', t: '', take: '', to: '' });
  requestAnimationFrame(() => $(`.plate[data-id="${CSS.escape(id)}"]`)?.focus());
}

function renderFileLabel(f, s) {
  const tags = f.tags;
  const contains = tags.filter(t => AI.has(t.kind)).sort((a, b) => (b.share ?? -1) - (a.share ?? -1));
  const facts = FACTS.flatMap(k => tags.filter(t => t.kind === k));
  const yours = tags.filter(t => t.kind === 'custom');
  const remove = t => el('button', { type: 'button', class: 'tbtn', title: 'Remove from this file',
    'aria-label': `Remove “${t.tag}” from this file`, onclick: () => removeTag(f, t.tag) }, icon('x'));
  const english = f.transcript.some(l => l.en && l.en !== l.text);
  const extra = t => t.kind === 'use' && f.offer ? ` · “${f.offer}”`
    : t.kind === 'sound' && f.meta.language && t.tag === 'talking'
      ? ` · ${lang.of(f.meta.language) || f.meta.language}${english ? ', English added' : ''}` : '';
  const hit = s.q && byId.get(String(f.id));

  $('#file-label').replaceChildren(...[
    block('Contains', 'share of frames', contains.length
      ? el('ul', { class: 'ingredients' }, contains.map(t => el('li', { 'data-c': HUE[t.kind] },
          el('span', { class: 'nm' }, t.tag),
          t.share != null
            ? [el('span', { class: 'meter', 'aria-hidden': 'true' }, el('i', { style: `--v:${t.share}`, 'data-v': t.share })),
               el('span', { class: 'pc' }, pct(t.share), el('span', { class: 'sr' }, ' of frames'))]
            : el('span', { class: 'by' }, 'added by hand'),
          remove(t))))
      : el('p', { class: 'empty' }, 'Nothing recognised yet. Teach Glimpse a label on the Labels page.')),
    block('Specs', null, el('dl', { class: 'specs' }, specRows(f))),
    block('Details', null, el('dl', { class: 'specs' },
      facts.map(t => el('div', { 'data-c': HUE[t.kind] }, el('dt', {}, KIND[t.kind]), el('dd', {}, t.tag, extra(t)), remove(t))),
      el('div', {}, el('dt', {}, 'File'), el('dd', { class: 'path' }, f.path),
        el('button', { type: 'button', class: 'tbtn', title: 'Copy file path', 'aria-label': 'Copy file path', onclick: () => copyPath(f.path) }, icon('copy'))))),
    block('Your labels', null,
      el('div', { class: 'yours' }, yours.length
        ? yours.map(t => el('span', { class: 'ychip', 'data-c': 'yours' }, el('span', {}, t.tag), remove(t)))
        : el('span', { class: 'empty' }, 'None yet.')),
      el('form', { class: 'addform', onsubmit: e => { e.preventDefault(); addTag(f, e.currentTarget.elements.label.value); } },
        el('label', { class: 'sr', for: 'add-label' }, 'Add a label to this file'),
        el('input', { class: 'field', id: 'add-label', name: 'label', list: 'label-list', maxlength: '40', required: true, autocomplete: 'off', placeholder: 'Add a label' }),
        el('button', { class: 'btn', type: 'submit' }, icon('plus'), 'Add'))),
    block('People', null, f.people.length
      ? el('div', { class: 'people' }, f.people.map(p => personRow(f, p)))
      : el('p', { class: 'empty' }, f.kind === 'audio' ? 'Audio has no faces.' : 'No faces found.')),
    hit?.moments?.length && f.kind !== 'image' ? block('Moments', `for “${s.q}”`, el('ol', { class: 'moments' },
      hit.moments.map(m => el('li', {}, seekButton(m.t, m.why === 'said' ? `said “${m.text}”` : `looks like “${s.q}”`))))) : null,
    f.transcript.length ? block('What was said', null, el('ol', { class: 'transcript' },
      f.transcript.map(l => el('li', {}, seekButton(l.start, l.text, l.en && l.en !== l.text ? l.en : null))))) : null,
  ].filter(Boolean));
}

function seekButton(t, text, en) {
  return el('button', { type: 'button', class: 'seek', onclick: () => seek(t, true) },
    el('span', { class: 'at' }, clock(t)), el('span', {}, text, en && el('span', { class: 'en', lang: 'en' }, en)));
}
function seek(t, play) {
  const v = $('#panel video, #panel audio');
  if (!v) return;
  if (v.stopper) { v.removeEventListener('timeupdate', v.stopper); v.stopper = null; }  // a jump: no stop at the take's end
  if (v.dataset.from !== undefined) {  // the take's own cut is playing: its time starts at the take's start
    if (t >= +v.dataset.from && t <= +v.dataset.to) t -= +v.dataset.from;
    else { delete v.dataset.from; v.src = mediaSrc(openId); }  // outside the take: the whole file
  }
  const jump = () => { v.currentTime = t; if (play) v.play().catch(() => {}); };
  if (v.readyState >= 1) jump(); else v.addEventListener('loadedmetadata', jump, { once: true });
}

function status(...parts) { $('#file-status')?.replaceChildren(...parts); }

async function copyPath(path) {
  try { await navigator.clipboard.writeText(path); status('File path copied.'); } catch { status('Select the path to copy it.'); }
}

async function removeTag(f, tag) {
  try { f.tags = await api(`/api/file/${f.id}/tags/${enc(tag)}`, { method: 'DELETE' }); } catch (e) {
    status(`Couldn't remove “${tag}”: ${e.message}`); return;
  }
  renderFileLabel(f, readState());
  status(el('span', {}, `Removed “${tag}” from this file.`), el('button', { type: 'button', class: 'link', onclick: () => addTag(f, tag, true) }, 'Undo'));
  labelsChanged();
}

async function addTag(f, tag, undo = false) {
  tag = tag.trim().replace(/\s+/g, ' ');
  if (!tag) return;
  try { f.tags = await api(`/api/file/${f.id}/tags`, { method: 'POST', body: { tag } }); } catch (e) {
    status(`Couldn't add “${tag}”: ${e.message}`); return;
  }
  renderFileLabel(f, readState());
  status(undo ? `“${tag}” is back.` : `Added “${tag}”.`);
  if (!undo) $('#add-label')?.focus();
  labelsChanged();
}

function personRow(f, p) {
  const row = el('div', { class: 'person' },
    el('img', { src: dataSrc(p.crop), alt: '' }),
    el('span', { class: 'who' }, p.name || 'Unnamed person'),
    el('button', { type: 'button', class: 'link', onclick: () => namePerson(row, f, p) }, p.name ? 'Rename' : 'Name'),
    el('a', { class: 'link', href: href({ person: String(p.id), t: '' }) }, 'All their clips'));
  return row;
}
function namePerson(row, f, p) {
  const keep = [...row.childNodes];
  const input = el('input', { class: 'field', value: p.name || '', maxlength: '80', 'aria-label': 'Name for this person', placeholder: 'Their name' });
  const cancel = () => { row.replaceChildren(...keep); keep[2].focus(); };
  const form = el('form', {
    onsubmit: async e => {
      e.preventDefault();
      try { await api(`/api/people/${p.id}`, { method: 'POST', body: { name: input.value.trim() } }); } catch (err) {
        status(`Couldn't save the name: ${err.message}`); return;
      }
      people = await api('/api/people');
      Object.assign(f, await api('/api/file/' + f.id));
      renderFileLabel(f, readState());
      renderFilters(readState());
      status(input.value.trim() ? `Saved “${input.value.trim()}”. Faces with the same name are now one person.` : 'Name removed.');
    },
    onkeydown: e => { if (e.key === 'Escape') { e.stopPropagation(); cancel(); } },
  }, input, el('button', { class: 'btn', type: 'submit' }, 'Save'), el('button', { type: 'button', class: 'btn quiet', onclick: cancel }, 'Cancel'));
  row.replaceChildren(keep[0], form);
  input.focus();
}

// ---------- labels view: rename, merge, delete, teach ----------
const SOURCE_NOTE = { custom: 'Added by hand', format: 'Read from the file', sound: 'Heard in the file', people: 'Faces counted',
  year: 'Recorded date', use: 'Words like offer, % off, book now' };

function renderLabels(flashName) {
  const rows = [];
  for (const kind of KIND_ORDER) {
    const ls = labels.filter(l => l.kind === kind);
    if (!ls.length) continue;
    rows.push(el('tr', { class: 'group', 'data-c': HUE[kind] }, el('td', { colspan: '5' }, KIND[kind])));
    rows.push(...ls.map(labelRow));
  }
  $('#ltable tbody').replaceChildren(...rows);
  if (flashName) flash($(`#ltable tr[data-name="${CSS.escape(flashName.toLowerCase())}"]`));
}

function labelRow(l) {
  const tr = el('tr', { 'data-name': l.tag.toLowerCase() });
  tr.append(
    el('td', { class: 'lname' }, l.tag),
    el('td', { class: 'kind', 'data-label': 'Kind' }, KIND[l.kind]),
    el('td', { class: 'num', 'data-label': 'Files' }, l.files
      ? el('a', { href: href({ view: '', label: l.tag, q: '', person: '', file: '', t: '' }), 'aria-label': `${plural(l.files, 'file')} with “${l.tag}”` }, String(l.files)) : '0'),
    el('td', { class: 'looks', 'data-label': 'Looks for' }, l.prompts.length ? l.prompts.join('; ') : SOURCE_NOTE[l.kind] || ''),
    el('td', { class: 'acts' },
      el('button', { type: 'button', class: 'abtn', 'aria-label': `Rename “${l.tag}”`, onclick: () => editName(tr, l) }, 'Rename'),
      l.prompts.length ? el('button', { type: 'button', class: 'abtn', 'aria-label': `Describe “${l.tag}” again`, onclick: () => editLooks(tr, l) }, 'Describe') : null,
      el('button', { type: 'button', class: 'abtn del', 'aria-label': `Delete “${l.tag}” from every file`, onclick: () => confirmDrop(tr, l) }, 'Delete')));
  return tr;
}

function inlineForm(td, { value, label, saveText, max, onInput, onSave }) {
  const keep = [...td.childNodes];
  const input = el('input', { class: 'field', value, maxlength: String(max), 'aria-label': label, required: true });
  const save = el('button', { class: 'btn', type: 'submit' }, saveText);
  const msg = el('p', { class: 'rowmsg', 'aria-live': 'polite' });
  const cancel = () => { td.replaceChildren(...keep); td.closest('tr').querySelector('.acts button')?.focus(); };
  const form = el('form', {
    onsubmit: async e => {
      e.preventDefault();
      const v = input.value.trim().replace(/\s+/g, ' ');
      if (!v || v === value) { cancel(); return; }
      save.disabled = true;
      try { await onSave(v, save, msg); } catch (err) { msg.textContent = err.message; msg.classList.add('bad'); save.disabled = false; }
    },
    onkeydown: e => { if (e.key === 'Escape') { e.stopPropagation(); cancel(); } },
  }, input, save, el('button', { type: 'button', class: 'btn quiet', onclick: cancel }, 'Cancel'));
  if (onInput) input.addEventListener('input', () => onInput(input.value.trim(), save, msg));
  td.replaceChildren(form, msg);
  input.focus(); input.select();
}

function editName(tr, l) {
  let target = null;
  inlineForm(tr.querySelector('.lname'), {
    value: l.tag, label: `New name for “${l.tag}”`, saveText: 'Save', max: 40,
    onInput: (v, save, msg) => {
      target = labels.find(x => x.tag.toLowerCase() === v.toLowerCase() && x.tag.toLowerCase() !== l.tag.toLowerCase()) || null;
      save.textContent = target ? 'Merge' : 'Save';
      msg.textContent = target ? `Merges “${l.tag}” into “${target.tag}”, which is on ${plural(target.files, 'file')}.` : '';
    },
    onSave: async v => {
      labels = await api(`/api/tags/${enc(l.tag)}`, { method: 'PATCH', body: { name: v } });
      tableStatus(target ? `Merged “${l.tag}” into “${target.tag}”.` : `Renamed “${l.tag}” to “${v}” on every file.`);
      renderLabels(target ? target.tag : v);
      labelsChanged(false);
    },
  });
}

function editLooks(tr, l) {
  inlineForm(tr.querySelector('.looks'), {
    value: l.prompts.join('; '), label: `What “${l.tag}” looks like`, saveText: 'Save', max: 200,
    onSave: async (v, save, msg) => {
      save.textContent = 'Checking files…'; msg.textContent = 'Glimpse is checking every file.';
      labels = await api(`/api/tags/${enc(l.tag)}`, { method: 'PATCH', body: { prompt: v } });
      const now = labels.find(x => x.tag.toLowerCase() === l.tag.toLowerCase());
      tableStatus(`“${l.tag}” now looks for “${v}” and is on ${plural(now?.files || 0, 'file')}.`);
      renderLabels(l.tag);
      labelsChanged(false);
    },
  });
}

function confirmDrop(tr, l) {
  const td = tr.querySelector('.acts'), keep = [...td.childNodes];
  const no = el('button', { type: 'button', class: 'btn quiet', onclick: () => { td.replaceChildren(...keep); keep[keep.length - 1].focus(); } }, 'Cancel');
  const yes = el('button', { type: 'button', class: 'btn danger', onclick: async () => {
    yes.disabled = true;
    try { labels = await api(`/api/tags/${enc(l.tag)}`, { method: 'DELETE' }); } catch (e) {
      tableStatus(`Couldn't delete “${l.tag}”: ${e.message}`, true); yes.disabled = false; return;
    }
    tableStatus(`Deleted “${l.tag}” from every file. Indexing again won't bring it back.`);
    renderLabels();
    labelsChanged(false);
  } }, 'Delete');
  td.replaceChildren(el('span', { class: 'confirm' }, l.files ? `Delete from ${plural(l.files, 'file')}?` : 'Delete this label?', yes, no));
  no.focus();
}

function tableStatus(text, bad = false) {
  const p = $('#table-status');
  p.textContent = text;
  p.classList.toggle('bad', bad);
}

$('#filters-toggle').addEventListener('click', e => {
  const open = e.currentTarget.getAttribute('aria-expanded') !== 'true';
  e.currentTarget.setAttribute('aria-expanded', String(open));
  $('#side').classList.toggle('open', open);
});

// ---------- night mode: neutral greys, so the footage's own colour reads true ----------
const root = document.documentElement, darkQ = matchMedia('(prefers-color-scheme: dark)');
function paintTheme() {
  const night = root.dataset.theme === 'night';
  $('#theme').setAttribute('aria-pressed', String(night));
  document.querySelector('meta[name="theme-color"]').content = night ? '#1E1E1E' : '#ffffff';
}
function setTheme(theme, from) {
  const apply = () => { root.dataset.theme = theme; paintTheme(); };
  if (!from || !document.startViewTransition || reduceQ.matches) return apply();
  // the switch's one moment: the new light spreads out from the button
  const r = from.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  const end = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  document.startViewTransition(apply).ready.then(() => root.animate(
    { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${end}px at ${x}px ${y}px)`] },
    { duration: 520, easing: 'cubic-bezier(.16, 1, .3, 1)', pseudoElement: '::view-transition-new(root)' }));
}
$('#theme').addEventListener('click', e => {
  const theme = root.dataset.theme === 'night' ? 'day' : 'night';
  localStorage.setItem('glimpse-theme', theme);
  setTheme(theme, e.currentTarget);
});
darkQ.addEventListener('change', e => { if (!localStorage.getItem('glimpse-theme')) setTheme(e.matches ? 'night' : 'day'); });
paintTheme();

// ---------- hiding the sidebar ----------
function paintSide() {
  const shown = root.dataset.side !== 'hidden', b = $('#side-toggle');
  const on = b.hasAttribute('data-filtering') && !shown ? ' (a filter is on)' : '';
  b.setAttribute('aria-expanded', String(shown));
  b.setAttribute('aria-label', (shown ? 'Hide sidebar' : 'Show sidebar') + on);
  b.title = (shown ? 'Hide sidebar' : 'Show sidebar') + '  [';
}
let sideSettle;
function toggleSide() {
  const grid = $('#grid'), animate = full() && window.Flip && innerWidth > 960 && !$('#library').hidden;
  clearTimeout(sideSettle);
  if (animate) grid.style.gridTemplateColumns = getComputedStyle(grid).gridTemplateColumns;  // tiles hold their size while it slides
  root.dataset.side = root.dataset.side === 'hidden' ? 'shown' : 'hidden';
  localStorage.setItem('glimpse-side', root.dataset.side);
  paintSide();
  if (!animate) return;
  sideSettle = setTimeout(() => {  // then they glide into the column count the new width allows
    const st = Flip.getState('#grid > li');
    grid.style.gridTemplateColumns = '';
    Flip.from(st, { duration: .4, ease: 'power3.inOut' });
  }, 360);  // the column's CSS transition is .35s
}
$('#side-toggle').addEventListener('click', toggleSide);

$('#teach').addEventListener('submit', async e => {
  e.preventDefault();
  const form = e.currentTarget, button = form.querySelector('button'), st = $('#teach-status'), fields = form.elements;
  const body = { name: fields.namedItem('name').value.trim(), prompt: fields.namedItem('prompt').value.trim(), kind: fields.namedItem('kind').value };
  button.disabled = true; button.textContent = 'Teaching…'; form.setAttribute('aria-busy', 'true');
  st.classList.remove('bad'); st.textContent = 'Glimpse is checking every file…';
  try {
    labels = await api('/api/tags', { method: 'POST', body });
    const got = labels.find(l => l.tag.toLowerCase() === body.name.toLowerCase());
    const n = got?.files || 0;
    st.textContent = n ? `“${body.name}” is on ${plural(n, 'file')}.` : `“${body.name}” matched no files yet. Try describing it the way it looks on camera.`;
    form.reset();
    renderLabels(body.name);
    labelsChanged(false);
  } catch (err) {
    st.textContent = `Couldn't teach that label: ${err.message}`; st.classList.add('bad');
  } finally {
    button.disabled = false; button.textContent = 'Teach label'; form.removeAttribute('aria-busy');
  }
});

// ---------- clients: each has its own library, footage folder and brand kit ----------
async function switchClient(p) {
  shownP = p;
  try { localStorage.setItem('glimpse-client', p); } catch { /* private mode: no memory of the last client */ }
  clearTimeout(pollTimer);
  labels = []; people = []; results = []; byId = new Map(); lib = null; lastKey = null; noFile();
  try { await Promise.all([loadLabels(), api('/api/people').then(x => { people = x; })]); } catch { /* the search reports outages */ }
  fillDatalist();
}
function renderClients() {
  const sel = $('#client'), s = readState();
  sel.replaceChildren(...clients.map(c => el('option', { value: c.slug }, c.name)), el('option', { value: '+new' }, 'New client…'));
  sel.value = s.view === 'new' || !shownP ? '+new' : shownP;
}
async function refreshClients() {
  try { clients = await api('/api/projects'); } catch { /* keep the list we have */ }
  renderClients();
}
$('#client').addEventListener('change', e => {
  const v = e.target.value, view = readState().view;
  if (v === '+new') go({ view: 'new', file: '', t: '' }, { focus: true });
  else go({ p: v, view: view === 'new' ? '' : view, q: '', label: '', person: '', file: '', t: '' });
});

$('#new-client').addEventListener('submit', async e => {
  e.preventDefault();
  const form = e.currentTarget, st = $('#new-status'), button = form.querySelector('button'), f = form.elements;
  const body = { name: f.namedItem('name').value.trim(), niche: f.namedItem('niche').value.trim() };
  button.disabled = true; st.classList.remove('bad'); st.textContent = '';
  try {
    const c = await api('/api/projects', { method: 'POST', body });
    clients = [...clients, c].sort((a, b) => a.name.localeCompare(b.name));
    form.reset();
    go({ p: c.slug, view: 'upload', q: '', label: '', person: '', file: '', t: '' });
  } catch (err) {
    st.textContent = `Couldn't add that client: ${err.message}`; st.classList.add('bad');
  } finally { button.disabled = false; }
});

// ---------- upload: footage and the brand kit go to the client's folders, then footage is indexed ----------
function renderUpload() {
  const c = current();
  $('#upload-lede').replaceChildren('For ', el('strong', {}, c.name), '. Files are copied at full quality to ',
    el('code', {}, home(c.raw)), ' and ', el('code', {}, home(c.brand)), ' on this Mac. Nothing leaves it.');
  renderKit(c);
  paintJob(c.job);
  if (c.job && ['queued', 'indexing'].includes(c.job.state)) poll();
}

function renderKit(c) {
  const files = c.brand_files.map(f => el('li', {}, el('a', { href: `/brand/${enc(c.slug)}/${f.name.split('/').map(enc).join('/')}`, target: '_blank', rel: 'noopener' }, f.name)));
  const hexes = [...new Set((c.profile || '').match(/#[0-9a-f]{6}\b/gi) || [])].slice(0, 12);
  $('#kit').replaceChildren(
    el('div', {}, el('h3', {}, 'In the kit'), files.length ? el('ul', {}, files) : el('p', {}, 'Nothing yet. Start with the brand guide PDF.')),
    el('div', {}, el('h3', {}, 'Brand profile'), c.profile
      ? [hexes.length ? el('div', { class: 'swatches' }, hexes.map(h => el('span', { class: 'swatch' }, el('i', { style: `background:${h}` }), h.toUpperCase()))) : null,
         el('p', {}, 'BRAND.md, written by the director from the kit. Every reel takes its colours, type, logo use and voice from it.')]
      : el('p', {}, 'Not written yet. Before the first edit the director reads the kit and writes BRAND.md beside it: the colours, fonts, logo rules and voice every reel follows.')));
}

function paintJob(job) {
  const st = $('#index-status'), c = current(), n = plural(c.files, 'file');
  st.classList.toggle('bad', job?.state === 'failed');
  const step = (job?.log || []).filter(l => /^\[\d+\/\d+\]/.test(l)).at(-1);
  st.textContent = !job ? (c.files ? `${n} in the library.` : 'Nothing indexed yet. Drop the shoot here.')
    : job.state === 'queued' ? 'Waiting to index…'
    : job.state === 'indexing' ? `Indexing ${step || '…'}`
    : job.state === 'done' ? `Indexed. ${n} in the library.`
    : job.log.at(-1) || 'Indexing stopped.';
}

async function poll() {
  clearTimeout(pollTimer);
  const slug = shownP;
  try {
    const job = await api(`/api/projects/${enc(slug)}/status`);
    if (slug !== shownP) return;
    if (['queued', 'indexing'].includes(job.state)) pollTimer = setTimeout(poll, 1500);
    else {  // finished: new files, labels and people
      await refreshClients();
      try { people = await api('/api/people'); } catch { /* next change */ }
      await labelsChanged();
    }
    const c = current();
    if (c) c.job = job;
    if (readState().view === 'upload' && c) paintJob(job);
  } catch { pollTimer = setTimeout(poll, 4000); }
}

async function startIndex(slug) {
  try {
    const job = await api(`/api/projects/${enc(slug)}/index`, { method: 'POST' });
    const c = clients.find(x => x.slug === slug);
    if (c) c.job = job;
    if (slug === shownP) { paintJob(job); poll(); }
  } catch (err) { if (slug === shownP) { $('#index-status').textContent = `Couldn't start indexing: ${err.message}`; $('#index-status').classList.add('bad'); } }
}
$('#reindex').addEventListener('click', () => startIndex(shownP));

const uploads = [];  // one file at a time, so each lands whole before the next starts
let uploading = false;
function queueFiles(kind, items) {
  const list = $(`#drop-${kind} .queue`);
  for (const it of items) {
    if (it.rel.split('/').some(part => part.startsWith('.'))) continue;  // .DS_Store and other hidden files
    Object.assign(it, { kind, slug: shownP, state: el('span', { class: 'qstate' }, 'Waiting') });
    it.li = el('li', {}, el('span', { class: 'qname' }, it.rel), it.state);
    list.append(it.li);
    uploads.push(it);
  }
  pump();
}
function setState(it, text, bad = false) { it.state.textContent = text; it.li.classList.toggle('bad', bad); }

async function pump() {
  if (uploading) return;
  uploading = true;
  const footageFor = new Set();
  let kit = false;
  while (uploads.length) {
    const it = uploads.shift();
    try {
      const r = await put(it);
      setState(it, r.already ? 'Already here' : 'Saved');
      if (it.kind === 'raw') footageFor.add(it.slug); else kit = true;
    } catch (err) { setState(it, err.message, true); }
  }
  uploading = false;
  if (kit) { await refreshClients(); if (readState().view === 'upload') renderKit(current()); }
  for (const slug of footageFor) startIndex(slug);
}

function put(it) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open('PUT', `/api/projects/${enc(it.slug)}/upload/${it.kind}/${it.rel.split('/').map(enc).join('/')}`);
    x.upload.onprogress = e => { if (e.lengthComputable) setState(it, `${Math.floor(e.loaded / e.total * 100)}%`); };
    x.onload = () => {
      let j = {};
      try { j = JSON.parse(x.responseText); } catch { /* not JSON */ }
      if (x.status < 300) resolve(j);
      else reject(new Error(typeof j.detail === 'string' ? j.detail : `Not saved (${x.status})`));
    };
    x.onerror = () => reject(new Error('Not saved: is Glimpse still running?'));
    x.send(it.file);
  });
}

async function droppedFiles(dt) {
  const entries = [...dt.items].map(i => i.webkitGetAsEntry?.()).filter(Boolean);  // read before any await
  if (!entries.length) return [...dt.files].map(file => ({ file, rel: file.name }));
  const out = [];
  async function walk(entry) {
    if (entry.isFile) out.push({ file: await new Promise((ok, no) => entry.file(ok, no)), rel: entry.fullPath.replace(/^\/+/, '') });
    else if (entry.isDirectory) {
      const reader = entry.createReader();
      for (let batch; (batch = await new Promise((ok, no) => reader.readEntries(ok, no))).length;) for (const e of batch) await walk(e);
    }
  }
  for (const e of entries) await walk(e);
  return out;
}

for (const zone of document.querySelectorAll('.drop')) {
  const kind = zone.dataset.kind;
  zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('over'); });
  zone.addEventListener('dragleave', e => { if (!zone.contains(e.relatedTarget)) zone.classList.remove('over'); });
  zone.addEventListener('drop', async e => {
    e.preventDefault(); zone.classList.remove('over');
    queueFiles(kind, await droppedFiles(e.dataTransfer));
  });
  for (const input of zone.querySelectorAll('input[type=file]')) input.addEventListener('change', () => {
    queueFiles(kind, [...input.files].map(file => ({ file, rel: file.webkitRelativePath || file.name })));
    input.value = '';
  });
}
// a file dropped outside a drop zone would make the browser open it and leave Glimpse
for (const type of ['dragover', 'drop']) document.addEventListener(type, e => { if (e.dataTransfer?.types.includes('Files') && !e.target.closest?.('.drop')) e.preventDefault(); });

// ---------- shared ----------
async function loadLabels() { labels = await api('/api/tags'); }
function fillDatalist() { $('#label-list').replaceChildren(...labels.map(l => el('option', { value: l.tag }))); }

async function labelsChanged(fetchLabels = true) {
  try { if (fetchLabels) await loadLabels(); } catch { /* counts refresh on the next change */ }
  fillDatalist();
  lastKey = null;
  await loadLib();
  const s = readState();
  if (!fetchLabels && openFile) {  // a label changed on the Labels page: refresh the open file's label too
    try { Object.assign(openFile, await api('/api/file/' + openFile.id)); renderFileLabel(openFile, s); } catch { /* it reloads on open */ }
  }
  renderSide(s);
  if (s.view !== 'labels' && s.label) { lastKey = [s.q, s.label, s.person].join('\u0000'); runSearch(s); }
}

let typing;
$('#q').addEventListener('input', () => {
  clearTimeout(typing);
  typing = setTimeout(() => go({ q: $('#q').value.trim(), view: '', t: '' }, { replace: true }), 300);
});
$('#search').addEventListener('submit', e => {
  e.preventDefault(); clearTimeout(typing);
  go({ q: $('#q').value.trim(), view: '', t: '' });
});

document.addEventListener('click', e => {
  const a = e.target.closest('a[href]');
  if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const url = new URL(a.href);
  if (url.origin !== location.origin || url.pathname !== '/') return;
  e.preventDefault();
  history.pushState(null, '', url.search ? '/' + url.search : '/');
  route({ focus: !!a.closest('.plate') });
});
document.addEventListener('keydown', e => {
  const inField = e.target.closest?.('input, textarea, select, [contenteditable]');
  if (e.key === '/' && !inField && !e.metaKey && !e.ctrlKey) { e.preventDefault(); $('#q').focus(); $('#q').select(); }
  else if (e.key === '[' && !inField && !e.metaKey && !e.ctrlKey && !e.altKey) toggleSide();
  else if (e.key === 'Escape' && !inField && readState().file) closeFile();
});
window.addEventListener('popstate', () => route());

(async function init() {
  if (window.gsap && window.Flip) gsap.registerPlugin(Flip);
  try { clients = await api('/api/projects'); } catch { /* the search reports outages */ }
  await route();
  booted = true;
})();

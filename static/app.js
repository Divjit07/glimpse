'use strict';
// Glimpse front end. The URL holds the whole state (?q, label, person, file, t, view), so any view can be
// linked, reloaded, or opened directly by Claude.

const $ = (sel, root = document) => root.querySelector(sel);
const KIND = { custom: 'Yours', vision: 'Vision', scene: 'Scene', action: 'Action', about: 'Shows', shot: 'Shot', format: 'Format', sound: 'Sound', people: 'People', year: 'Filmed' };
// One colour per kind of label, the same on tiles, filters, the clip panel and the Labels page.
const HUE = { custom: 'yours', vision: 'vision', scene: 'scene', action: 'action', about: 'shows', shot: 'shot', year: 'filmed', format: 'details', sound: 'details', people: 'details' };
const TILE_ROWS = [['yours', 'Yours', ['custom']], ['vision', 'Vision', ['vision']], ['shows', 'Shows', ['about']],
  ['scene', 'Scene', ['scene']], ['action', 'Action', ['action']], ['shot', 'Shot', ['shot']], ['filmed', 'Filmed', ['year']], ['details', 'Details', ['format', 'sound', 'people']]];
const ROW_TAGS = 3;  // tags in a tile row before "+N"
const KIND_ORDER = Object.keys(KIND);
const AI = new Set(['vision', 'about', 'shot', 'scene', 'action']);
const FACTS = ['format', 'sound', 'people', 'year'];
const FILE_KIND = { video: 'Video', image: 'Photo', audio: 'Audio' };
const KEYS = ['view', 'q', 'label', 'person', 'file', 't'];
const reduceQ = matchMedia('(prefers-reduced-motion: reduce)');
const lang = new Intl.DisplayNames(['en'], { type: 'language' });

let labels = [], people = [], results = [], byId = new Map(), lib = null;
let lastKey = null, openId = null, openFile = null, booted = false, searchSeq = 0;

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

async function api(url, opts = {}) {
  const init = { method: opts.method || 'GET' };
  if (opts.body) { init.headers = { 'Content-Type': 'application/json' }; init.body = JSON.stringify(opts.body); }
  const r = await fetch(url, init);
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = typeof j.detail === 'string' ? j.detail : (j.detail?.[0]?.msg || msg); } catch { /* keep statusText */ }
    throw new Error(msg);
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
  const s = readState();
  document.body.dataset.view = s.view === 'labels' ? 'labels' : 'library';
  $('#library').hidden = s.view === 'labels';
  $('#labels').hidden = s.view !== 'labels';
  for (const a of document.querySelectorAll('.views a')) {
    if (a.dataset.view === document.body.dataset.view) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
  if (document.activeElement !== $('#q')) $('#q').value = s.q;
  if (!lib) await loadLib();
  renderSide(s);
  if (s.view === 'labels') renderLabels();
  else {
    const key = [s.q, s.label, s.person].join('\u0000');
    if (key !== lastKey) { lastKey = key; runSearch(s); } else markOpen(s);
  }
  setPanelOpen(!!s.file);
  if (s.file) await showFile(s.file, s, focus); else noFile();
  document.title = [openFile && s.file ? stem(openFile.name) : s.view === 'labels' ? 'Labels' : s.q, 'Glimpse'].filter(Boolean).join(' · ');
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
          el('img', { src: '/data/' + p.crop, alt: '' }));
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
  $('#lib-meta').textContent = lib ? [plural(lib.files, 'file'), lib.videos && plural(lib.videos, 'video'),
    lib.photos && plural(lib.photos, 'photo'), lib.audio && `${lib.audio} audio`,
    lib.seconds && `${clock(lib.seconds)} of footage`].filter(Boolean).join(' · ') : '';
  renderFilters(s);
  const count = test => labels.filter(l => l.files > 0 && test(l.kind)).length;
  $('#side-foot').replaceChildren(
    lib ? el('dl', { class: 'specs' }, spec('People', String(lib.people)), spec('Labels', String(count(() => true)))) : null,
    el('p', { class: 'meta' }, `${count(k => AI.has(k))} labels found by looking, ${count(k => FACTS.includes(k))} read from the files, `
      + `${count(k => k === 'custom')} added by you.`),
    s.view === 'labels' ? null : el('a', { class: 'btn quiet', href: '/?view=labels' }, 'Manage labels'));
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
    const items = await api('/api/search?' + p);
    if (seq !== searchSeq) return;
    results = items; byId = new Map(items.map(it => [String(it.id), it]));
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
  const grid = $('#grid'), nodes = results.map(it => card(it, s));
  const moments = s.q ? results.reduce((sum, it) => sum + (it.moments?.length || 0), 0) : 0;
  $('#count').value = results.length ? [plural(results.length, 'file'), moments && plural(moments, 'moment')].filter(Boolean).join(' · ') : '';
  if (results.length) notice();
  else if (!s.q && !s.label && !s.person) notice('No footage yet. Index a folder with ', el('code', {}, 'uv run glimpse.py index ~/Movies/YourFolder'), ', then reload this page.');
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
    el('a', { class: 'plate', href: href({ file: String(it.id), t, view: '' }), 'data-id': it.id, 'aria-current': s.file === String(it.id) ? 'true' : null },
      el('span', { class: 'frame' }, it.thumb
        ? el('img', { src: '/data/' + it.thumb, alt: '', loading: 'lazy', decoding: 'async' })
        : el('span', { class: 'kind' }, FILE_KIND[it.kind] || it.kind),
        res ? el('span', { class: 'badge res' }, res) : null,
        el('span', { class: 'badge dur' }, it.kind === 'image' ? 'Photo' : clock(it.duration))),
      el('span', { class: 'cap' }, el('span', { class: 'name' }, stem(it.name))),
      tech ? el('span', { class: 'tech' }, tech) : null,
      tileLabels(it, s),
      hit));
}

// What a tile says without opening it, like a small label: one named, colour-coded row per category.
function tileLabels(it, s) {
  const on = t => !!s.label && t.tag.toLowerCase() === s.label.toLowerCase();
  const filmed = it.specs?.filmed;
  const rows = TILE_ROWS.map(([hue, name, kinds]) => {
    const tags = (it.tags || []).filter(t => kinds.includes(t.kind));
    let shown = hue === 'filmed' && filmed ? [{ tag: day(filmed), on: tags.some(on) }]  // the day, not just the month
      : tags.map(t => ({ tag: t.tag, on: on(t) })).sort((a, b) => b.on - a.on);
    if (!shown.length && hue !== 'filmed') return null;  // a missing date is worth saying; other empty rows are not
    const more = shown.length - ROW_TAGS;
    return el('div', { class: 'row', 'data-c': hue }, el('dt', {}, name),
      el('dd', {}, shown.length
        ? [shown.slice(0, ROW_TAGS).map(t => el('span', { class: 'tag' + (t.on ? ' on' : '') }, t.tag)),
           more > 0 ? el('span', { class: 'more' }, `+${more}`, el('span', { class: 'sr' }, ' more')) : null]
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
    if (a.dataset.id === s.file) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
  }
}

// ---------- the label panel ----------
function block(title, note, ...body) {
  return el('section', { class: 'block' }, el('h3', {}, title, note && el('small', {}, note)), body);
}
function spec(term, ...value) {
  return el('div', {}, el('dt', {}, term), el('dd', {}, value), el('span'));
}

function noFile() { openId = null; openFile = null; $('#panel').replaceChildren(); }

// The panel is there only while a clip is open; the tiles glide to their new columns instead of jumping.
function setPanelOpen(open) {
  if (document.body.classList.contains('has-file') === open) return;
  const st = full() && window.Flip && booted && innerWidth > 960 ? Flip.getState('#grid > li') : null;
  document.body.classList.toggle('has-file', open);
  if (st) Flip.from(st, { duration: .45, ease: 'power3.inOut' });
}

async function showFile(id, s, focus) {
  if (openId === id && openFile) {
    if (s.t) seek(+s.t, false);
    markOpen(s);
    return;
  }
  openId = id;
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
  const poster = near ? '/data/' + near.image : null;
  const player = f.kind === 'image'
    ? el('img', { src: poster || '/media/' + f.id, alt: stem(f.name) })
    : el(f.kind === 'video' ? 'video' : 'audio', { src: '/media/' + f.id, controls: true, preload: 'metadata', playsinline: true, poster });
  if (s.t && f.kind !== 'image') player.addEventListener('loadedmetadata', () => { player.currentTime = +s.t; }, { once: true });
  const inner = el('div', { class: 'inner' },
    el('div', { class: 'panel-top' }, closeButton()),
    el('div', { class: 'player' }, player),
    el('h2', { class: 'title', id: 'file-title', tabindex: '-1' }, stem(f.name)),
    el('p', { class: 'meta' }, [FILE_KIND[f.kind], f.kind !== 'image' && f.meta.duration && clock(f.meta.duration),
      resClass(f.kind, f.specs), f.specs?.rate].filter(Boolean).join(' · ')),  // the file's own size, not the preview's
    el('div', { id: 'file-label' }),
    el('p', { class: 'status', id: 'file-status', role: 'status' }));
  const panel = $('#panel');
  panel.replaceChildren(el('div', { class: 'band', 'aria-hidden': 'true' }), inner);
  panel.scrollTop = 0;
  renderFileLabel(f, s);
  markOpen(s);
  enter(inner);
  if (focus) $('#file-title').focus({ preventScroll: true });
}

function closeButton() {
  return el('button', { type: 'button', class: 'tbtn close', 'aria-label': 'Close this file', onclick: closeFile }, icon('x'));
}
function closeFile() {
  const id = readState().file;
  go({ file: '', t: '' });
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
  const extra = t => t.kind === 'sound' && f.meta.language && t.tag === 'talking'
      ? ` · ${lang.of(f.meta.language) || f.meta.language}${english ? ', English added' : ''}` : '';
  const hit = s.q && byId.get(String(f.id));

  $('#file-label').replaceChildren(...[
    f.descriptions?.length ? block('Frame descriptions', f.descriptions[0].model,
      f.descriptions.map(d => el('p', {class: 'vision-note'},
        f.kind === 'video' ? clock(d.t) + ' · ' : '', d.caption))) : null,
    block('Contains', 'share of frames', contains.length
      ? el('ul', { class: 'ingredients' }, contains.map(t => el('li', { 'data-c': HUE[t.kind] },
          el('span', { class: 'nm' }, t.tag),
          t.share != null
            ? [el('span', { class: 'meter', 'aria-hidden': 'true' }, el('i', { style: `--v:${t.share}`, 'data-v': t.share })),
               el('span', { class: 'pc' }, pct(t.share), el('span', { class: 'sr' }, ' of frames'))]
            : el('span', { class: 'by' }, t.kind === 'vision' ? 'Vision' : 'added by hand'),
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
    el('img', { src: '/data/' + p.crop, alt: '' }),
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
const SOURCE_NOTE = { vision: 'Generated from sampled frames', custom: 'Added by hand', format: 'Read from the file', sound: 'Heard in the file', people: 'Faces counted',
  year: 'Recorded date' };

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
  try { await Promise.all([loadLabels(), api('/api/people').then(p => { people = p; })]); } catch { /* the search reports outages */ }
  fillDatalist();
  await route();
  booted = true;
})();

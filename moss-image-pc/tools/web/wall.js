'use strict';
/* The picture wall: every picture in one continuous set, and a page for each one (/p/<name>). */

const $ = id => document.getElementById(id);
const GAP = 4;
const PAGE = 80;
const SIZES = [160, 220, 300, 400, 540];      // about how wide a column is
const CHECK = 15000;                          // look for new pictures this often (ms)

const S = {
  items: [], total: 0, more: true, boxes: [], tiles: new Map(), width: 0, height: 0,
  q: '', where: '', order: 'new', seed: '', size: 2,
  run: 0,                                     // goes up with each new list, so late replies are dropped
  loading: false, failed: false, stamp: null, waiting: false,
  open: null, opened: 0, real: null, back: null, shown: null, shortest: 0,
};

/* ---------- helpers ---------- */
function remember(key, value) {
  try {
    if (value === undefined) return localStorage.getItem('wall-' + key);
    localStorage.setItem('wall-' + key, value);
  } catch (e) { /* private window */ }
  return null;
}
const path = name => name.split('/').map(encodeURIComponent).join('/');
const copyUrl = (kind, it) => `/${kind}/${path(it.name)}?v=${it.mtime}`;
const pageUrl = name => '/p/' + path(name);
const nameOfPage = () => location.pathname.startsWith('/p/') ? decodeURIComponent(location.pathname.slice(3)) : null;
const label = it => it.title || (it.prompt || '').slice(0, 120) || it.name;

/** The smallest copy that's sharp when its longest side is this many CSS pixels. */
function kindFor(side) {
  const px = side * (window.devicePixelRatio || 1);
  return px <= 460 ? 'thumb' : px <= 1100 ? 'wall' : 'view';
}

async function get(url) {
  const r = await fetch(url, { cache: 'no-store' });
  if (r.status === 401) { location.reload(); throw new Error('Sign in again.'); }
  if (!r.ok) {
    let text = '';
    try { text = (await r.json()).message; } catch (e) { /* not from the app */ }
    const error = new Error(text || "The computer didn't answer as expected.");
    error.status = r.status;
    throw error;
  }
  return r.json();
}

/* ---------- fitting pictures together ----------
   Columns, each picture going into the shortest one. A very wide picture covers two or more columns. To leave no
   hole above it, the pictures above it are made a little taller or shorter (and cropped to fit), and it waits
   for a place where that takes little cropping, but never for long. */
function arrange(items, width) {
  const cols = Math.max(width < 360 ? 1 : 2, Math.round(width / SIZES[S.size]));
  const colW = (width - GAP * (cols - 1)) / cols;
  const bottoms = new Array(cols).fill(0);    // where each column's next picture starts
  const above = Array.from({ length: cols }, () => []);       // its last few pictures that are only in this column
  const boxes = new Array(items.length);
  const spanOf = it => Math.min(cols, it.w / it.h >= 4 ? 4 : it.w / it.h >= 2.1 ? 2 : 1);
  const waiting = [];
  const tall = k => above[k].reduce((sum, b) => sum + b.h, 0);

  function bestPlace(span) {
    let best = null;
    for (let c = 0; c + span <= cols; c++) {
      const under = [];
      for (let k = c; k < c + span; k++) under.push(k);
      const fixed = under.filter(k => bottoms[k] > 0 && !above[k].length);
      const empty = under.filter(k => bottoms[k] === 0);
      const top = Math.max(...under.map(k => bottoms[k]));
      let level = under.reduce((sum, k) => sum + bottoms[k], 0) / span;
      let cost = 0;
      if (top > 0 && empty.length) {
        level = top; cost = 10;
      } else if (fixed.length) {
        level = Math.max(...fixed.map(k => bottoms[k]));
        if (fixed.some(k => level - bottoms[k] > 1)) cost = 10;
      }
      // if pictures would have to shrink a lot, go below them instead
      if (under.some(k => above[k].length && bottoms[k] - level > tall(k) * 0.3)) { level = top; cost = Math.max(cost, 0.3); }
      for (const k of under) if (above[k].length) cost = Math.max(cost, Math.abs(level - bottoms[k]) / tall(k));
      const score = cost * 3 + (level - Math.min(...bottoms)) / colW * 0.5;
      if (!best || score < best.score) best = { c, under, level, cost, score };
    }
    return best;
  }
  function putWide(i, span, place) {
    for (const k of place.under) {
      // (a small hole is better than cropping a lot)
      const scale = Math.min(1.5, 1 + (place.level - bottoms[k]) / (tall(k) || 1));
      let y = above[k].length ? above[k][0].y : 0;
      for (const b of above[k]) {
        b.y = y;
        b.h *= scale;
        y += b.h + GAP;
      }
    }
    const w = colW * span + GAP * (span - 1);
    const box = { x: place.c * (colW + GAP), y: place.level, w, h: w * items[i].h / items[i].w };
    boxes[i] = box;
    for (const k of place.under) { bottoms[k] = box.y + box.h + GAP; above[k] = []; }
  }
  function tryWaiting(force) {
    while (waiting.length) {
      const one = waiting[0];
      const place = bestPlace(one.span);
      if (!force && place.cost > 0.12 && one.waited < cols * 3) return;
      putWide(one.i, one.span, place);
      waiting.shift();
    }
  }
  items.forEach((it, i) => {
    const span = spanOf(it);
    if (span > 1) {
      waiting.push({ i, span, waited: 0 });
    } else {
      let c = 0;
      for (let k = 1; k < cols; k++) if (bottoms[k] < bottoms[c] - 1) c = k;
      const box = { x: c * (colW + GAP), y: bottoms[c], w: colW, h: Math.min(colW * it.h / it.w, colW * 3) };
      boxes[i] = box;
      above[c] = above[c].slice(-3).concat(box);
      bottoms[c] = box.y + box.h + GAP;
      for (const one of waiting) one.waited++;
    }
    tryWaiting(false);
  });
  tryWaiting(true);
  return { boxes, height: Math.max(0, ...bottoms) - GAP, shortest: Math.min(...bottoms) };
}

/* ---------- showing the wall ---------- */
const wallTop = () => $('wall').getBoundingClientRect().top + window.scrollY;

/** Lay everything out again. keep: hold the picture at the top of the window where it is. */
function layout(keep) {
  const barHeight = document.querySelector('.bar').offsetHeight;
  let anchor = null;
  if (keep && S.shown && window.scrollY > 10) {
    const edge = window.scrollY + barHeight - wallTop();
    S.shown.items.forEach((it, i) => {
      const b = S.shown.boxes[i];
      if (b.y + b.h > edge && (!anchor || b.y < anchor.y)) anchor = { name: it.name, y: b.y, edge };
    });
  }
  S.width = $('wall').clientWidth;
  const fit = arrange(S.items, S.width);
  S.boxes = fit.boxes;
  S.height = Math.max(0, fit.height);
  S.shortest = fit.shortest;
  S.shown = { items: S.items, boxes: S.boxes };
  $('wall').style.height = S.height + 'px';
  if (anchor) {
    const i = S.items.findIndex(it => it.name === anchor.name);
    if (i >= 0) window.scrollBy(0, S.boxes[i].y - anchor.y);
  }
  draw();
}

function makeTile(it) {
  const a = document.createElement('a');
  a.className = 'tile';
  a.href = pageUrl(it.name);
  a.dataset.name = it.name;
  const img = document.createElement('img');
  img.alt = label(it);
  img.decoding = 'async';
  img.onload = () => img.classList.add('ready');
  const span = document.createElement('span');
  const text = document.createElement('b');
  span.setAttribute('aria-hidden', 'true');
  text.textContent = it.prompt || it.title || it.name;
  span.append(text);
  a.append(img, span);
  return a;
}

/** Only the pictures near the window are in the page, so a wall of thousands stays quick. */
function draw() {
  const top = window.scrollY - wallTop();
  const from = top - innerHeight * 1.5, to = top + innerHeight * 2.5;
  const wanted = new Set();
  const focused = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.name : null;
  let before = null;                          // keeps the page in the same order as the list, for the Tab key
  for (let i = 0; i < S.items.length; i++) {
    const it = S.items[i], b = S.boxes[i];
    if ((b.y + b.h < from || b.y > to) && it.name !== focused) continue;
    wanted.add(it.name);
    let t = S.tiles.get(it.name);
    if (t && t.mtime !== it.mtime) { t.el.remove(); t = null; }
    if (!t) {
      t = { el: makeTile(it), mtime: it.mtime, kind: '' };
      S.tiles.set(it.name, t);
    }
    const next = before ? before.nextSibling : $('wall').firstChild;
    if (t.el !== next) $('wall').insertBefore(t.el, next);
    before = t.el;
    Object.assign(t.el.style, { left: b.x + 'px', top: b.y + 'px', width: b.w + 'px', height: b.h + 'px' });
    const kind = kindFor(Math.max(b.w, b.h, b.w * it.h / it.w));
    if (kind !== t.kind) { t.kind = kind; t.el.firstChild.src = copyUrl(kind, it); }
  }
  for (const [name, t] of S.tiles) {
    if (!wanted.has(name)) { t.el.remove(); S.tiles.delete(name); }
  }
  if (S.more && !S.loading && !S.failed && to > (S.shortest || 0)) loadMore();
}

function say() {
  let text = '';
  if (S.failed) text = "Can't reach MOSS Image Studio. This continues when it's open again.";
  else if (S.loading && !S.items.length) text = 'Loading...';
  else if (!S.items.length && !S.more) {
    text = S.q ? 'No pictures match that search.' : S.where ? 'No photos from phones yet. In the phone app, tap Add photos.'
      : 'No pictures yet. Make one in MOSS Image Studio, and it appears here.';
  } else if (!S.more) text = S.total === 1 ? '1 picture' : `All ${S.total.toLocaleString()} pictures`;
  $('note').textContent = text;
}

function query(extra) {
  return new URLSearchParams(Object.assign({ q: S.q, where: S.where, order: S.order, seed: S.seed }, extra));
}

async function loadMore(count = PAGE) {
  if (S.loading || !S.more) return;
  const run = S.run;
  const end = S.items[S.items.length - 1];
  S.loading = true;
  say();
  try {
    if (S.stamp === null) {                   // taken before the list, so nothing added in between is missed
      const stamp = (await get('/api/stamp?' + query())).stamp;
      if (run !== S.run) return;
      S.stamp = stamp;
    }
    const r = await get('/api/pictures?' + query(Object.assign({ limit: count },
      end ? { after: end.name, after_time: end.mtime } : {})));
    if (run !== S.run) return;
    const have = new Set(S.items.map(it => it.name));
    S.items = S.items.concat(r.items.filter(it => !have.has(it.name)));
    S.total = r.total;
    S.more = r.more;
    S.failed = false;
  } catch (e) {
    if (run !== S.run) return;
    S.failed = true;                          // check() tries again
  }
  S.loading = false;
  say();
  if (!S.failed) layout(true);
  showNeighbors();
}

/** Start again from the first picture. */
function restart() {
  S.run++;
  Object.assign(S, { items: [], boxes: [], total: 0, more: true, loading: false, failed: false, stamp: null,
                     waiting: false, shown: null });
  $('fresh').hidden = true;
  window.scrollTo(0, 0);
  layout(false);
}

/** Get the pictures that are showing again, with any new ones and without any deleted ones. */
async function refresh() {
  const run = S.run, count = S.items.length;
  const stamp = (await get('/api/stamp?' + query())).stamp;
  const r = await get('/api/pictures?' + query({ limit: Math.min(5000, Math.max(PAGE, count + 20)) }));
  if (run !== S.run || S.loading) return;
  Object.assign(S, { items: r.items, total: r.total, more: r.more, stamp, waiting: false });
  $('fresh').hidden = true;
  layout(true);
  say();
  showNeighbors();
}

async function check() {
  if (document.hidden || S.loading) return;
  const run = S.run;
  try {
    const stamp = (await get('/api/stamp?' + query())).stamp;
    if (run !== S.run) return;
    if (S.failed) {                           // it's back
      S.failed = false;
      say();
      if (S.more) return draw();
    }
    if (S.stamp === null || stamp === S.stamp || S.loading) return;
    if (window.scrollY < 200 && !S.open) return await refresh();
    S.waiting = true;                         // don't move things while someone is looking further down
    if (!S.open) $('fresh').hidden = false;
  } catch (e) {
    if (run === S.run && !e.status) { S.failed = true; say(); }
  }
}

/* ---------- one picture ---------- */
function ago(time) {
  const secs = Math.max(0, Date.now() / 1000 - time);
  const units = [['year', 31557600], ['month', 2629800], ['week', 604800], ['day', 86400], ['hour', 3600], ['minute', 60]];
  for (const [unit, size] of units) {
    const n = Math.floor(secs / size);
    if (n >= 1) return new Intl.RelativeTimeFormat('en', { numeric: 'auto' }).format(-n, unit);
  }
  return 'just now';
}

function bytes(n) {
  return n >= 1e6 ? (n / 1e6).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1000)) + ' KB';
}

/** The saved settings line as short labels, and whatever else it says (like which picture was edited). */
function settingsParts(d) {
  const chips = [], rest = [];
  const [first, ...later] = (d.settings || '').split('; ');
  let names = false;                          // file names can hold commas, and come last
  for (const part of first.split(', ')) {
    names = names || /^(edit of|reference pictures)/.test(part);
    const m = !names && /^(seed|steps|cfg|model|sampler) (.+)$/.exec(part);
    if (m) chips.push(m[1] === 'model' ? m[2] : `${m[1]} ${m[2]}`);
    else if (part && !/^\d+x\d+$/.test(part) && !/^tokens \d+$/.test(part)) rest.push(part);
  }
  chips.sort((a, b) => /^(seed|steps|cfg|sampler) /.test(a) - /^(seed|steps|cfg|sampler) /.test(b));
  chips.push(`${d.width} × ${d.height}`, bytes(d.bytes));
  const more = [rest.join(', '), ...later].filter(Boolean).map(t => t[0].toUpperCase() + t.slice(1));
  return { chips, more: more.join('. ') };
}

function showNeighbors() {
  if (!S.open) return;
  const i = S.items.findIndex(it => it.name === S.open);
  $('prev').disabled = i <= 0;
  $('next').disabled = i < 0 || (i + 1 >= S.items.length && !S.more);
  if (i >= 0 && i + 5 >= S.items.length && S.more && !S.loading && !S.failed) loadMore();
  // a page opened directly may be further down than what's loaded
  if (i < 0 && S.real === S.open && S.more && !S.loading && !S.failed) loadMore(1000);
  for (const it of [S.items[i + 1], S.items[i - 1]]) {          // so moving on is quick
    if (i >= 0 && it) new Image().src = copyUrl('view', it);
  }
}

function showBig(it, name) {
  const img = $('big');
  const opened = ++S.opened;
  const quick = it && S.tiles.get(name);
  img.alt = it ? label(it) : '';
  if (quick && quick.kind) img.src = copyUrl(quick.kind, it);
  else img.removeAttribute('src');
  return d => {
    const kind = Math.max(innerWidth, innerHeight) * (window.devicePixelRatio || 1) > 2000 ? 'large' : 'view';
    const full = new Image();
    full.onload = () => { if (opened === S.opened) img.src = full.src; };
    full.onerror = () => { if (opened === S.opened) $('v-error').textContent = "The picture couldn't be loaded."; };
    full.src = copyUrl(kind, d);
  };
}

async function openPicture(name) {
  const it = S.items.find(x => x.name === name);
  if (!S.open) {
    S.back = document.activeElement;
    $('viewer').hidden = false;
    $('page').inert = true;
    $('fresh').hidden = true;
    document.documentElement.classList.add('viewing');
    $('viewer').focus();
  }
  S.open = name;
  const load = showBig(it, name);
  if (it) load(it);
  $('v-title').textContent = it ? it.title || it.name.split('/').pop() : '';
  $('v-when').textContent = it ? ago(it.mtime) : '';
  $('v-prompt').textContent = it ? it.prompt : '';
  $('v-chips').replaceChildren();
  $('v-more').textContent = $('v-error').textContent = '';
  $('copy').hidden = $('open').hidden = $('download').hidden = true;
  if (!it || !it.prompt || ![...$('same').children].some(a => a.dataset.name === name)) $('same').hidden = true;
  markSame(name);
  $('viewer').scrollTop = document.querySelector('.about').scrollTop = 0;
  document.title = it ? label(it) : 'Picture';
  showNeighbors();

  let d;
  try {
    d = await get('/api/picture?' + new URLSearchParams({ name }));
  } catch (e) {
    if (S.open === name) $('v-error').textContent = e.status ? e.message : "Can't reach MOSS Image Studio.";
    return;
  }
  if (S.open !== name) return;
  S.real = name;
  showNeighbors();
  if (!it) { load(d); $('big').alt = label(d); }
  document.title = label(d);
  $('v-title').textContent = d.title || d.file;
  $('v-when').textContent = ago(d.mtime);
  const when = new Date(d.mtime * 1000);
  $('v-when').dateTime = when.toISOString();
  $('v-when').title = when.toLocaleString();
  $('v-prompt').textContent = d.prompt;
  const { chips, more } = settingsParts(d);
  $('v-chips').replaceChildren(...chips.map(text => {
    const li = document.createElement('li');
    li.textContent = text;
    return li;
  }));
  $('v-more').textContent = more;
  $('copy').hidden = !d.prompt;
  $('open').hidden = $('download').hidden = false;
  $('open').href = '/full/' + path(name);
  $('download').href = '/full/' + path(name) + '?download=1';
  $('same').replaceChildren(...d.same.map(one => {
    const a = document.createElement('a');
    a.href = pageUrl(one.name);
    a.dataset.name = one.name;
    const img = document.createElement('img');
    img.src = copyUrl('thumb', one);
    img.alt = one.name === name ? 'This picture' : 'Another picture from this prompt';
    img.loading = 'lazy';
    a.append(img);
    return a;
  }));
  $('same').hidden = d.same.length < 2;
  markSame(name);
}

function markSame(name) {
  for (const a of $('same').children) {
    if (a.dataset.name === name) a.setAttribute('aria-current', 'true');
    else a.removeAttribute('aria-current');
  }
}

/** Go to a picture's page. Only the first one opened from the wall is added to the browser's history, so Back
 *  always returns to the wall. */
function go(name) {
  if (S.open) {
    history.replaceState(history.state, '', pageUrl(name));
  } else {
    history.pushState({ wall: true }, '', pageUrl(name));
  }
  openPicture(name);
}

function hideViewer() {
  if (!S.open) return;
  const name = S.open;
  S.open = null;
  S.opened++;
  $('viewer').hidden = true;
  $('page').inert = false;
  document.documentElement.classList.remove('viewing');
  document.title = 'Picture wall';
  $('big').removeAttribute('src');
  if (!S.waiting) layout(true);
  const i = S.items.findIndex(it => it.name === name);
  if (i >= 0) {                               // show where that picture is on the wall
    const b = S.boxes[i], y = wallTop() + b.y, bar = document.querySelector('.bar').offsetHeight;
    if (y + Math.min(b.h, 200) > scrollY + innerHeight || y + b.h < scrollY + bar + 100) {
      window.scrollTo(0, y - bar - Math.max(20, (innerHeight - bar - b.h) / 2));
    }
  }
  draw();
  const tile = S.tiles.get(name);
  const back = tile ? tile.el : S.back;
  if (back && back.focus) back.focus({ preventScroll: true });
  if (S.waiting) {
    if (window.scrollY < 200) refresh().catch(() => {});
    else $('fresh').hidden = false;
  }
}

function close() {
  if (history.state && history.state.wall) return history.back();      // popstate does the rest
  history.replaceState(null, '', '/');        // the page was opened directly
  hideViewer();
}

function step(by) {
  const i = S.items.findIndex(it => it.name === S.open);
  if (i >= 0 && S.items[i + by]) go(S.items[i + by].name);
}

async function copyPrompt() {
  const text = $('v-prompt').textContent;
  let ok = true;
  try {
    await navigator.clipboard.writeText(text);
  } catch (e) {                               // plain http on another device
    const area = document.createElement('textarea');
    area.value = text;
    area.readOnly = true;
    $('viewer').append(area);
    area.select();
    ok = document.execCommand('copy');
    area.remove();
    $('copy').focus();
  }
  $('copy').textContent = ok ? 'Copied' : "Couldn't copy";
  setTimeout(() => { $('copy').textContent = 'Copy prompt'; }, 1600);
}

/* ---------- start ---------- */
function setSize(n) {
  S.size = Math.max(0, Math.min(SIZES.length - 1, n));
  $('smaller').disabled = S.size === 0;
  $('bigger').disabled = S.size === SIZES.length - 1;
}

function plainClick(e) {
  return e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey;
}

function start() {
  const saved = remember('size');
  setSize(saved === null ? (innerWidth < 700 ? 1 : 2) : Number(saved) || 0);
  S.order = ['new', 'old'].includes(remember('order')) ? remember('order') : 'new';
  $('order').value = S.order;
  if ((nameOfPage() || '').startsWith('uploads/')) S.where = 'phone';
  $('where').value = S.where;
  $('signout').hidden = document.body.dataset.here === 'yes';
  if (!S.seed) S.seed = String(Math.random()).slice(2);
  history.scrollRestoration = 'manual';

  let typing;
  $('q').oninput = () => {
    clearTimeout(typing);
    typing = setTimeout(() => {
      const q = $('q').value.trim();
      if (q !== S.q) { S.q = q; restart(); }
    }, 250);
  };
  $('where').onchange = () => { S.where = $('where').value; restart(); };
  $('order').onchange = () => {
    S.order = $('order').value;
    if (S.order === 'shuffle') S.seed = String(Math.random()).slice(2);
    remember('order', S.order);
    restart();
  };
  for (const [id, by] of [['smaller', -1], ['bigger', 1]]) {
    $(id).onclick = () => {
      setSize(S.size + by);
      remember('size', S.size);
      layout(true);
    };
  }
  $('home').onclick = e => {
    if (!plainClick(e)) return;
    e.preventDefault();
    window.scrollTo(0, 0);
    if (S.waiting) refresh().catch(() => {});
  };
  $('fresh').onclick = () => {
    window.scrollTo(0, 0);
    refresh().catch(() => {});
  };
  for (const box of [$('wall'), $('same')]) {
    box.onclick = e => {
      const a = e.target.closest('a');
      if (!a || !plainClick(e)) return;
      e.preventDefault();
      go(a.dataset.name);
    };
  }

  $('close').onclick = close;
  $('prev').onclick = () => step(-1);
  $('next').onclick = () => step(1);
  $('copy').onclick = copyPrompt;
  $('stage').onclick = e => { if (e.target === $('stage')) close(); };
  let touch = null;
  $('stage').addEventListener('touchstart', e => {
    const zoomed = window.visualViewport && window.visualViewport.scale > 1.05;
    touch = e.touches.length === 1 && !zoomed ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null;
  }, { passive: true });
  $('stage').addEventListener('touchend', e => {
    if (!touch) return;
    const dx = e.changedTouches[0].clientX - touch.x, dy = e.changedTouches[0].clientY - touch.y;
    touch = null;
    if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) step(dx < 0 ? 1 : -1);
  }, { passive: true });
  document.addEventListener('keydown', e => {
    if (!S.open || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === 'Escape') close();
    else if (e.key === 'ArrowLeft') step(-1);
    else if (e.key === 'ArrowRight') step(1);
    else return;
    e.preventDefault();
  });

  window.addEventListener('popstate', () => {
    const name = nameOfPage();
    if (name) openPicture(name);
    else hideViewer();
  });
  let drawing = false;
  window.addEventListener('scroll', () => {
    if (drawing) return;
    drawing = true;
    requestAnimationFrame(() => { drawing = false; draw(); });
  }, { passive: true });
  new ResizeObserver(() => {
    if ($('wall').clientWidth !== S.width) layout(true);
    else draw();
  }).observe(document.body);
  window.addEventListener('resize', draw);
  document.addEventListener('visibilitychange', check);
  setInterval(check, CHECK);

  if (nameOfPage()) openPicture(nameOfPage());
  layout(false);
}

start();

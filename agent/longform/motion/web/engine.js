/* Spec Sheet motion engine.
 * mount(spec) builds one graphic; seek(t) sets its exact state at time t
 * (seconds). Nothing here reads the wall clock and nothing animates by
 * itself, so the same (spec, t) always gives the same pixels. */
'use strict';
const T = {};      // templates: T[type] = {v: [layoutFn, ...]}
const FURN = {};   // per-theme furniture: FURN[name](C)
let S = null;
window.__errors = [];
window.addEventListener('error', e => window.__errors.push(String(e.message)));

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, p) => a + (b - a) * p;
const hash = n => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
function rng(seed) { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

const E = {
  lin: p => p, out: p => 1 - Math.pow(1 - p, 3), out5: p => 1 - Math.pow(1 - p, 5),
  in: p => p * p * p, io: p => p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2,
  back: p => Math.max(0, 1 + 2.7 * Math.pow(p - 1, 3) + 1.7 * Math.pow(p - 1, 2)),
  elastic: p => p <= 0 ? 0 : p >= 1 ? 1 : Math.pow(2, -9 * p) * Math.sin((p * 10 - .75) * 2.0944) + 1,
  expo: p => p >= 1 ? 1 : 1 - Math.pow(2, -10 * p),
  over: p => Math.max(0, 1 + 1.8 * Math.pow(p - 1, 3) + .8 * Math.pow(p - 1, 2)),
};
function ease(n) {
  if (typeof n === 'function') return n;
  if (typeof n === 'string' && n.startsWith('step')) { const k = +n.slice(4) || 8; return p => p >= 1 ? 1 : Math.min(1, Math.floor(p * k) / (k - 1)); }
  return E[n] || E.out;
}

/* Motion personalities: how things arrive. Independent of the theme.
 * mode: pop (scale-in with overshoot) | rise (slow drift up) | snap (stepped jump) | type (typed-out reveal)
 *       | glitch (torn flicker) | mask (wipe-reveal that overshoots).
 * count: bounce (overshoots the number) | out (smooth) | tick (odometer steps) | type (digits typed)
 *        | scramble (random digits lock in) | rush (lands almost at once).
 * gap is kept small: staggered rows must all be legible by ~2.2 s. */
const PERS = {
  snappy:     { ease: 'back',   dur: .45, gap: .06, mode: 'pop',    count: 'bounce',   dist: 70 },
  cinematic:  { ease: 'out5',   dur: .95, gap: .09, mode: 'rise',   count: 'out',      dist: 34 },
  mechanical: { ease: 'step7',  dur: .5,  gap: .07, mode: 'snap',   count: 'tick',     dist: 90 },
  typewriter: { ease: 'lin',    dur: .5,  gap: .09, mode: 'type',   count: 'type',     dist: 0 },
  glitch:     { ease: 'out',    dur: .45, gap: .06, mode: 'glitch', count: 'scramble', dist: 46 },
  kinetic:    { ease: 'expo',   dur: .65, gap: .06, mode: 'mask',   count: 'rush',     dist: 120 },
};
const VEC = { u: [0, 1], d: [0, -1], l: [-1, 0], r: [1, 0], n: [0, 0] };

function st(el) { return el.__s || (el.__s = { x: 0, y: 0, s: 1, r: 0, o: 1, sx: 1, sy: 1, k: 0, cl: '' }); }
function put(el) {
  const s = el.__s;
  el.style.transform = `translate(${s.x.toFixed(2)}px,${s.y.toFixed(2)}px) rotate(${s.r.toFixed(3)}deg) skewX(${s.k.toFixed(3)}deg) scale(${(s.s * s.sx).toFixed(4)},${(s.s * s.sy).toFixed(4)})`;
  el.style.opacity = s.o.toFixed(3);
  el.style.clipPath = s.cl;
}
const KEYS = new Set(['x', 'y', 's', 'r', 'o', 'sx', 'sy', 'k']);

function runTw(w, t) {
  const p = w.e(clamp((t - w.t0) / Math.max(w.t1 - w.t0, 1e-6)));
  if (w.fn) { w.fn(p, t); return; }
  const el = w.el, s = st(el); let box = false;
  for (const k in w.props) {
    const [a, b] = w.props[k];
    if (KEYS.has(k)) { s[k] = lerp(a, b, p); box = true; }
    else if (k === 'cl') { box = true; s.cl = p >= 1 ? '' : `inset(${a.map((v, i) => lerp(v, b[i], p).toFixed(2) + '%').join(' ')})`; }
    else if (k[0] === '@') el.setAttribute(k.slice(1), lerp(a, b, p));
    else if (k[0] === '-') el.style.setProperty(k, lerp(a, b, p));
    else el.style[k] = lerp(a, b, p) + (w.units && w.units[k] || 'px');
  }
  if (box) put(el);
}

function seek(t) {
  for (const w of S.tws) runTw(w, t);
  for (const f of S.amb) f(t);
  S.t = t;
}

const NUMRE = /^([^\d\-]*)(-?\d[\d,]*(?:\.\d+)?)([\s\S]*)$/;
function parseNum(s) { const m = NUMRE.exec(String(s).trim()); return m ? parseFloat(m[2].replace(/,/g, '')) : NaN; }
window.parseNum = parseNum;

function makeCtx(spec) {
  const W = spec.w, H = spec.h, portrait = H > W, u = Math.min(W, H) / 1080;
  const root = document.getElementById('root');
  const stage = document.createElement('div'); stage.className = 'stage';
  const C = {
    W, H, portrait, u, root, stage, theme: spec.theme, data: spec.data, dur: spec.duration, pers: PERS[spec.pers] || PERS.snappy,
    base: .3, rnd: rng(spec.seed || 1), accent: spec.accent, variant: spec.variant,
    box: portrait ? { x: W * .06, y: H * .085, w: W * .88, h: H * .585 } : { x: W * .06, y: H * .135, w: W * .88, h: H * .765 },
    checks: [],
  };
  S.pers = C.pers;
  C.el = (tag, cls, parent, text) => { const e = document.createElement(tag || 'div'); if (cls) e.className = cls; if (text != null) e.textContent = text; (parent || stage).appendChild(e); return e; };
  C.abs = (cls, parent, x, y, w, h, text) => { const e = C.el('div', cls, parent, text); const s = e.style; s.position = 'absolute'; s.left = x + 'px'; s.top = y + 'px'; if (w != null) s.width = w + 'px'; if (h != null) s.height = h + 'px'; return e; };
  C.tw = (el, props, t0, dur, e = 'out', units) => { S.tws.push({ el, props, t0, t1: t0 + dur, e: ease(e), units }); S.ev.push([t0, t0 + dur]); if (el) { st(el); } return t0 + dur; };
  C.run = (t0, dur, fn, e = 'out') => { S.tws.push({ fn, t0, t1: t0 + dur, e: ease(e) }); S.ev.push([t0, t0 + dur]); return t0 + dur; };
  C.amb = f => { S.amb.push(f); S.ambient = true; };
  C.sz = n => n * u;
  /* hidden measurer: same classes as the real element, so fonts match */
  const meas = document.createElement('div'); meas.style.cssText = 'position:absolute;left:-9999px;top:0;visibility:hidden;white-space:nowrap'; stage.appendChild(meas);
  C.measure = (cls, text, size, wrapW, extra) => {
    const e = document.createElement('span'); e.className = cls; e.style.fontSize = size + 'px'; e.style.cssText += (extra || '') + ';display:inline-block;' + (wrapW ? `white-space:normal;width:${wrapW}px;` : '');
    e.textContent = text; meas.appendChild(e); const r = e.getBoundingClientRect(), sw = wrapW ? e.scrollWidth : 0; meas.removeChild(e); return { w: Math.max(r.width, sw), h: r.height };
  };
  /* text that is always sized to fit its box: shrinks, then wraps */
  C.fitSize = (cls, text, size, maxW, maxH, min, wrapFirst) => {
    min = min || size * .45; let s = size, wrap = !!wrapFirst;
    for (let i = 0; i < 40; i++) {
      const m = C.measure(cls, text, s, wrap ? maxW : 0);
      if (m.w <= maxW + .5 && (!maxH || m.h <= maxH + .5)) break;
      if (!wrap && s <= min * 1.0001) { wrap = true; s = Math.min(size, s * 1.25); continue; }
      s *= .93; if (s < min * .6) break;
    }
    return { size: s, wrap };
  };
  C.txt = (parent, cls, text, o = {}) => {
    const e = C.el(o.tag || 'div', cls, parent); e.textContent = text; const size = o.size || 40;
    const f = C.fitSize(cls, text, size * u, o.maxW ? o.maxW : 1e5, o.maxH, (o.min || size * .45) * u, o.wrap);
    e.style.fontSize = f.size + 'px'; if (f.wrap) { e.style.whiteSpace = 'normal'; if (o.maxW) e.style.width = o.maxW + 'px'; } else e.style.whiteSpace = 'nowrap';
    if (o.color) e.style.color = o.color; if (o.align) e.style.textAlign = o.align;
    return e;
  };
  C.check = (name, value, bound) => { C.checks.push({ name, value, bound, ok: value <= bound + 1e-9 }); };
  /* personality-driven entrance */
  C.enter = (el, i = 0, o = {}) => {
    const P = C.pers, d = o.dur || P.dur, at = o.at != null ? o.at : C.base, st0 = i * (o.gap != null ? o.gap : P.gap);
    /* long lists squeeze their stagger so the last item still lands by ~2 s */
    const cap = Math.max(.05, 2 - d - at), kn = cap * .6, t0 = at + (st0 <= kn ? st0 : kn + (cap - kn) * (1 - Math.exp(-(st0 - kn) / (cap - kn))));
    const dist = (o.dist != null ? o.dist : P.dist) * u, v = VEC[o.dir || 'u'], ox = v[0] * dist, oy = v[1] * dist;
    const mode = o.mode || P.mode;
    if (mode === 'pop') { C.tw(el, { x: [ox * .5, 0], y: [oy * .5, 0], s: [.72, 1] }, t0, d, 'back'); C.tw(el, { o: [0, 1] }, t0, d * .4, 'out'); }
    else if (mode === 'rise') { C.tw(el, { x: [ox * .6, 0], y: [oy * .6, 0], o: [0, 1] }, t0, d, 'out5'); }
    else if (mode === 'snap') { C.tw(el, { x: [ox, 0], y: [oy, 0] }, t0, d, 'step6'); C.tw(el, { o: [0, 1] }, t0, .04, 'step2'); }
    else if (mode === 'type') { const n = clamp((el.textContent || '').length, 6, 30); C.tw(el, { cl: [[0, 100, 0, 0], [0, 0, 0, 0]], o: [1, 1] }, t0, d + n * .012, 'step' + Math.round(n)); }
    else if (mode === 'glitch') {
      const sd = Math.floor(hash(i * 7 + 3) * 999);
      C.run(t0, d, (p, t) => {
        const s = st(el), f = Math.floor(t * 30);
        if (p >= 1) { s.x = 0; s.y = 0; s.o = 1; s.cl = ''; el.style.removeProperty('--gx'); put(el); return; }
        if (p <= 0) { s.o = 0; s.x = 0; s.y = 0; s.cl = ''; put(el); return; }
        const a = hash(f * 3.1 + sd), b = hash(f * 5.7 + sd + 1);
        s.o = a < .22 ? 0 : 1; s.x = (b - .5) * dist * (1 - p) * 1.4; s.y = (a - .5) * dist * .2 * (1 - p);
        const top = Math.floor(a * 60), bot = Math.floor(b * 40); s.cl = `inset(${top * (1 - p)}% 0 ${bot * (1 - p)}% 0)`;
        el.style.setProperty('--gx', (6 * (1 - p) * (b > .5 ? 1 : -1)).toFixed(1) + 'px'); put(el);
      }, 'lin');
    }
    else {
      const hide = { u: [100, 0, 0, 0], d: [0, 0, 100, 0], l: [0, 100, 0, 0], r: [0, 0, 0, 100], n: [100, 0, 0, 0] }[o.dir || 'u'];
      C.tw(el, { cl: [hide, [0, 0, 0, 0]], o: [1, 1] }, t0, d, 'expo');
      C.tw(el, { x: [ox * .35, 0], y: [oy * .35 || dist * .35, 0], sy: [1.12, 1] }, t0, d * 1.1, 'back');
    }
    return t0 + d;
  };
  C.enterAll = (els, o = {}) => els.forEach((e, i) => C.enter(e, i, o));
  /* counting number: keeps prefix, suffix, decimals and thousands separators */
  C.num = (el, str, t0, dur, o = {}) => {
    str = String(str); const m = NUMRE.exec(str.trim());
    if (!m) { el.textContent = str; C.enter(el, 0, { at: t0 }); return; }
    const raw = m[2].replace(/,/g, ''), target = parseFloat(raw), dec = raw.includes('.') ? raw.split('.')[1].length : 0, comma = m[2].includes(',');
    const from = o.from != null ? o.from : 0, mode = o.count || C.pers.count;
    const fmt = v => { let s = v.toFixed(dec); if (comma) { const [a, b] = s.split('.'); s = a.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (b ? '.' + b : ''); } return m[1] + s + m[3]; };
    const ez = { out: 'out5', tick: 'lin', scramble: 'out', type: 'lin', bounce: 'over', rush: 'expo' }[mode] || 'out5';
    const len = dur * (mode === 'rush' ? .7 : mode === 'type' ? .8 : 1);
    el.textContent = str;
    let tw;
    C.run(t0, len, (p, t) => {
      el.style.visibility = t < tw.t0 - 1e-6 ? 'hidden' : '';
      if (t >= tw.t1 - 1e-6) { el.textContent = str; return; }
      if (mode === 'type') {
        const k = Math.min(str.length, Math.floor(p * (str.length + 1)));
        el.textContent = ''; el.appendChild(document.createTextNode(str.slice(0, k)));
        const rest = C.el('span', '', el, str.slice(k)); rest.style.visibility = 'hidden';
        return;
      }
      if (mode === 'tick') p = Math.floor(p * 10) / 10;
      let s = fmt(lerp(from, target, p));
      if (mode === 'scramble') {
        const f = Math.floor(t * 30), n = s.length;
        s = s.split('').map((c, i) => /\d/.test(c) && p < .55 + .4 * (i / n) ? String(Math.floor(hash(f * 9.1 + i) * 10)) : c).join('');
      }
      el.textContent = s;
    }, ez);
    tw = S.tws[S.tws.length - 1];
  };

  /* header block: kicker + title; returns the free rectangle below it */
  C.head = (title, kicker, o = {}) => {
    const b = C.box; let y = b.y; const al = o.align || 'l', w = o.w || b.w, x = o.x != null ? o.x : b.x, els = [];
    if (kicker) { const k = C.txt(C.stage, 'm acc', kicker, { size: 22, maxW: w, align: al }); k.style.cssText += `;position:absolute;left:${x}px;top:${y}px;width:${w}px`; C.enter(k, 0, { dir: 'd', dist: 30 }); y += 22 * 1.5 * u; els.push(k); }
    if (title) { const t = C.txt(C.stage, 'h', title, { size: o.size || (portrait ? 54 : 64), maxW: w, maxH: (o.size || 64) * 2.1 * u, align: al, min: 30 }); t.style.cssText += `;position:absolute;left:${x}px;top:${y}px;width:${w}px`; C.enter(t, 1, { dir: 'd', dist: 30 }); const h = C.measure('h', title, parseFloat(t.style.fontSize), t.style.whiteSpace === 'normal' ? w : 0).h; y += h + 22 * u; els.push(t); }
    return { x, y: y + (o.gap || 8) * u, w, h: b.y + b.h - y - (o.gap || 8) * u, els };
  };
  const NS = 'http://www.w3.org/2000/svg';
  C.svg = (parent, x, y, w, h) => { const s = document.createElementNS(NS, 'svg'); s.setAttribute('viewBox', `0 0 ${w} ${h}`); s.setAttribute('width', w); s.setAttribute('height', h); s.style.cssText = `position:absolute;left:${x}px;top:${y}px;overflow:visible`; s.classList.add('sv'); (parent || stage).appendChild(s); return s; };
  C.sv = (svg, tag, attrs) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); svg.appendChild(e); return e; };
  C.arc = (cx, cy, r, a0, a1) => { const p = a => [cx + r * Math.cos(a), cy + r * Math.sin(a)], [x0, y0] = p(a0), [x1, y1] = p(a1); return `M${x0.toFixed(2)} ${y0.toFixed(2)}A${r} ${r} 0 ${Math.abs(a1 - a0) > Math.PI ? 1 : 0} ${a1 > a0 ? 1 : 0} ${x1.toFixed(2)} ${y1.toFixed(2)}`; };
  C.draw = (path, t0, dur, e = 'io') => { const L = path.getTotalLength ? path.getTotalLength() : 1000; path.setAttribute('stroke-dasharray', L + ' ' + L); C.run(t0, dur, p => path.setAttribute('stroke-dashoffset', L * (1 - p)), e); return L; };
  /* grow a bar's width/height; value labels count alongside */
  C.grow = (el, axis, from, to, t0, dur, e) => C.tw(el, { [axis]: [from, to] }, t0, dur, e || (C.pers.mode === 'snap' ? 'step8' : 'out5'));
  C.cols = (n, w, gap) => { const cw = (w - gap * (n - 1)) / n; return Array.from({ length: n }, (_, i) => ({ x: i * (cw + gap), w: cw })); };
  C.pick = a => a[Math.floor(C.rnd() * a.length)];
  C.settle = () => S.tws.reduce((m, w) => Math.max(m, w.t1), 0);
  return C;
}

/* nice axis: the maximum is always >= the largest value */
function niceScale(vals, ticks = 5) {
  const mx = Math.max(...vals.filter(isFinite), 0), mn = Math.min(0, ...vals.filter(isFinite));
  const span = (mx - mn) || 1, raw = span / ticks, mag = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / mag;
  const step = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * mag;
  const max = Math.ceil(mx / step - 1e-9) * step, min = Math.floor(mn / step + 1e-9) * step;
  const out = []; for (let v = min; v <= max + step * .001; v += step) out.push(+v.toFixed(10));
  return { min, max, step, ticks: out };
}
window.niceScale = niceScale;
const fmtN = (v, dec) => { const d = dec == null ? (Math.abs(v) < 10 && v % 1 ? 1 : 0) : dec; return v.toFixed(d).replace(/\B(?=(\d{3})+(?!\d))/g, ','); };
window.fmtN = fmtN;

async function mount(spec) {
  const th = spec.theme, root = document.getElementById('root');
  root.innerHTML = ''; root.style.width = spec.w + 'px'; root.style.height = spec.h + 'px';
  root.dataset.theme = th.name; root.dataset.pers = spec.pers; root.dataset.v = spec.variant;
  root.removeAttribute('style'); root.style.width = spec.w + 'px'; root.style.height = spec.h + 'px';
  const vars = Object.assign({}, th.vars, spec.accent || {});
  for (const k in vars) root.style.setProperty('--' + k, vars[k]);
  S = { tws: [], ev: [], amb: [], ambient: false, t: 0, spec };
  window.__errors.length = 0;
  const C = makeCtx(spec); window.C = C;
  const bg = C.el('div', 'bg', root); const fx = C.el('div', 'fx', root);
  root.appendChild(C.stage);
  const fams = new Set(); for (const k of ['fh', 'fb', 'fm']) fams.add(vars[k]);
  await Promise.all([...fams].flatMap(f => [400, 600, 700, 900].map(w => document.fonts.load(`${w} 40px ${f.split(',')[0]}`))));
  await document.fonts.ready;
  const tpl = T[spec.type]; if (!tpl) throw new Error('no template ' + spec.type);
  C.bgEl = bg; C.fx = fx;
  (FURN[th.furn] || FURN.spec)(C);
  tpl.v[spec.variant % tpl.v.length](C, spec.data || {});
  brand(C);
  C.stage.style.setProperty('--gx', '0px');
  /* every entrance is legible by 2.2 s whatever the personality or template: squeeze the whole timeline if it runs over */
  const lim = 2.2, over = C.settle();
  if (over > lim && over < 4) { const k = lim / over; for (const w of S.tws) { w.t0 *= k; w.t1 *= k; } S.ev = S.ev.map(([a, b]) => [a * k, b * k]); }
  seek(0);
  return { settle: C.settle(), events: S.ev, ambient: S.ambient, checks: C.checks, errors: window.__errors.slice() };
}

function brand(C) {
  const b = C.el('div', 'bug', C.fx); const u = C.u;
  b.style.cssText = `position:absolute;left:${C.W * .035}px;top:${C.H * (C.portrait ? .03 : .045)}px;font-size:${22 * u}px;`;
  const bgc = (C.theme.vars.bg || '#000').replace('#', ''), lum = (.299 * parseInt(bgc.slice(0, 2), 16) + .587 * parseInt(bgc.slice(2, 4), 16) + .114 * parseInt(bgc.slice(4, 6), 16)) / 255;
  if (lum > .6) b.classList.add('plate');
  const ic = C.el('span', 'bugi', b); for (let i = 0; i < 3; i++) C.el('i', '', ic);
  C.el('b', '', b, 'Spec Sheet');
  if (C.pers.mode !== 'type') C.enter(b, 0, { at: .05, dur: .5, dir: 'l', dist: 24, mode: 'rise' });
}

/* QA: what a viewer would call a layout bug */
function audit() {
  seek(S.spec.duration > 0 ? Math.max(C_settle(), 0) + .01 : 1);
  const W = S.spec.w, H = S.spec.h, out = { overflow: [], offscreen: [], overlap: [], checks: window.C.checks.filter(c => !c.ok), errors: window.__errors.slice() };
  const els = [...document.querySelectorAll('.stage *')].filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()));
  const boxes = [];
  for (const e of els) {
    const cs = getComputedStyle(e); if (cs.visibility === 'hidden' || +cs.opacity < .05) continue;
    let o = 1, p = e; while (p && p !== document.body) { o *= +getComputedStyle(p).opacity; p = p.parentElement; } if (o < .05) continue;
    const r = document.createRange(); r.selectNodeContents(e); const b = r.getBoundingClientRect(); if (!b.width) continue;
    const lab = (e.className || e.tagName) + ':' + e.textContent.trim().slice(0, 24);
    if (!e.closest('[data-bleed]') && (b.left < -1 || b.top < -1 || b.right > W + 1 || b.bottom > H + 1)) out.offscreen.push(lab);
    if (e.clientWidth > 0 && e.scrollWidth > e.clientWidth + 2 && cs.overflowX !== 'visible') out.overflow.push(lab);
    let a = e.parentElement; while (a && !a.classList.contains('stage')) { const ac = getComputedStyle(a); if (ac.overflow === 'hidden' || ac.overflowX === 'hidden') { const ar = a.getBoundingClientRect(); if (b.left < ar.left - 1 || b.right > ar.right + 1 || b.top < ar.top - 1 || b.bottom > ar.bottom + 1) out.overflow.push(lab + '@clip'); } a = a.parentElement; }
    if (!e.closest('[data-layer]')) boxes.push({ e, b, lab });
  }
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const A = boxes[i], B = boxes[j]; if (A.e.contains(B.e) || B.e.contains(A.e)) continue;
    const w = Math.min(A.b.right, B.b.right) - Math.max(A.b.left, B.b.left), h = Math.min(A.b.bottom, B.b.bottom) - Math.max(A.b.top, B.b.top);
    if (w > 2 && h > 2 && w * h > .12 * Math.min(A.b.width * A.b.height, B.b.width * B.b.height)) out.overlap.push(A.lab + ' x ' + B.lab);
  }
  return out;
}
function C_settle() { return window.C.settle(); }
window.mount = mount; window.seek = seek; window.audit = audit; window.__types = () => Object.fromEntries(Object.entries(T).map(([k, v]) => [k, v.v.length]));

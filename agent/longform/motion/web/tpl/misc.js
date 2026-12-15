/* Quote, source, countdown, meter, regions, keyword, callouts, stat, card. */
(function () {
  const S = x => String(x == null ? '' : x);
  const DIM = 'color-mix(in srgb,var(--ink) 24%,var(--bg))';
  const place = (e, css) => { e.style.cssText += ';position:absolute;' + css; return e; };
  const wrapTxt = (C, parent, cls, text, size, w, h, o = {}) => { const e = C.txt(parent, cls, text, Object.assign({ size, maxW: w, maxH: h, wrap: true }, o)); e.style.whiteSpace = 'normal'; e.style.width = w + 'px'; return e; };

  /* --------------------------------------------------------------- stat */
  function stat(C, d, V) {
    const u = C.u, val = S(d.value), lab = S(d.label), ctx = S(d.context); if (!val) return;
    const b = C.box; let cy = b.y + b.h / 2;
    if (V === 0) {
      const big = C.txt(C.stage, 'n acc', val, { size: C.portrait ? 300 : 420, maxW: b.w * (C.portrait ? 1 : .62), min: 50 }); const m = C.measure('n', val, parseFloat(big.style.fontSize)); place(big, `left:${b.x}px;top:${cy - m.h / 2 - 20 * u}px`); C.num(big, val, C.base, 1.2); C.enter(big, 0, { at: C.base - .05, mode: 'rise', dist: 30 });
      const k = C.txt(C.stage, 'm acc', lab, { size: 30, maxW: b.w * .6 }); place(k, `left:${b.x + 4 * u}px;top:${cy - m.h / 2 - 70 * u}px`); C.enter(k, 0, { dir: 'd', dist: 20 });
      const rl = C.abs('bgA', C.stage, b.x, cy + m.h / 2 + 4 * u, b.w * .2, 8 * u); rl.style.transformOrigin = '0 50%'; C.tw(rl, { sx: [0, 1] }, C.base + .4, .8, 'expo');
      if (ctx) { const c = wrapTxt(C, C.stage, 'b', ctx, 40, C.portrait ? b.w : b.w * .32, 220 * u, { min: 18 }); place(c, C.portrait ? `left:${b.x}px;top:${cy + m.h / 2 + 50 * u}px;color:var(--ink)` : `right:${C.W - b.x - b.w}px;top:${cy - 40 * u}px`); C.enter(c, 3, { dir: 'l', dist: 40 }); }
    } else if (V === 1) { // centred, rings
      let cy2 = cy; const sv = C.svg(C.stage, 0, 0, C.W, C.H), cx = C.W / 2, r = Math.min(b.w, b.h) * (C.portrait ? .42 : .38); cy -= 40 * u;
      [1, .8, .6].forEach((k, i) => { const c = C.sv(sv, 'circle', { cx, cy, r: r * k, fill: 'none', stroke: i ? 'var(--line)' : 'var(--a)', 'stroke-width': i ? 2 : 4, opacity: i ? .7 : 1 }); C.run(C.base + i * .12, .9, p => c.setAttribute('r', r * k * (.7 + .3 * p)), 'out5'); if (!i) C.draw(c, C.base, 1.2, 'io'); });
      const big = C.txt(C.stage, 'n', val, { size: 250, maxW: r * 1.5, min: 40 }); const m = C.measure('n', val, parseFloat(big.style.fontSize)); place(big, `left:${cx - m.w / 2}px;top:${cy - m.h / 2 - 20 * u}px`); C.num(big, val, C.base, 1.2);
      const k = C.txt(C.stage, 'm acc', lab, { size: 28, maxW: r * 1.5 }); place(k, `left:${cx - C.measure('m', lab, parseFloat(k.style.fontSize)).w / 2}px;top:${cy + m.h / 2 + 4 * u}px`); C.enter(k, 2, { dir: 'u', dist: 24 });
      if (ctx) { const c = wrapTxt(C, C.stage, 'b', ctx, 32, Math.min(b.w, 900 * u), 140 * u, { align: 'center', min: 16 }); place(c, `left:${cx - Math.min(b.w, 900 * u) / 2}px;top:${cy + r + 40 * u}px;text-align:center;color:var(--mute)`); C.enter(c, 4, { dir: 'u', dist: 20 }); }
    } else { // accent strip carrying the label, giant number under it, context behind a heavy rule
      const bh = 92 * u, big = C.txt(C.stage, 'n', val, { size: C.portrait ? 270 : 360, maxW: b.w, min: 50 }), m = C.measure('n', val, parseFloat(big.style.fontSize));
      let ch = 0, c = null; if (ctx) { c = wrapTxt(C, C.stage, 'b', ctx, 36, b.w * (C.portrait ? 1 : .7) - 30 * u, 150 * u, { min: 16 }); ch = C.measure('b', ctx, parseFloat(c.style.fontSize), b.w * (C.portrait ? 1 : .7) - 30 * u).h; }
      const top = cy - (bh + 30 * u + m.h + (ctx ? 36 * u + ch : 0)) / 2;
      const band = C.abs('bgA', C.stage, b.x, top, b.w, bh); band.style.transformOrigin = '0 50%'; C.tw(band, { sx: [0, 1] }, .05, .7, 'expo');
      const k = C.txt(C.stage, 'h', lab, { size: 46, maxW: b.w - 56 * u, min: 18 }); k.style.color = 'var(--ona)'; place(k, `left:${b.x + 28 * u}px;top:${top + (bh - C.measure('h', lab, parseFloat(k.style.fontSize)).h) / 2}px`); C.enter(k, 0, { at: C.base, dir: 'l', dist: 40 });
      place(big, `left:${b.x}px;top:${top + bh + 30 * u}px`); C.num(big, val, C.base + .2, 1.2); C.enter(big, 1, { dir: 'l', dist: 80 });
      if (c) { place(c, `left:${b.x}px;top:${top + bh + 30 * u + m.h + 36 * u}px;border-left:${8 * u}px solid var(--a);padding-left:${22 * u}px;color:var(--ink)`); C.enter(c, 3, { dir: 'u', dist: 20 }); }
    }
  }
  T.stat_giant = { v: [(C, d) => stat(C, d, 0), (C, d) => stat(C, d, 1), (C, d) => stat(C, d, 2)] };

  /* --------------------------------------------------------------- card */
  function card(C, d, V) {
    const u = C.u, t = S(d.title), b = C.box, cy = b.y + b.h / 2; if (!t) return;
    if (V === 0) { // framed name
      const w = b.w * .9, h = Math.min(b.h * .7, 420 * u), fr = C.abs('', C.stage, b.x + (b.w - w) / 2, cy - h / 2, w, h); fr.style.border = '4px solid var(--a)'; fr.dataset.layer = 1; C.tw(fr, { cl: [[0, 100, 100, 0], [0, 0, 0, 0]] }, .1, .9, 'expo');
      const n = wrapTxt(C, C.stage, 'h', t, 150, w * .86, h * .6, { align: 'center', min: 30 }); const m = C.measure('h', t, parseFloat(n.style.fontSize), w * .86); place(n, `left:${b.x + (b.w - w * .86) / 2}px;top:${cy - m.h / 2}px;text-align:center`); C.enter(n, 1);
      if (d.kicker) { const k = C.txt(C.stage, 'tag', S(d.kicker), { size: 26, maxW: w * .5 }); place(k, `left:${b.x + (b.w - w) / 2 + 30 * u}px;top:${cy - h / 2 - 16 * u}px`); C.enter(k, 0, { dir: 'd', dist: 20 }); }
    } else if (V === 1) { // left aligned with rule and kicker
      const n = wrapTxt(C, C.stage, 'h', t, 190, b.w * .82, b.h * .6, { min: 30 }); const m = C.measure('h', t, parseFloat(n.style.fontSize), b.w * .82); place(n, `left:${b.x}px;top:${cy - m.h / 2}px`); C.enter(n, 1, { dir: 'l', dist: 100 });
      const r = C.abs('bgA', C.stage, b.x, cy + m.h / 2 + 22 * u, b.w * .3, 10 * u); r.style.transformOrigin = '0 50%'; C.tw(r, { sx: [0, 1] }, C.base + .4, .8, 'expo');
      const k = C.txt(C.stage, 'm acc', S(d.kicker || 'In the frame'), { size: 28, maxW: b.w * .6 }); place(k, `left:${b.x}px;top:${cy - m.h / 2 - 50 * u}px`); C.enter(k, 0);
    } else { // stacked slab
      const sl = C.abs('bgA', C.stage, 0, cy - 150 * u, C.W, 300 * u); sl.style.transformOrigin = '0 50%'; C.tw(sl, { sx: [0, 1] }, .05, .7, 'expo');
      const n = wrapTxt(C, C.stage, 'h', t, 150, b.w * .9, 260 * u, { align: 'center', min: 30 }); const m = C.measure('h', t, parseFloat(n.style.fontSize), b.w * .9); place(n, `left:${b.x + b.w * .05}px;top:${cy - m.h / 2}px;text-align:center;color:var(--ona)`); C.enter(n, 1);
      const k = C.txt(C.stage, 'm', S(d.kicker || 'In the frame'), { size: 26, maxW: b.w }); place(k, `left:${b.x}px;top:${cy - 210 * u}px;color:var(--ink)`); C.enter(k, 0, { dir: 'd', dist: 20 });
    }
  }
  T.card_name = { v: [(C, d) => card(C, d, 0), (C, d) => card(C, d, 1), (C, d) => card(C, d, 2)] };

  /* -------------------------------------------------------------- quote */
  function quote(C, d, V) {
    const u = C.u, text = S(d.text), src = S(d.source), role = S(d.role), b = C.box, cy = b.y + b.h / 2; if (!text) return;
    if (V === 0) {
      const q = C.txt(C.stage, 'h acc', '“', { size: 520, maxW: 600 * u }); place(q, `left:${b.x - 10 * u}px;top:${b.y - 120 * u}px;line-height:1;opacity:.9`); q.dataset.layer = 1; q.dataset.bleed = 1; C.tw(q, { s: [.5, 1], o: [0, 1] }, .1, .8, 'back');
      const t = wrapTxt(C, C.stage, 'h', text, 72, b.w * .9, b.h * .6, { min: 24 }); t.style.textTransform = 'none'; const m = C.measure('h', text, parseFloat(t.style.fontSize), b.w * .9, 'text-transform:none'); place(t, `left:${b.x}px;top:${cy - m.h / 2 + 20 * u}px`); C.enter(t, 1, { dir: 'u', dist: 40 });
      const s = C.txt(C.stage, 'm acc', src + (role ? '  /  ' + role : ''), { size: 28, maxW: b.w }); place(s, `left:${b.x}px;top:${cy + m.h / 2 + 50 * u}px`); C.enter(s, 3, { dir: 'l', dist: 30 });
    } else if (V === 1) { // card
      const w = Math.min(b.w, 1300 * u), h = Math.min(b.h * .86, 640 * u), c = C.abs('panel', C.stage, b.x + (b.w - w) / 2, cy - h / 2, w, h); c.style.cssText += `;padding:${50 * u}px;display:flex;flex-direction:column;justify-content:space-between;border-left:${14 * u}px solid var(--a)`;
      const t = wrapTxt(C, c, 'b', text, 58, w - 100 * u, h - 190 * u, { min: 20 }); t.style.fontWeight = 600;
      const f = C.el('div', 'row', c); f.style.cssText = `align-items:center;gap:${18 * u}px`; const tg = C.txt(f, 'tag', src, { size: 26, maxW: w * .5 }); if (role) C.txt(f, 'm', role, { size: 22, maxW: w * .4 }); C.enter(c, 0, { dir: 'u', dist: 80 });
    } else { // centred with bars
      const t = wrapTxt(C, C.stage, 'h', text, 76, b.w * .86, b.h * .55, { align: 'center', min: 24 }); t.style.textTransform = 'none'; const m = C.measure('h', text, parseFloat(t.style.fontSize), b.w * .86, 'text-transform:none'); place(t, `left:${b.x + b.w * .07}px;top:${cy - m.h / 2}px;text-align:center`); C.enter(t, 1, { dir: 'u', dist: 40 });
      [-1, 1].forEach((k, i) => { const r = C.abs('bgA', C.stage, b.x + b.w * .07, cy + (k * (m.h / 2 + 50 * u)) - 3 * u, b.w * .86, 6 * u); r.style.transformOrigin = k < 0 ? '0 50%' : '100% 50%'; C.tw(r, { sx: [0, 1] }, C.base + i * .2, .8, 'expo'); });
      const s = C.txt(C.stage, 'm', src + (role ? ', ' + role : ''), { size: 28, maxW: b.w }); place(s, `left:${b.x}px;width:${b.w}px;text-align:center;top:${cy + m.h / 2 + 90 * u}px;color:var(--ink)`); C.enter(s, 3);
    }
  }
  T.quote_big = { v: [(C, d) => quote(C, d, 0), (C, d) => quote(C, d, 1), (C, d) => quote(C, d, 2)] };

  function source(C, d, V) {
    const u = C.u, o = S(d.outlet), h = S(d.headline), dt = S(d.date), b = C.box, cy = b.y + b.h / 2; if (!h) return;
    if (V === 0) { // article card
      const w = Math.min(b.w, 1400 * u), ht = Math.min(b.h * .82, 620 * u), c = C.abs('panel', C.stage, b.x + (b.w - w) / 2, cy - ht / 2, w, ht); c.style.cssText += ';overflow:hidden';
      const bar = C.el('div', '', c); bar.style.cssText = `height:${86 * u}px;background:var(--a);display:flex;align-items:center;padding:0 ${36 * u}px;justify-content:space-between`; const t = C.txt(bar, 'h', o || 'Report', { size: 44, maxW: w * .6 }); t.style.color = 'var(--ona)'; if (dt) { const dd = C.txt(bar, 'm', dt, { size: 20, maxW: w * .3 }); dd.style.color = 'var(--ona)'; }
      const hl = wrapTxt(C, c, 'h', h, 74, w - 100 * u, ht - 240 * u, { min: 24 }); hl.style.cssText += `;margin:${44 * u}px ${50 * u}px 0;width:${w - 100 * u}px;text-transform:none`; hl.style.textTransform = 'none';
      for (let i = 0; i < 3; i++) { const l = C.el('div', 'bgL', c); l.style.cssText = `height:${12 * u}px;margin:${16 * u}px ${50 * u}px 0;width:${(70 - i * 14)}%;opacity:.6`; }
      C.enter(c, 0, { dir: 'u', dist: 90 });
    } else if (V === 1) { // big outlet
      const t = C.txt(C.stage, 'h acc', o || 'Report', { size: 170, maxW: b.w, min: 40 }); const m = C.measure('h', o || 'Report', parseFloat(t.style.fontSize)); place(t, `left:${b.x}px;top:${cy - m.h - 40 * u}px`); C.enter(t, 0, { dir: 'l', dist: 100 });
      const hl = wrapTxt(C, C.stage, 'b', '“' + h + '”', 54, b.w * .9, b.h * .4, { min: 20 }); place(hl, `left:${b.x}px;top:${cy + 10 * u}px;font-weight:600`); C.enter(hl, 2, { dir: 'u', dist: 30 });
      if (dt) { const dd = C.txt(C.stage, 'm', dt, { size: 24, maxW: b.w }); place(dd, `left:${b.x}px;top:${cy - m.h - 80 * u}px`); C.enter(dd, 1); }
    } else { // ticker strip
      const sh = 130 * u, y = cy - sh / 2, st = C.abs('bgA', C.stage, 0, y, C.W, sh); C.tw(st, { sx: [0, 1] }, .05, .6, 'expo'); st.style.transformOrigin = '0 50%';
      const lb = C.txt(C.stage, 'h', o || 'Report', { size: 50, maxW: C.W * .24 }); lb.style.color = 'var(--ona)'; place(lb, `left:${b.x}px;top:${y + sh / 2 - parseFloat(lb.style.fontSize) * .5}px`); C.enter(lb, 1, { dir: 'l', dist: 40 });
      const hl = wrapTxt(C, C.stage, 'h', h, 76, b.w * .92, b.h * .5, { min: 24 }); hl.style.textTransform = 'none'; const m = C.measure('h', h, parseFloat(hl.style.fontSize), b.w * .92, 'text-transform:none'); place(hl, `left:${b.x}px;top:${y + sh + 50 * u}px`); C.enter(hl, 2, { dir: 'u', dist: 40 });
      if (dt) { const dd = C.txt(C.stage, 'm', dt, { size: 22, maxW: 400 * u }); place(dd, `right:${C.W - b.x - b.w}px;top:${y + sh / 2 - 12 * u}px;color:var(--ona)`); C.enter(dd, 2); }
    }
  }
  T.source_card = { v: [(C, d) => source(C, d, 0), (C, d) => source(C, d, 1), (C, d) => source(C, d, 2)] };

  /* ---------------------------------------------------------- countdown */
  function countdown(C, d, V) {
    const u = C.u, days = parseNum(d.days), lab = S(d.label), date = S(d.date_text || d.date), R = C.head(lab, d.kicker || 'Release date'); const has = isFinite(days) && days >= 0;
    const cx = R.x + R.w / 2, cy = R.y + R.h / 2;
    if (V === 0) { // tiles
      const parts = has ? [[String(Math.floor(days)), 'Days'], [String(Math.floor(((days % 1) * 24) || 0)), 'Hours'], ['0', 'Minutes']].slice(0, has && days >= 1 ? 1 : 3) : [[date, 'Date']];
      const items = has ? [[String(Math.floor(days)), 'Days']] : [[date, '']]; const w = Math.min(R.w * .7, 900 * u), h = Math.min(R.h * .7, 480 * u), c = C.abs('panel', C.stage, cx - w / 2, cy - h / 2, w, h); c.style.cssText += `;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:${12 * u}px;border:${6 * u}px solid var(--a)`;
      const n = C.txt(c, 'n acc', items[0][0], { size: 360, maxW: w * .86, min: 50 }); C.num(n, items[0][0], C.base, 1.4, { from: has ? Math.floor(days) + 40 : 0, count: 'out' }); if (has) C.txt(c, 'm', 'days to go', { size: 34, maxW: w * .8 }); if (has && date) { const dd = C.txt(c, 'b', date, { size: 36, maxW: w * .8 }); dd.className += ' mute'; } C.enter(c, 0, { dir: 'u', dist: 60 });
    } else if (V === 1) { // calendar page
      const w = Math.min(R.w * .6, 760 * u), h = Math.min(R.h * .88, 620 * u), c = C.abs('', C.stage, cx - w / 2, cy - h / 2, w, h); c.style.cssText += `;background:var(--panel);border:var(--bw) solid var(--line);border-radius:var(--r);overflow:hidden;box-shadow:var(--shadow)`;
      const top = C.el('div', '', c); top.style.cssText = `height:${h * .26}px;background:var(--a);display:flex;align-items:center;justify-content:center`; const mo = C.txt(top, 'h', date || 'Launch', { size: 72, maxW: w * .86, min: 20 }); mo.style.color = 'var(--ona)';
      const body = C.el('div', '', c); body.style.cssText = `height:${h * .74}px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:${10 * u}px`; const n = C.txt(body, 'n', has ? String(Math.floor(days)) : '--', { size: 300, maxW: w * .8, min: 40 }); if (has) C.num(n, String(Math.floor(days)), C.base + .3, 1.3, { from: Math.floor(days) + 60 }); C.txt(body, 'm', has ? 'days left' : 'date set', { size: 30, maxW: w * .8 }); C.enter(c, 0, { dir: 'd', dist: 120, mode: 'pop' });
      [-1, 1].forEach(k => { const ring = C.abs('', C.stage, cx + k * w * .24 - 10 * u, cy - h / 2 - 22 * u, 20 * u, 44 * u); ring.style.cssText += ';background:var(--ink);border-radius:10px'; C.enter(ring, 1); });
    } else { // progress bar
      const n = C.txt(C.stage, 'n acc', has ? String(Math.floor(days)) : date, { size: 420, maxW: R.w * .7, min: 50 }); const m = C.measure('n', has ? String(Math.floor(days)) : date, parseFloat(n.style.fontSize)); place(n, `left:${R.x}px;top:${cy - m.h / 2 - 50 * u}px`); if (has) C.num(n, String(Math.floor(days)), C.base, 1.4, { from: Math.floor(days) + 100 });
      if (has) { const l = C.txt(C.stage, 'h', 'days to go', { size: 70, maxW: R.w * .3 }); place(l, `left:${R.x + m.w + 30 * u}px;top:${cy - 30 * u}px;${C.portrait ? 'display:none' : ''}`); C.enter(l, 2); }
      const tr = C.abs('bgL', C.stage, R.x, cy + m.h / 2 + 10 * u, R.w, 22 * u), fr = Math.max(.04, 1 - Math.min(days, 120) / 120), f = C.abs('bgA', C.stage, R.x, cy + m.h / 2 + 10 * u, R.w * fr, 22 * u); f.style.transformOrigin = '0 50%'; C.tw(f, { sx: [0, 1] }, C.base, 1.4, 'out5');
      if (date) { const dd = C.txt(C.stage, 'm', date, { size: 26, maxW: R.w }); place(dd, `left:${R.x}px;top:${cy + m.h / 2 + 52 * u}px;color:var(--ink)`); C.enter(dd, 3); }
    }
  }
  T.countdown_tiles = { v: [(C, d) => countdown(C, d, 0), (C, d) => countdown(C, d, 1), (C, d) => countdown(C, d, 2)] };

  /* -------------------------------------------------------------- meter */
  const LEVEL = { rumor: [0, 'Rumor', 'Unverified'], reported: [1, 'Reported', 'Named outlet'], confirmed: [2, 'Confirmed', 'Official'] };
  function meter(C, d, V) {
    const u = C.u, st = LEVEL[S(d.status).toLowerCase()] || LEVEL.rumor, claim = S(d.claim), src = S(d.source), b = C.box; const conf = isFinite(parseNum(d.confidence)) ? Math.min(100, Math.max(0, parseNum(d.confidence))) : [20, 60, 95][st[0]];
    const R = C.head(null, d.kicker || 'How solid is this?'), cy = R.y + R.h / 2;
    const cl = wrapTxt(C, C.stage, 'h', claim, 64, R.w * .92, R.h * .3, { min: 22 }); cl.style.textTransform = 'none'; place(cl, `left:${R.x}px;top:${R.y + 10 * u}px`); C.enter(cl, 0, { dir: 'u', dist: 30 });
    if (V === 0) { // three-zone scale with needle
      const y = R.y + R.h * .62, h = 70 * u, zw = R.w / 3; ['Rumor', 'Reported', 'Confirmed'].forEach((n, i) => { const z = C.abs('', C.stage, R.x + i * zw + 3 * u, y, zw - 6 * u, h); z.style.background = i <= st[0] ? ['var(--neg)', 'var(--b)', 'var(--a)'][i] : 'var(--line)'; z.style.opacity = i === st[0] ? 1 : .55; z.style.borderRadius = 'var(--r)'; z.style.transformOrigin = '0 50%'; C.tw(z, { sx: [0, 1] }, C.base + i * .2, .6, 'out5'); const t = C.txt(C.stage, 'm', n, { size: 22, maxW: zw }); place(t, `left:${R.x + i * zw + 12 * u}px;top:${y + h + 14 * u}px;color:${i === st[0] ? 'var(--ink)' : 'var(--mute)'}`); });
      const nd = C.abs('', C.stage, R.x - 14 * u, y - 36 * u, 28 * u, h + 56 * u); nd.style.cssText += ';background:var(--ink);clip-path:polygon(50% 100%,0 0,100% 0)'; nd.style.height = 40 * u + 'px'; C.tw(nd, { x: [0, R.w * conf / 100] }, C.base + .8, 1.2, C.pers.mode === 'snap' ? 'step10' : 'out5');
    } else if (V === 1) { // stamp
      const w = Math.min(R.w * .7, 780 * u), h = 230 * u, s = C.abs('', C.stage, R.x + (R.w - w) / 2, R.y + R.h * .55, w, h); s.style.cssText += `;border:${10 * u}px solid ${['var(--neg)', 'var(--b)', 'var(--a)'][st[0]]};display:flex;align-items:center;justify-content:center;transform:rotate(-5deg)`; const t = C.txt(s, 'h', st[1], { size: 150, maxW: w - 60 * u, min: 30 }); t.style.color = ['var(--neg)', 'var(--b)', 'var(--a)'][st[0]]; C.tw(s, { s: [2.4, 1], o: [0, 1] }, C.base + .5, .45, 'out');
    } else { // ladder
      [2, 1, 0].forEach((lv, i) => { const w = R.w * (.5 + .12 * (2 - i)), h = R.h * .15, y = R.y + R.h * (.42 + i * .18), on = lv === st[0], nm = ['Rumor', 'Reported', 'Confirmed'][lv], r = C.abs('', C.stage, R.x, y, w, h); r.style.cssText += `;background:${on ? ['var(--neg)', 'var(--b)', 'var(--a)'][lv] : 'transparent'};border:3px solid ${on ? 'transparent' : 'var(--line)'};display:flex;align-items:center;padding:0 ${24 * u}px;justify-content:space-between;border-radius:var(--r)`; const t = C.txt(r, 'h', nm, { size: 44, maxW: w * .5 }); t.style.color = on ? 'var(--ona)' : 'var(--mute)'; const m = C.txt(r, 'm', LEVEL[['rumor', 'reported', 'confirmed'][lv]][2], { size: 20, maxW: w * .4 }); m.style.color = on ? 'var(--ona)' : 'var(--mute)'; C.enter(r, i, { dir: 'l', dist: 80 }); });
    }
    if (src) { const sc = C.txt(C.stage, 'm', 'Source: ' + src, { size: 24, maxW: R.w }); place(sc, `left:${R.x}px;top:${R.y + R.h - 34 * u}px;color:var(--ink)`); C.enter(sc, 4, { dir: 'u', dist: 16 }); }
  }
  T.meter_scale = { v: [(C, d) => meter(C, d, 0), (C, d) => meter(C, d, 1), (C, d) => meter(C, d, 2)] };

  /* ------------------------------------------------------------ regions */
  const TILES = { canada: [3, 0, 'north america'], 'united states': [3, 1, 'north america'], mexico: [2, 2, 'north america'], 'central america': [3, 3, 'latin america'], colombia: [4, 3, 'latin america'], peru: [4, 4, 'latin america'], brazil: [5, 4, 'latin america'], chile: [4, 6, 'latin america'], argentina: [5, 6, 'latin america'],
    ireland: [7, 0, 'europe'], 'united kingdom': [8, 0, 'europe'], norway: [9, 0, 'europe'], sweden: [10, 0, 'europe'], finland: [11, 0, 'europe'], portugal: [6, 2, 'europe'], spain: [7, 2, 'europe'], france: [8, 1, 'europe'], germany: [9, 1, 'europe'], poland: [10, 1, 'europe'], italy: [9, 2, 'europe'], ukraine: [11, 1, 'europe'], turkey: [11, 2, 'europe'], russia: [12, 0, 'europe'],
    morocco: [8, 3, 'africa'], egypt: [10, 3, 'africa'], nigeria: [8, 4, 'africa'], ethiopia: [11, 4, 'africa'], kenya: [11, 5, 'africa'], 'south africa': [10, 6, 'africa'], israel: [11, 3, 'middle east'], 'saudi arabia': [12, 3, 'middle east'], uae: [13, 3, 'middle east'],
    india: [14, 3, 'asia'], china: [15, 2, 'asia'], japan: [17, 2, 'asia'], 'south korea': [16, 2, 'asia'], taiwan: [16, 3, 'asia'], vietnam: [15, 4, 'asia'], thailand: [14, 4, 'asia'], indonesia: [15, 5, 'asia'], philippines: [16, 4, 'asia'], singapore: [14, 5, 'asia'], australia: [16, 6, 'oceania'], 'new zealand': [17, 7, 'oceania'] };
  const ALIAS = { us: 'united states', usa: 'united states', 'u.s.': 'united states', america: 'united states', uk: 'united kingdom', britain: 'united kingdom', 'great britain': 'united kingdom', 'u.k.': 'united kingdom', korea: 'south korea', 'saudi': 'saudi arabia', 'emirates': 'uae', 'united arab emirates': 'uae', 'new zealand': 'new zealand', nz: 'new zealand' };
  const GROUPS = { europe: 'europe', eu: 'europe', asia: 'asia', 'north america': 'north america', 'latin america': 'latin america', latam: 'latin america', 'south america': 'latin america', africa: 'africa', 'middle east': 'middle east', oceania: 'oceania', apac: ['asia', 'oceania'], global: 'all', worldwide: 'all', 'rest of world': 'all' };
  function regions(C, d, V) {
    const rs = (d.regions || []).map(r => ({ n: S(r.name), s: ['available', 'soon', 'no'].includes(r.status) ? r.status : 'available' })).filter(r => r.n).slice(0, 14), u = C.u; if (!rs.length) return;
    const status = {}, other = []; rs.forEach(r => { const k = r.n.toLowerCase(), key = ALIAS[k] || k; if (TILES[key]) status[key] = r.s; else if (GROUPS[k]) { const g = GROUPS[k]; for (const t in TILES) if (g === 'all' || (Array.isArray(g) ? g.includes(TILES[t][2]) : TILES[t][2] === g)) status[t] = status[t] || r.s; } else other.push(r); });
    const R = C.head(d.title, d.kicker || 'Where it launches'), cols = 18, rowsN = 8, mapW = C.portrait ? R.w : R.w * .66, mapH = C.portrait ? R.h * .5 : R.h, tile = Math.min(mapW / cols, mapH / rowsN), gx = R.x + (mapW - tile * cols) / 2, gy = R.y + (mapH - tile * rowsN) / 2 + (C.portrait ? 0 : 20 * u);
    const color = s => s === 'available' ? 'var(--a)' : s === 'soon' ? 'var(--b)' : 'transparent';
    Object.entries(TILES).forEach(([k, [cx, cy, g]], i) => { const s = status[k], t = C.abs('', C.stage, gx + cx * tile + 2, gy + cy * tile + 2, tile - 4, tile - 4); const hot = !!s; t.style.background = hot ? color(s) : 'color-mix(in srgb,var(--ink) 14%,var(--bg))'; if (s === 'no') t.style.border = '2px solid var(--neg)'; t.style.borderRadius = V === 1 ? '50%' : 'var(--r)'; C.tw(t, { s: [0, 1], o: [0, 1] }, C.base + (cx * .02 + cy * .03) + (hot ? .5 : 0), .35, 'out'); if (V === 2 && hot && tile > 36 * u) { const l = C.txt(C.stage, 'm', k.split(' ').map(w => w[0]).join('').slice(0, 3), { size: 12, maxW: tile }); place(l, `left:${gx + cx * tile + 6}px;top:${gy + cy * tile + tile / 2 - 8}px;color:var(--ona);font-weight:800`); C.enter(l, 0, { at: C.base + .9, mode: 'rise', dist: 4 }); } });
    const lx = C.portrait ? R.x : R.x + mapW + 30 * u, ly = C.portrait ? R.y + mapH + 20 * u : R.y + 20 * u, lw = C.portrait ? R.w : R.w - mapW - 30 * u; let yy = ly;
    [['available', 'Available', 'var(--a)'], ['soon', 'Coming soon', 'var(--b)'], ['no', 'Not available', 'var(--neg)']].forEach(([s, name, col], gi) => { const list = rs.filter(r => r.s === s); if (!list.length) return; const hd = C.el('div', 'row', C.stage); hd.style.cssText = `position:absolute;left:${lx}px;top:${yy}px;align-items:center;gap:${12 * u}px`; const sw = C.el('i', '', hd); sw.style.cssText = `width:${20 * u}px;height:${20 * u}px;background:${col};display:block`; C.txt(hd, 'h', name, { size: 32, maxW: lw * .8 }); C.enter(hd, gi, { dir: 'r', dist: 40 }); yy += 48 * u; const wr = C.abs('', C.stage, lx, yy, lw, 120 * u); wr.style.cssText += `;display:flex;flex-wrap:wrap;gap:${8 * u}px;align-content:flex-start`; list.forEach((r, i) => { const c = C.el('span', 'chip', wr, r.n); c.style.fontSize = Math.max(14, 20 * u) + 'px'; }); C.enter(wr, gi + 1, { dir: 'r', dist: 40 }); yy += Math.ceil(list.length / (C.portrait ? 5 : 3)) * 42 * u + 54 * u; });
  }
  T.regions_map = { v: [(C, d) => regions(C, d, 0), (C, d) => regions(C, d, 1), (C, d) => regions(C, d, 2)] };

  /* ------------------------------------------------------------ keyword */
  function keyword(C, d, V) {
    const u = C.u, t = S(d.text), sub = S(d.sub), b = C.box, cy = b.y + b.h / 2; if (!t) return;
    if (V === 0) { const e = C.txt(C.stage, 'h acc', t, { size: 440, maxW: b.w, min: 60 }); const m = C.measure('h', t, parseFloat(e.style.fontSize)); place(e, `left:${b.x + (b.w - m.w) / 2}px;top:${cy - m.h / 2}px`); C.tw(e, { s: [2.2, 1], o: [0, 1] }, C.base - .1, .5, 'out'); if (sub) { const s = C.txt(C.stage, 'b', sub, { size: 44, maxW: b.w }); place(s, `left:${b.x}px;width:${b.w}px;text-align:center;top:${cy + m.h / 2 + 10 * u}px;color:var(--mute)`); C.enter(s, 3, { dir: 'u', dist: 20 }); } }
    else if (V === 1) { for (let i = -1; i <= 1; i++) { const e = C.txt(C.stage, 'h', t, { size: 260, maxW: b.w * 1.0, min: 50 }); const m = C.measure('h', t, parseFloat(e.style.fontSize)); place(e, `left:${b.x}px;top:${cy - m.h / 2 + i * m.h * .86}px;${i ? 'color:transparent;-webkit-text-stroke:3px var(--ink);opacity:.5' : 'color:var(--a)'}`); if (i) e.dataset.layer = 1; C.enter(e, i + 1, { dir: i < 0 ? 'd' : 'u', dist: 100 }); } if (sub) { const s = C.txt(C.stage, 'm', sub, { size: 28, maxW: b.w }); place(s, `left:${b.x}px;top:${b.y + b.h + 4 * u}px;color:var(--ink)`); C.enter(s, 3); } }
    else { const e = C.txt(C.stage, 'h', t, { size: 300, maxW: b.w * .9, min: 50 }); const m = C.measure('h', t, parseFloat(e.style.fontSize)); const bar = C.abs('bgA', C.stage, b.x + (b.w - m.w) / 2 - 20 * u, cy + m.h * .27, m.w + 40 * u, m.h * .17); bar.style.transformOrigin = '0 50%'; bar.dataset.layer = 1; C.tw(bar, { sx: [0, 1] }, C.base, .6, 'expo'); place(e, `left:${b.x + (b.w - m.w) / 2}px;top:${cy - m.h / 2}px`); C.enter(e, 1); if (sub) { const s = C.txt(C.stage, 'b', sub, { size: 44, maxW: b.w }); place(s, `left:${b.x}px;width:${b.w}px;text-align:center;top:${cy + m.h / 2 + 20 * u}px`); C.enter(s, 3); } }
  }
  T.keyword_slam = { v: [(C, d) => keyword(C, d, 0), (C, d) => keyword(C, d, 1), (C, d) => keyword(C, d, 2)] };

  /* ----------------------------------------------------------- callouts */
  function callouts(C, d, V) {
    const u = C.u, items = (d.callouts || []).map(c => ({ l: S(c.label), v: S(c.value) })).filter(c => c.l || c.v).slice(0, 5), photo = d.photo; if (!items.length || !photo) return;
    const R = C.head(d.title || d.product, d.kicker || 'Key details'), pw = C.portrait ? R.w : R.w * .56, ph = C.portrait ? R.h * .5 : R.h, px = C.portrait ? R.x : R.x + (V === 1 ? 0 : R.w * .22), top = C.portrait && V === 1, py = top ? R.y + R.h - ph : R.y;
    const fr = C.abs('', C.stage, px, py, pw, ph); fr.style.cssText += `;background:color-mix(in srgb,var(--ink) 8%,var(--bg));border:var(--bw) solid var(--line);border-radius:var(--r);overflow:hidden`; const img = C.el('img', '', fr); img.src = photo; img.style.cssText = 'width:100%;height:100%;object-fit:contain'; C.tw(fr, { cl: [[0, 100, 0, 0], [0, 0, 0, 0]] }, .1, .8, 'expo');
    const sv = C.svg(C.stage, 0, 0, C.W, C.H), n = items.length, left = V === 1 ? false : true;
    items.forEach((it, i) => { const side = V === 1 ? 1 : (i % 2 ? 1 : 0), tx = C.portrait ? px + pw * (.2 + .6 * (i % 2)) : (side ? px + pw * (.62 + (i % 3) * .06) : px + pw * (.38 - (i % 3) * .06)), ty = py + ph * (.18 + .64 * (n === 1 ? .5 : i / (n - 1))) * (C.portrait ? 1 : 1);
      const one = C.portrait && V === 2, bw = C.portrait ? (one ? R.w : R.w * .46) : R.w * .26, bh = (one ? 84 : 100) * u, bx = C.portrait ? (one || !(i % 2) ? R.x : R.x + R.w - bw) : (side ? R.x + R.w - bw : R.x), by = C.portrait ? (top ? R.y : R.y + ph + 24 * u) + (one ? i : Math.floor(i / 2)) * (bh + 16 * u) : py + (ph - bh) * (n === 1 ? .5 : i / (n - 1)) * .96 + 10 * u;
      const box = C.abs('panel', C.stage, bx, by, bw, bh); box.style.cssText += `;padding:${10 * u}px ${18 * u}px;display:flex;flex-direction:column;justify-content:center;gap:2px;border-left:${6 * u}px solid var(--a)`; const l = C.txt(box, 'm', it.l, { size: 16, maxW: bw - 40 * u, min: 9 }); const v = C.txt(box, 'n', it.v, { size: 44, maxW: bw - 40 * u, min: 12 }); if (/\d/.test(it.v) && it.v.length < 14) C.num(v, it.v, C.base + .8 + i * .2, .8);
      const ax = C.portrait ? bx + bw / 2 : (side ? bx : bx + bw), ay = by + bh / 2, line = C.sv(sv, 'path', { d: V === 2 ? `M${ax} ${ay}L${tx} ${ty}` : `M${ax} ${ay}L${(ax + tx) / 2} ${ay}L${tx} ${ty}`, fill: 'none', stroke: 'var(--a)', 'stroke-width': 3 * u }); C.draw(line, C.base + .5 + i * .2, .5, 'out');
      const dot = C.sv(sv, 'circle', { cx: tx, cy: ty, r: 0, fill: 'var(--a)' }); const ring = C.sv(sv, 'circle', { cx: tx, cy: ty, r: 0, fill: 'none', stroke: 'var(--a)', 'stroke-width': 3 }); C.run(C.base + .9 + i * .2, .4, p => { dot.setAttribute('r', 9 * u * p); ring.setAttribute('r', V === 2 ? 26 * u * p : 0); }, 'back'); C.enter(box, i, { dir: side ? 'r' : 'l', dist: 60, at: C.base + .4 + i * .2 }); });
  }
  T.callouts_leader = { v: [(C, d) => callouts(C, d, 0), (C, d) => callouts(C, d, 1), (C, d) => callouts(C, d, 2)] };
})();

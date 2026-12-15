/* List-shaped graphics: timeline, price, tiers, pros/cons, list, numbers, specs, matrix, before/after. */
(function () {
  const S = x => String(x == null ? '' : x);
  const DIM = 'color-mix(in srgb,var(--ink) 24%,var(--bg))';
  const place = (e, css) => { e.style.cssText += ';position:absolute;' + css; return e; };
  const cell = (C, cls, text, size, maxW, o = {}) => C.txt(C.stage, cls, text, Object.assign({ size, maxW }, o));
  const check = (C, svg, x, y, s, col, t0) => { const p = C.sv(svg, 'path', { d: `M${x} ${y + s * .55}L${x + s * .38} ${y + s * .9}L${x + s} ${y + s * .1}`, fill: 'none', stroke: col, 'stroke-width': Math.max(4, s * .16), 'stroke-linecap': 'square' }); C.draw(p, t0, .35, 'out'); };
  const cross = (C, svg, x, y, s, col, t0) => { [[0, 0, 1, 1], [1, 0, 0, 1]].forEach(([a, b, c, d], i) => { const p = C.sv(svg, 'path', { d: `M${x + a * s} ${y + b * s}L${x + c * s} ${y + d * s}`, stroke: col, 'stroke-width': Math.max(4, s * .16), 'stroke-linecap': 'square' }); C.draw(p, t0 + i * .1, .25, 'out'); }); };

  /* ------------------------------------------------------------ timeline */
  const evs = d => (d.events || []).map(e => ({ when: S(e.when), what: S(e.what) })).filter(e => e.what).slice(0, 6);
  function rail(C, d, V) {
    const ev = evs(d), u = C.u, R = C.head(d.title, d.kicker || 'Timeline'), n = ev.length; if (!n) return;
    if (V === 1 || C.portrait) { // vertical
      const stk = C.portrait && V === 1, rh = Math.min(R.h / n, (stk ? 190 : 150) * u), y0 = R.y + (R.h - rh * n) / 2, rx = R.x + (V === 2 ? 0 : stk ? 30 * u : 230 * u);
      const ln = C.abs('bgL', C.stage, rx - 2, y0 + rh * .3, 4 * u, rh * (n - 1)); ln.style.transformOrigin = '0 0'; C.tw(ln, { sy: [0, 1] }, C.base, 1.2, 'io');
      ev.forEach((e, i) => { const y = y0 + i * rh, last = i === n - 1;
        const dot = C.abs('', C.stage, rx - 12 * u, y + rh * .3 - 12 * u, 24 * u, 24 * u); dot.style.background = last ? 'var(--a)' : 'var(--bg)'; dot.style.border = '4px solid var(--a)'; dot.style.borderRadius = d.shape === 'sq' ? 0 : '50%'; C.tw(dot, { s: [0, 1] }, C.base + .25 * i, .3, 'back');
        const w = cell(C, 'n' + (last ? ' acc' : ''), e.when, 44, stk ? R.x + R.w - rx - 50 * u : 210 * u - 20 * u, { min: 14 }); place(w, stk ? `left:${rx + 36 * u}px;top:${y + rh * .3 - parseFloat(w.style.fontSize) * .5 - 34 * u}px;width:${R.x + R.w - rx - 50 * u}px;text-align:left` : `left:${R.x}px;top:${y + rh * .3 - parseFloat(w.style.fontSize) * .5}px;width:${200 * u}px;text-align:right;${V === 2 ? 'display:none' : ''}`);
        const t = cell(C, 'b', V === 2 ? e.when + '   ' + e.what : e.what, 32, R.x + R.w - rx - 50 * u, { maxH: rh * .9, min: 13 }); place(t, `left:${rx + 36 * u}px;top:${y + rh * .3 - parseFloat(t.style.fontSize) * .65 + (stk ? 40 * u : 0)}px;width:${R.x + R.w - rx - 50 * u}px`);
        C.enter(w, i, { dir: 'l', dist: 30, at: C.base + .25 * i }); C.enter(t, i, { dir: 'r', dist: 40, at: C.base + .25 * i + .1 }); });
      return;
    }
    const y = R.y + R.h * (V === 2 ? .35 : .5), cs = C.cols(n, R.w, 0), ln = C.abs('bgL', C.stage, R.x, y - 2, R.w, 4 * u); ln.style.transformOrigin = '0 50%'; C.tw(ln, { sx: [0, 1] }, C.base, 1.2, 'io');
    ev.forEach((e, i) => { const x = R.x + cs[i].x + cs[i].w / 2, up = V === 0 && i % 2 === 0, last = i === n - 1, at = C.base + .2 * i;
      const dot = C.abs('', C.stage, x - 14 * u, y - 14 * u, 28 * u, 28 * u); dot.style.background = last ? 'var(--a)' : 'var(--bg)'; dot.style.border = '5px solid var(--a)'; dot.style.borderRadius = '50%'; C.tw(dot, { s: [0, 1] }, at, .3, 'back');
      const stem = C.abs('bgL', C.stage, x - 1, up ? y - 90 * u : y + 14 * u, 2, 76 * u); stem.style.transformOrigin = up ? '50% 100%' : '50% 0'; C.tw(stem, { sy: [0, 1] }, at + .1, .3, 'out');
      const w = cell(C, 'n' + (last ? ' acc' : ''), e.when, 46, cs[i].w * 1.7, { align: 'center', min: 14 }), t = cell(C, 'b', e.what, 28, cs[i].w * 1.6, { maxH: 150 * u, align: 'center', min: 13 });
      const ww = Math.min(cs[i].w * 1.7, Math.max(C.measure('n', e.when, parseFloat(w.style.fontSize)).w, 10)); const bw = cs[i].w * 1.65;
      place(w, `left:${x - bw / 2}px;width:${bw}px;text-align:center;top:${up ? y - 90 * u - parseFloat(w.style.fontSize) * 1.1 - (V ? 0 : 130 * u) : y + 100 * u}px`);
      place(t, `left:${x - bw / 2}px;width:${bw}px;text-align:center;top:${up ? y - 90 * u - 128 * u : y + 100 * u + parseFloat(w.style.fontSize) * 1.1 + 8 * u}px;white-space:normal`);
      if (up) { w.style.top = y - 90 * u - 128 * u - parseFloat(w.style.fontSize) * 1.15 + 'px'; t.style.top = y - 90 * u - 118 * u + 'px'; }
      C.enter(w, 0, { at: at + .15, dir: up ? 'd' : 'u', dist: 30 }); C.enter(t, 0, { at: at + .25, dir: up ? 'd' : 'u', dist: 30 }); });
  }
  T.timeline_rail = { v: [(C, d) => rail(C, d, 0), (C, d) => rail(C, d, 1), (C, d) => rail(C, d, 2)] };

  function steps(C, d, V) {
    const ev = evs(d), u = C.u, R = C.head(d.title, d.kicker || 'Roadmap'), n = ev.length; if (!n) return;
    const gap = 14 * u, cs = C.cols(n, R.w, gap);
    ev.forEach((e, i) => { const f = V === 1 ? (n - i) / n : (i + 1) / n, h = R.h * (.4 + .56 * f) * (C.portrait ? .9 : 1), last = (V === 1 ? i === 0 : i === n - 1);
      const x = R.x + cs[i].x, y = R.y + R.h - h, b = C.abs('', C.stage, x, y, cs[i].w, h); b.style.background = last ? 'var(--a)' : (V === 2 ? 'transparent' : DIM); if (V === 2) b.style.border = '3px solid ' + (last ? 'var(--a)' : 'var(--ink)'); b.style.borderRadius = 'var(--r)'; b.style.transformOrigin = '50% 100%'; C.tw(b, { sy: [0, 1] }, C.base + i * .18, .8, 'out5');
      const w = cell(C, 'n', e.when, 44, cs[i].w - 28 * u, { min: 12 }), t = cell(C, 'b', e.what, 26, cs[i].w - 28 * u, { maxH: h - 110 * u, min: 11 }); place(w, `left:${x + 16 * u}px;top:${y + 16 * u}px;color:${last ? 'var(--bg)' : 'var(--ink)'}`); place(t, `left:${x + 16 * u}px;top:${y + 20 * u + parseFloat(w.style.fontSize) * 1.1}px;width:${cs[i].w - 28 * u}px;white-space:normal;color:${last ? 'var(--bg)' : 'var(--ink)'};opacity:.9`);
      C.enter(w, 0, { at: C.base + .5 + i * .18, mode: 'rise', dist: 14 }); C.enter(t, 0, { at: C.base + .6 + i * .18, mode: 'rise', dist: 14 }); });
  }
  T.timeline_steps = { v: [(C, d) => steps(C, d, 0), (C, d) => steps(C, d, 1), (C, d) => steps(C, d, 2)] };

  /* --------------------------------------------------------------- price */
  function price(C, d, V) {
    const u = C.u, val = S(d.value), old = S(d.old), nv = parseNum(val), ov = parseNum(old); if (!isFinite(nv)) return;
    const R = C.head(d.title, d.kicker || d.label), has = isFinite(ov) && ov !== nv, cx = R.x + R.w / 2, cy = R.y + R.h / 2;
    const delta = has ? Math.round((nv - ov) / ov * 100) : 0;
    if (V === 0) { // tag: the pointed shape is a clipped child, the wrapper is what animates
      const w = Math.min(R.w * .8, 1000 * u), h = Math.min(R.h * .72, 460 * u), tag = C.abs('', C.stage, cx - w / 2, cy - h / 2, w, h); tag.dataset.layer = 1; C.tw(tag, { x: [-C.W * .4, 0], o: [0, 1] }, .1, .9, 'out5');
      const face = C.abs('', tag, 0, 0, w, h); face.style.background = 'var(--a)'; face.style.clipPath = 'polygon(0 0,88% 0,100% 50%,88% 100%,0 100%)';
      const hole = C.abs('', tag, w * .915, h / 2 - 15 * u, 30 * u, 30 * u); hole.style.cssText += ';background:var(--bg);border-radius:50%';
      const big = C.txt(C.stage, 'n', val, { size: 300, maxW: w * .76, maxH: h * .7, min: 50 }); big.style.color = 'var(--ona)'; const m = C.measure('n', val, parseFloat(big.style.fontSize)); place(big, `left:${cx - w / 2 + w * .06}px;top:${cy - m.h / 2 - 10 * u}px`); C.num(big, val, C.base + .2, 1.2); C.enter(big, 0, { at: C.base, mode: 'rise', dist: 20 });
      if (d.label) { const l = cell(C, 'm', S(d.label), 22, w * .7); l.style.color = 'var(--ona)'; place(l, `left:${cx - w / 2 + w * .06}px;top:${cy + m.h / 2 + 6 * u}px`); C.enter(l, 2); }
    } else if (V === 1 && has) { // old -> new
      const o = C.txt(C.stage, 'n', old, { size: 110, maxW: R.w * .36, min: 24 }); o.style.color = 'var(--mute)'; const om = C.measure('n', old, parseFloat(o.style.fontSize)); place(o, `left:${R.x + (C.portrait ? 0 : R.w * .04)}px;top:${C.portrait ? cy - 330 * u : cy - om.h / 2}px`); C.enter(o, 0);
      const st = C.abs('', C.stage, parseFloat(o.style.left) - 10 * u, parseFloat(o.style.top) + om.h * .52, om.w + 20 * u, 8 * u); st.style.background = 'var(--neg,#f55)'; st.style.transformOrigin = '0 50%'; C.tw(st, { sx: [0, 1] }, C.base + .7, .4, 'out');
      const arrow = C.svg(C.stage, C.portrait ? cx - 40 * u : R.x + R.w * .4, C.portrait ? cy - 150 * u : cy - 40 * u, 120 * u, 80 * u); const ap = C.sv(arrow, 'path', { d: C.portrait ? 'M40 0L40 70M15 45L40 72L65 45' : 'M0 40H90M65 15L92 40L65 65', fill: 'none', stroke: 'var(--a)', 'stroke-width': 8 * u, 'stroke-linecap': 'square' }); C.draw(ap, C.base + .9, .5, 'out');
      const nn = C.txt(C.stage, 'n acc', val, { size: 220, maxW: R.w * (C.portrait ? 1 : .46), min: 30 }); const nm = C.measure('n', val, parseFloat(nn.style.fontSize)); place(nn, `left:${C.portrait ? R.x : R.x + R.w * .54}px;top:${C.portrait ? cy - 60 * u : cy - nm.h / 2}px`); C.num(nn, val, C.base + 1, 1, { from: ov }); C.enter(nn, 0, { at: C.base + 1 });
      const dl = C.txt(C.stage, 'tag', (delta > 0 ? '+' : '') + delta + '%', { size: 40, maxW: 300 * u }); place(dl, `left:${C.portrait ? R.x : R.x + R.w * .54}px;top:${C.portrait ? cy + 170 * u : cy + nm.h / 2 + 24 * u}px;${delta > 0 ? 'background:var(--neg)' : ''}`); C.enter(dl, 3, { at: C.base + 1.2 });
    } else { // receipt / ruled
      const w = Math.min(R.w, 1100 * u), x = cx - w / 2, big = C.txt(C.stage, 'n acc', val, { size: 340, maxW: w, min: 50 }); const m = C.measure('n', val, parseFloat(big.style.fontSize)); place(big, `left:${x}px;top:${cy - m.h / 2 - 30 * u}px`); C.num(big, val, C.base, 1.2);
      const r1 = C.abs('rule', C.stage, x, cy - m.h / 2 - 50 * u, w, 4 * u), r2 = C.abs('rule', C.stage, x, cy + m.h / 2 + 10 * u, w, 4 * u); [r1, r2].forEach((r, i) => { r.style.background = 'var(--ink)'; r.style.transformOrigin = i ? '100% 50%' : '0 50%'; C.tw(r, { sx: [0, 1] }, C.base + i * .2, .7, 'expo'); });
      const l = cell(C, 'm', S(d.label) + (has ? `   was ${old}` : ''), 24, w); place(l, `left:${x}px;top:${cy + m.h / 2 + 34 * u}px`); C.enter(l, 2);
    }
  }
  T.price_tag = { v: [(C, d) => price(C, d, 0), (C, d) => price(C, d, 1), (C, d) => price(C, d, 2)] };

  function tiers(C, d, V) {
    const it = (d.items || []).map(i => ({ l: S(i.label), p: S(i.price), v: parseNum(i.price), note: S(i.note) })).filter(i => isFinite(i.v)).slice(0, 4), u = C.u, n = it.length; if (n < 2) return;
    const R = C.head(d.title, d.kicker || 'Pricing'), mx = niceScale(it.map(i => i.v), 4).max, gap = 24 * u;
    if (V === 1) { // ladder: height by price
      const cs = C.cols(n, R.w, gap); it.forEach((t, i) => { C.check('tier', t.v, mx); const h = R.h * (.3 + .7 * t.v / mx) * .9, x = R.x + cs[i].x, y = R.y + R.h - h, b = C.abs('', C.stage, x, y, cs[i].w, h); b.style.background = i === n - 1 ? 'var(--a)' : DIM; b.style.transformOrigin = '50% 100%'; C.tw(b, { sy: [0, 1] }, C.base + i * .2, .8, 'out5'); const p = C.txt(C.stage, 'n', t.p, { size: 64, maxW: cs[i].w - 24 * u, min: 14 }); place(p, `left:${x + 14 * u}px;top:${y + 14 * u}px;color:${i === n - 1 ? 'var(--bg)' : 'var(--ink)'}`); C.num(p, t.p, C.base + .5 + i * .2, .8); const l = cell(C, 'b', t.l, 28, cs[i].w - 24 * u, { maxH: 90 * u }); place(l, `left:${x + 14 * u}px;top:${y + 24 * u + parseFloat(p.style.fontSize)}px;color:${i === n - 1 ? 'var(--bg)' : 'var(--mute)'};white-space:normal;width:${cs[i].w - 24 * u}px`); C.enter(l, i, { at: C.base + .7, mode: 'rise', dist: 10 }); });
    } else if (V === 2 || C.portrait) { // rows with leaders
      const rh = Math.min(R.h / n, 130 * u), y0 = R.y + (R.h - rh * n) / 2; it.forEach((t, i) => { const row = C.abs('', C.stage, R.x, y0 + i * rh, R.w, rh); row.style.cssText += `;display:flex;align-items:baseline;gap:${16 * u}px;border-bottom:${V === 2 ? '3px dotted var(--mute)' : '1px solid var(--line)'};padding-top:${rh * .18}px`; const l = C.txt(row, 'h', t.l, { size: 46, maxW: R.w * .5, min: 14 }); const sp = C.el('span', '', row); sp.style.flex = 1; const p = C.txt(row, 'n' + (i === n - 1 ? ' acc' : ''), t.p, { size: 66, maxW: R.w * .38, min: 16 }); C.num(p, t.p, C.base + .3 + i * .15, .9); C.enter(row, i, { dir: 'l', dist: 60 }); });
    } else { // cards
      const cs = C.cols(n, R.w, gap), h = Math.min(R.h, 520 * u), y = R.y + (R.h - h) / 2; it.forEach((t, i) => { const c = C.abs('panel', C.stage, R.x + cs[i].x, y, cs[i].w, h); c.style.cssText += `;padding:${28 * u}px;display:flex;flex-direction:column;justify-content:space-between;${i === n - 1 ? 'border-color:var(--a);border-width:' + 4 * u + 'px' : ''}`; const l = C.txt(c, 'h', t.l, { size: 40, maxW: cs[i].w - 56 * u, maxH: 130 * u, min: 14 }); const p = C.txt(c, 'n' + (i === n - 1 ? ' acc' : ''), t.p, { size: 100, maxW: cs[i].w - 56 * u, min: 20 }); C.num(p, t.p, C.base + .4 + i * .15, .9); C.enter(c, i, { dir: 'u', dist: 90 }); });
    }
  }
  T.tiers_cards = { v: [(C, d) => tiers(C, d, 0), (C, d) => tiers(C, d, 1), (C, d) => tiers(C, d, 2)] };

  /* ----------------------------------------------------------- pros / cons */
  function proscons(C, d, V) {
    const pros = (d.pros || []).map(S).filter(Boolean).slice(0, 5), cons = (d.cons || []).map(S).filter(Boolean).slice(0, 5), u = C.u; if (!pros.length && !cons.length) return;
    const R = C.head(d.title, d.kicker || 'Pros and cons'), gap = 36 * u, port = C.portrait, cw = port ? R.w : (R.w - gap) / 2, ch = port ? (R.h - gap) / 2 : R.h;
    [[pros, 'Pros', 'var(--a)', 0], [cons, 'Cons', 'var(--neg,#f55)', 1]].forEach(([list, name, col, k]) => {
      const x = R.x + (port ? 0 : k * (cw + gap)), y = R.y + (port ? k * (ch + gap) : 0), n = Math.max(list.length, 1), box = C.abs(V === 1 ? 'panel' : '', C.stage, x, y, cw, ch);
      box.style.cssText += `;padding:${V === 1 ? 26 * u : 0}px;${V === 2 ? `border-top:${8 * u}px solid ${col};padding-top:${20 * u}px` : ''}`;
      const hd = C.el('div', 'row', box); hd.style.cssText = `align-items:center;gap:${16 * u}px;margin-bottom:${20 * u}px`; const sv = C.svg(hd, 0, 0, 44 * u, 44 * u); sv.style.position = 'static'; sv.style.flex = 'none'; sv.style.overflow = 'visible';
      if (k === 0) { C.sv(sv, 'path', { d: `M${22 * u} ${4 * u}V${40 * u}M${4 * u} ${22 * u}H${40 * u}`, stroke: col, 'stroke-width': 8 * u, fill: 'none' }); } else { C.sv(sv, 'path', { d: `M${4 * u} ${22 * u}H${40 * u}`, stroke: col, 'stroke-width': 8 * u, fill: 'none' }); }
      const h = C.txt(hd, 'h', name, { size: 52, maxW: cw * .6 }); h.style.color = col; h.style.display = 'inline-block';
      const rows = C.el('div', 'col', box); rows.style.cssText = `gap:${14 * u}px;height:${ch - 120 * u - (V === 1 ? 52 * u : 0)}px;justify-content:space-around`;
      list.forEach((t, i) => { const r = C.el('div', 'row', rows); r.style.cssText = `gap:${18 * u}px;align-items:center;border-bottom:1px solid var(--line);padding-bottom:${10 * u}px;flex:1`; const b = C.el('i', '', r); b.style.cssText = `flex:none;width:${14 * u}px;height:${14 * u}px;background:${col};border-radius:${V === 2 ? '50%' : 'var(--r)'}`; const tx = C.txt(r, 'b', t, { size: 32, maxW: cw - 100 * u - (V === 1 ? 52 * u : 0), maxH: ch / n * .7, min: 14 }); tx.style.whiteSpace = 'normal'; tx.style.width = cw - 100 * u - (V === 1 ? 52 * u : 0) + 'px'; C.enter(r, i + k * 2, { dir: k ? 'r' : 'l', dist: 70 }); });
      C.enter(hd, k, { dir: 'd', dist: 30 });
    });
  }
  T.proscons_split = { v: [(C, d) => proscons(C, d, 0), (C, d) => proscons(C, d, 1), (C, d) => proscons(C, d, 2)] };

  /* ------------------------------------------------------------ list */
  function list(C, d, V) {
    const items = (d.items || []).map(S).filter(Boolean).slice(0, 7), u = C.u, n = items.length; if (!n) return;
    const R = C.head(d.title, d.kicker || 'What to know');
    if (V === 1 && n > 2) { // cards grid
      const cols = C.portrait ? 1 : (n > 4 ? 3 : 2), rows = Math.ceil(n / cols), gap = 22 * u, cw = (R.w - gap * (cols - 1)) / cols, rh = Math.min((R.h - gap * (rows - 1)) / rows, 200 * u), y0 = R.y + (R.h - rh * rows - gap * (rows - 1)) / 2;
      items.forEach((t, i) => { const c = C.abs('panel', C.stage, R.x + (i % cols) * (cw + gap), y0 + Math.floor(i / cols) * (rh + gap), cw, rh); c.style.cssText += `;display:flex;align-items:center;gap:${20 * u}px;padding:0 ${24 * u}px;border-left:${8 * u}px solid var(--a)`; const tx = C.txt(c, 'b', t, { size: 32, maxW: cw - 80 * u, maxH: rh - 24 * u, min: 14 }); tx.style.whiteSpace = 'normal'; tx.style.width = cw - 80 * u + 'px'; tx.style.fontWeight = 600; C.enter(c, i, { dir: i % 2 ? 'd' : 'u', dist: 60 }); });
      return;
    }
    const rh = Math.min(R.h / n, 124 * u), y0 = R.y + (R.h - rh * n) / 2, svg = V === 2 ? C.svg(C.stage, 0, 0, C.W, C.H) : null;
    items.forEach((t, i) => { const y = y0 + i * rh, row = C.abs('', C.stage, R.x, y, R.w, rh); row.style.cssText += `;display:flex;align-items:center;gap:${28 * u}px;border-bottom:1px solid var(--line)`;
      if (V === 2) { const bx = R.x, s = 46 * u; C.sv(svg, 'rect', { x: bx + 1, y: y + rh / 2 - s / 2, width: s, height: s, fill: 'none', stroke: 'var(--a)', 'stroke-width': 3 }); check(C, svg, bx + s * .2, y + rh / 2 - s * .3, s * .65, 'var(--a)', C.base + i * C.pers.gap + .3); row.style.paddingLeft = s + 24 * u + 'px'; }
      else { const b = C.el('i', 'bgA', row); b.style.cssText = `flex:none;width:${V === 0 ? 40 * u : 18 * u}px;height:${V === 0 ? 8 * u : 18 * u}px;${V ? 'border-radius:50%' : ''}`; }
      const tx = C.txt(row, V === 0 ? 'h' : 'b', t, { size: V === 0 ? 50 : 44, maxW: R.w - 150 * u, maxH: rh * .9, min: 16 }); tx.style.fontWeight = V === 0 ? '' : 600; C.enter(row, i, { dir: 'l', dist: 80 }); });
  }
  T.list_rows = { v: [(C, d) => list(C, d, 0), (C, d) => list(C, d, 1), (C, d) => list(C, d, 2)] };

  /* ----------------------------------------------------------- numbers */
  function numbers(C, d, V) {
    const items = (d.items || []).map(i => ({ v: S(i.value), l: S(i.label) })).filter(i => i.v).slice(0, 6), u = C.u, n = items.length; if (n < 2) return;
    const R = C.head(d.title, d.kicker || 'By the numbers');
    if (V === 1 && !C.portrait) { // strip with dividers
      const cs = C.cols(n, R.w, 0), y = R.y + R.h * .2, h = R.h * .6; items.forEach((it, i) => { const x = R.x + cs[i].x, c = C.abs('', C.stage, x, y, cs[i].w, h); c.style.cssText += `;padding:0 ${22 * u}px;display:flex;flex-direction:column;justify-content:center;gap:${14 * u}px;${i ? 'border-left:1px solid var(--line)' : ''}`; const v = C.txt(c, 'n' + (i === 0 ? ' acc' : ''), it.v, { size: 130, maxW: cs[i].w - 44 * u, min: 20 }); C.num(v, it.v, C.base + i * .12, 1); const l = C.txt(c, 'm', it.l, { size: 20, maxW: cs[i].w - 44 * u, maxH: 90 * u, min: 11 }); l.style.whiteSpace = 'normal'; l.style.width = cs[i].w - 44 * u + 'px'; l.style.color = 'var(--ink)'; C.enter(l, i, { at: C.base + .4, dir: 'u', dist: 20 }); const tk = C.abs('bgA', c, 0, 0, 100 * u, 6 * u); tk.style.position = 'relative'; tk.style.order = -1; C.tw(tk, { sx: [0, 1] }, C.base + i * .12, .5); tk.style.transformOrigin = '0 50%'; });
      return;
    }
    if (V === 1 && C.portrait && n <= 5) { // one column, number over label, ruled
      const rh = Math.min(R.h / n, 230 * u), y0 = R.y + (R.h - rh * n) / 2; items.forEach((it, i) => { const row = C.abs('', C.stage, R.x, y0 + i * rh, R.w, rh); row.style.cssText += `;display:flex;flex-direction:column;justify-content:center;gap:${16 * u}px;border-top:${i ? 1 : 3}px solid ${i ? 'var(--line)' : 'var(--a)'}`; const v = C.txt(row, 'n' + (i === 0 ? ' acc' : ''), it.v, { size: 120, maxW: R.w, min: 20 }); C.num(v, it.v, C.base + i * .12, 1); const l = C.txt(row, 'm', it.l, { size: 24, maxW: R.w, maxH: rh * .3, min: 11 }); l.style.color = 'var(--ink)'; C.enter(row, i, { dir: 'u', dist: 40 }); }); return;
    }
    if (V === 2 || (C.portrait && n > 4)) { // stacked rows
      const rh = Math.min(R.h / n, 150 * u), y0 = R.y + (R.h - rh * n) / 2; items.forEach((it, i) => { const row = C.abs('', C.stage, R.x, y0 + i * rh, R.w, rh); row.style.cssText += `;display:flex;align-items:center;gap:${30 * u}px;border-bottom:1px solid var(--line)`; const v = C.txt(row, 'n' + (i === 0 ? ' acc' : ''), it.v, { size: 96, maxW: R.w * .42, min: 18 }); v.style.minWidth = R.w * .3 + 'px'; C.num(v, it.v, C.base + i * .12, .9); const l = C.txt(row, 'b', it.l, { size: 34, maxW: R.w * .5, maxH: rh * .9, min: 13 }); l.style.whiteSpace = 'normal'; C.enter(row, i, { dir: 'l', dist: 80 }); }); return;
    }
    const cols = C.portrait ? 2 : (n > 4 ? 3 : n === 4 ? 2 : n), rows = Math.ceil(n / cols), gap = 20 * u, cw = (R.w - gap * (cols - 1)) / cols, rh = Math.min((R.h - gap * (rows - 1)) / rows, 330 * u), y0 = R.y + (R.h - rh * rows - gap * (rows - 1)) / 2;
    items.forEach((it, i) => { const c = C.abs('panel', C.stage, R.x + (i % cols) * (cw + gap), y0 + Math.floor(i / cols) * (rh + gap), cw, rh); c.style.cssText += `;padding:${24 * u}px;display:flex;flex-direction:column;justify-content:space-between`; const v = C.txt(c, 'n' + (i === 0 ? ' acc' : ''), it.v, { size: 120, maxW: cw - 48 * u, min: 20 }); C.num(v, it.v, C.base + .2 + i * .12, 1); const l = C.txt(c, 'm', it.l, { size: 20, maxW: cw - 48 * u, maxH: 80 * u, min: 11 }); l.style.whiteSpace = 'normal'; l.style.width = cw - 48 * u + 'px'; l.style.color = 'var(--ink)'; C.enter(c, i, { dir: 'u', dist: 60 }); });
  }
  T.numbers_grid = { v: [(C, d) => numbers(C, d, 0), (C, d) => numbers(C, d, 1), (C, d) => numbers(C, d, 2)] };

  /* ------------------------------------------------------------- specs */
  function specs(C, d, V) {
    const rows = (d.rows || []).map(r => [S(r[0]), S(r[1])]).filter(r => r[0] && r[1]).slice(0, 8), u = C.u, n = rows.length; if (!n) return;
    const R = C.head(d.product || d.title, d.kicker || 'Spec sheet');
    if (V === 1) { // blocks
      const cols = C.portrait ? 2 : (n > 4 ? 4 : n), r2 = Math.ceil(n / cols), gap = 18 * u, cw = (R.w - gap * (cols - 1)) / cols, rh = Math.min((R.h - gap * (r2 - 1)) / r2, 300 * u), y0 = R.y + (R.h - rh * r2 - gap * (r2 - 1)) / 2;
      rows.forEach((r, i) => { const c = C.abs('panel', C.stage, R.x + (i % cols) * (cw + gap), y0 + Math.floor(i / cols) * (rh + gap), cw, rh); c.style.cssText += `;padding:${22 * u}px;display:flex;flex-direction:column;justify-content:space-between;${i === 0 ? 'border-color:var(--a)' : ''}`; const l = C.txt(c, 'm', r[0], { size: 18, maxW: cw - 44 * u, min: 10 }); const v = C.txt(c, 'n', r[1], { size: 72, maxW: cw - 44 * u, maxH: rh * .5, min: 14 }); if (/\d/.test(r[1]) && r[1].length < 14) C.num(v, r[1], C.base + i * .1, .8); C.enter(c, i, { dir: 'u', dist: 50 }); }); return;
    }
    const rh = Math.min(R.h / n, 100 * u), y0 = R.y + (R.h - rh * n) / 2, w = V === 2 ? R.w : Math.min(R.w, 1300 * u);
    rows.forEach((r, i) => { const row = C.abs('', C.stage, R.x, y0 + i * rh, w, rh); row.style.cssText += `;display:flex;align-items:center;justify-content:space-between;gap:${24 * u}px;border-bottom:${V === 2 ? '2px dashed var(--line)' : '1px solid var(--line)'}`; const l = C.txt(row, V === 2 ? 'm' : 'b', r[0], { size: V === 2 ? 22 : 30, maxW: w * .4, min: 11 }); if (V !== 2) l.className += ' mute'; const v = C.txt(row, 'n' + (i === 0 ? ' acc' : ''), r[1], { size: 54, maxW: w * .52, maxH: rh * .9, min: 13 }); v.style.textAlign = 'right'; if (/\d/.test(r[1]) && r[1].length < 14) C.num(v, r[1], C.base + i * .1, .8); C.enter(row, i, { dir: 'l', dist: 60 }); });
  }
  T.specs_sheet = { v: [(C, d) => specs(C, d, 0), (C, d) => specs(C, d, 1), (C, d) => specs(C, d, 2)] };

  /* ------------------------------------------------------------ matrix */
  function matrix(C, d, V) {
    const cols = (d.columns || []).map(S).slice(0, 4), rows = (d.rows || []).map(r => ({ l: S(r[0]), v: (r.slice(1, cols.length + 1)).map(x => x === true || /^(yes|true|y|✓)$/i.test(S(x)) ? 1 : (x === false || /^(no|false|n|none|-)$/i.test(S(x)) ? 0 : S(x))) })).filter(r => r.l).slice(0, 7), u = C.u, nc = cols.length, n = rows.length; if (!nc || !n) return;
    const R = C.head(d.title, d.kicker || 'Feature check'), lw = R.w * (C.portrait ? .38 : .3), cw = (R.w - lw) / nc, rh = Math.min(R.h / (n + 1), 100 * u), y0 = R.y + (R.h - rh * (n + 1)) / 2, svg = C.svg(C.stage, 0, 0, C.W, C.H);
    cols.forEach((c, i) => { const h = C.txt(C.stage, 'h', c, { size: 30, maxW: cw - 16 * u, maxH: rh, min: 11, align: 'center' }); place(h, `left:${R.x + lw + i * cw}px;width:${cw}px;text-align:center;top:${y0 + rh * .5 - parseFloat(h.style.fontSize) * .6}px;white-space:normal`); C.enter(h, i, { dir: 'd', dist: 20 }); });
    rows.forEach((r, ri) => { const y = y0 + (ri + 1) * rh, row = C.abs('', C.stage, R.x, y, R.w, rh); row.style.borderTop = V === 2 ? 'none' : '1px solid var(--line)'; if (V === 2 && ri % 2 === 0) row.style.background = 'color-mix(in srgb,var(--ink) 7%,transparent)'; const l = C.txt(row, 'b', r.l, { size: 30, maxW: lw - 12 * u, min: 12 }); l.style.cssText += `;position:absolute;left:${V === 2 ? 14 * u : 0}px;top:${rh / 2 - parseFloat(l.style.fontSize) * .65}px`; C.enter(row, ri, { dir: 'l', dist: 50 });
      r.v.forEach((v, ci) => { const cx = R.x + lw + ci * cw + cw / 2, cy = y + rh / 2, s = Math.min(rh * .45, 44 * u), t0 = C.base + .4 + ri * .14 + ci * .06;
        if (v === 1) { if (V === 1) { const dt = C.sv(svg, 'circle', { cx, cy, r: s * .45, fill: 'var(--a)' }); C.run(t0, .3, p => dt.setAttribute('r', s * .45 * p), 'back'); } else check(C, svg, cx - s / 2, cy - s / 2, s, 'var(--a)', t0); }
        else if (v === 0) { if (V === 1) { const dt = C.sv(svg, 'circle', { cx, cy, r: s * .4, fill: 'none', stroke: 'var(--mute)', 'stroke-width': 3 }); C.run(t0, .3, p => dt.setAttribute('r', s * .4 * p), 'back'); } else cross(C, svg, cx - s * .35, cy - s * .35, s * .7, 'var(--mute)', t0); }
        else { const t = C.txt(C.stage, 'n', v, { size: 30, maxW: cw - 16 * u, min: 11 }); place(t, `left:${cx - C.measure('n', v, parseFloat(t.style.fontSize)).w / 2}px;top:${cy - parseFloat(t.style.fontSize) * .5}px`); C.enter(t, 0, { at: t0, mode: 'rise', dist: 10 }); } }); });
  }
  T.matrix_ticks = { v: [(C, d) => matrix(C, d, 0), (C, d) => matrix(C, d, 1), (C, d) => matrix(C, d, 2)] };

  /* ------------------------------------------------------- before / after */
  function beforeAfter(C, d, V) {
    const b = d.before || {}, a = d.after || {}, u = C.u, bl = S(b.label || 'Before'), al = S(a.label || 'After'), bv = S(b.value), av = S(a.value); if (!bv || !av) return;
    const R = C.head(d.title, d.kicker || 'Before and after'), port = C.portrait;
    if (V === 0) { // split halves with a wiping divider
      const gap = 0, hw = port ? R.w : R.w / 2, hh = port ? R.h / 2 : R.h;
      [[bl, bv, 0], [al, av, 1]].forEach(([l, v, k]) => { const p = C.abs('', C.stage, R.x + (port ? 0 : k * hw), R.y + (port ? k * hh : 0), hw, hh); p.style.cssText += `;display:flex;flex-direction:column;justify-content:center;padding:0 ${40 * u}px;background:${k ? 'var(--a)' : 'var(--panel)'};${k ? '' : 'border:var(--bw) solid var(--line)'}`; const lab = C.txt(p, 'm', l, { size: 26, maxW: hw - 80 * u }); lab.style.color = k ? 'var(--ona)' : 'var(--mute)'; const val = C.txt(p, 'n', v, { size: 190, maxW: hw - 80 * u, min: 24 }); val.style.color = k ? 'var(--ona)' : 'var(--ink)'; C.num(val, v, C.base + k * .5, 1); C.tw(p, { cl: [port ? (k ? [100, 0, 0, 0] : [0, 0, 0, 0]) : (k ? [0, 0, 0, 100] : [0, 0, 0, 0]), [0, 0, 0, 0]] }, C.base + k * .5, .9, 'expo'); });
    } else if (V === 1) { // arrow flow
      const nb = C.txt(C.stage, 'n', bv, { size: 170, maxW: port ? R.w : R.w * .36, min: 24 }); nb.style.color = 'var(--mute)'; const m1 = C.measure('n', bv, parseFloat(nb.style.fontSize)); place(nb, `left:${R.x}px;top:${port ? R.y + R.h * .1 : R.y + R.h / 2 - m1.h / 2}px`); C.num(nb, bv, C.base, .8);
      const na = C.txt(C.stage, 'n acc', av, { size: 230, maxW: port ? R.w : R.w * .44, min: 24 }); const m2 = C.measure('n', av, parseFloat(na.style.fontSize)); place(na, `left:${port ? R.x : R.x + R.w - m2.w}px;top:${port ? R.y + R.h * .62 : R.y + R.h / 2 - m2.h / 2}px`); C.num(na, av, C.base + .9, 1.1);
      [[bl, nb, m1], [al, na, m2]].forEach(([l, e, m], k) => { const t = C.txt(C.stage, 'm', l, { size: 24, maxW: 400 * u }); place(t, `left:${Math.min(parseFloat(e.style.left), R.x + R.w - C.measure('m', l, parseFloat(t.style.fontSize)).w)}px;top:${parseFloat(e.style.top) + m.h + 10 * u}px;color:var(--ink)`); C.enter(t, k, { at: C.base + k * .9, mode: 'rise', dist: 14 }); });
      const sv = C.svg(C.stage, 0, 0, C.W, C.H), ax = port ? R.x + R.w / 2 : R.x + R.w / 2, ay = port ? R.y + R.h * .44 : R.y + R.h / 2; const p = C.sv(sv, 'path', { d: port ? `M${ax} ${ay - 70 * u}V${ay + 70 * u}M${ax - 30 * u} ${ay + 40 * u}L${ax} ${ay + 72 * u}L${ax + 30 * u} ${ay + 40 * u}` : `M${ax - 90 * u} ${ay}H${ax + 90 * u}M${ax + 60 * u} ${ay - 30 * u}L${ax + 92 * u} ${ay}L${ax + 60 * u} ${ay + 30 * u}`, fill: 'none', stroke: 'var(--a)', 'stroke-width': 9 * u }); C.draw(p, C.base + .6, .6, 'out');
    } else { // stacked bars with delta
      const bn = parseNum(bv), an = parseNum(av), mx = niceScale([bn, an], 4).max, w = R.w * .9;
      [[bl, bv, bn, 0], [al, av, an, 1]].forEach(([l, v, nv, k]) => { const y = R.y + R.h * (.14 + k * .38), h = R.h * .26; if (isFinite(nv)) C.check('before/after', nv, mx); const bar = C.abs('', C.stage, R.x, y, isFinite(nv) ? w * nv / mx : w * (k ? 1 : .6), h); bar.style.background = k ? 'var(--a)' : DIM; bar.style.transformOrigin = '0 50%'; bar.style.borderRadius = 'var(--r)'; C.tw(bar, { sx: [0, 1] }, C.base + k * .5, 1, 'out5'); const t = C.txt(C.stage, 'n', v, { size: 120, maxW: R.w * .5, min: 20 }); t.style.color = k ? 'var(--ona)' : 'var(--ink)'; place(t, `left:${R.x + 24 * u}px;top:${y + h / 2 - parseFloat(t.style.fontSize) * .5}px`); C.num(t, v, C.base + k * .5, 1); const lb = C.txt(C.stage, 'm', l, { size: 22, maxW: 300 * u }); place(lb, `left:${R.x}px;top:${y - 30 * u}px;color:var(--ink)`); C.enter(lb, k); });
      if (isFinite(bn) && isFinite(an) && bn) { const pc = Math.round((an - bn) / bn * 100); const dl = C.txt(C.stage, 'tag', (pc > 0 ? '+' : '') + pc + '%', { size: 44, maxW: 260 * u }); place(dl, `right:${C.W - R.x - R.w}px;top:${R.y + R.h * .5}px`); C.enter(dl, 3, { at: C.base + 1.2 }); }
    }
  }
  T.before_after = { v: [(C, d) => beforeAfter(C, d, 0), (C, d) => beforeAfter(C, d, 1), (C, d) => beforeAfter(C, d, 2)] };
})();

/* Share-of-whole graphics (waffle, treemap) and area / step lines. */
(function () {
  const { S, DIM, PAL, place, txt, wrap, box, grow, pairs, clamp01 } = K;
  const three = f => ({ v: [(C, d) => f(C, d, 0), (C, d) => f(C, d, 1), (C, d) => f(C, d, 2)] });
  function shares(d) {
    const items = pairs(d.items, 'label', 'value').filter(i => i.v > 0).slice(0, 6), tot = items.reduce((a, b) => a + b.v, 0) || 1;
    items.forEach((i, k) => { i.p = i.v / tot * 100; i.k = k; i.pc = Math.round(i.p); });
    return items;
  }
  /* cell counts that sum to exactly n (largest remainder) */
  function cells(items, n) {
    const raw = items.map(i => i.p / 100 * n), c = raw.map(Math.floor); let left = n - c.reduce((a, b) => a + b, 0);
    raw.map((r, i) => [r - c[i], i]).sort((a, b) => b[0] - a[0]).forEach(([, i]) => { if (left > 0) { c[i]++; left--; } });
    return c;
  }
  const legend = (C, items, x, y, w, rh, size) => items.forEach((it, i) => {
    const yy = y + i * rh; box(C, '', x, yy + rh / 2 - 11 * C.u, 22 * C.u, 22 * C.u, `background:${PAL(i)}`);
    const l = txt(C, 'b', it.l, size || 32, x + 42 * C.u, yy + rh / 2, w * .62, { mid: true, min: 12 }), p = txt(C, 'n', it.pc + '%', (size || 32) * 1.15, x + w, yy + rh / 2, w * .3, { mid: true, anchor: 'r', min: 12 });
    C.enter(l, i, { at: C.base + .3, dir: 'l', dist: 30 }); C.num(p, it.pc + '%', C.base + .4 + i * .08, .8);
  });

  /* --------------------------------------------------------------- waffle */
  function waffle(C, d, V) {
    const items = shares(d), u = C.u, P = C.portrait; if (!items.length) return;
    const R = C.head(d.title, d.kicker || 'Share'), N = V === 1 ? 20 : 100, cnt = cells(items, N);
    const owner = []; cnt.forEach((c, i) => { for (let k = 0; k < c; k++) owner.push(i); });
    if (V === 1) { // one strip per item, each cell worth 5%
      const rh = Math.min(R.h / items.length, 130 * u), y0 = R.y + (R.h - rh * items.length) / 2, labW = R.w * (P ? .34 : .24), pw = R.w - labW - 160 * u, gap = 5 * u, cw = (pw - gap * 19) / 20;
      items.forEach((it, i) => {
        const y = y0 + i * rh, l = txt(C, 'b', it.l, 30, R.x, y + rh / 2, labW - 16 * u, { mid: true, min: 12 }); C.enter(l, i, { dir: 'l', dist: 30 });
        for (let k = 0; k < 20; k++) { const on = k < cnt[i], c = box(C, '', R.x + labW + k * (cw + gap), y + rh * .2, cw, rh * .6, `background:${on ? PAL(i) : 'var(--line)'};opacity:${on ? 1 : .55}`); C.tw(c, { sy: [0, 1] }, C.base + i * .12 + k * .02, .3, 'out'); }
        const p = txt(C, 'n', it.pc + '%', 40, R.x + R.w, y + rh / 2, 150 * u, { mid: true, anchor: 'r', min: 12 }); C.num(p, it.pc + '%', C.base + .3 + i * .12, .8);
      });
      return;
    }
    if (V === 0) { // a wide band of 20 x 5 cells (the donut's third layout is the square grid), legend in columns under it
      const g = 5 * u, lc = P ? 2 : 3, lr = Math.ceil(items.length / lc), lh = 66 * u, cs = Math.min((R.w - g * 19) / 20, (R.h * .62 - g * 4) / 5), gh = cs * 5 + g * 4, total = gh + 44 * u + lr * lh, y0 = R.y + Math.max(0, (R.h - total) / 2), gx0 = R.x + (R.w - (cs * 20 + g * 19)) / 2;
      owner.forEach((o, idx) => { const e = box(C, '', gx0 + (idx % 20) * (cs + g), y0 + Math.floor(idx / 20) * (cs + g), cs, cs, `background:${PAL(o)}`); C.tw(e, { sy: [0, 1], o: [0, 1] }, C.base + (idx % 20) * .02 + Math.floor(idx / 20) * .05, .3, 'out'); });
      const cw = R.w / lc; items.forEach((it, i) => {
        const x = R.x + (i % lc) * cw, y = y0 + gh + 44 * u + Math.floor(i / lc) * lh; box(C, '', x, y + lh / 2 - 11 * u, 22 * u, 22 * u, `background:${PAL(i)}`);
        const l = txt(C, 'b', it.l, 30, x + 40 * u, y + lh / 2, cw * .52, { mid: true, min: 12 }), p = txt(C, 'n', it.pc + '%', 34, x + cw - 24 * u, y + lh / 2, cw * .26, { mid: true, anchor: 'r', min: 12 });
        C.enter(l, i, { at: C.base + .5, dir: 'l', dist: 30 }); C.num(p, it.pc + '%', C.base + .6 + i * .08, .8);
      });
      return;
    }
    const gridS = V === 0 ? Math.min(P ? R.w : R.w * .46, P ? R.h * .56 : R.h * .96) : Math.min(P ? R.w * .96 : R.w * .5, P ? R.h * .5 : R.h * .9), gx = P ? R.x + (R.w - gridS) / 2 : (V === 0 ? R.x : R.x + R.w - gridS), gy = P ? R.y : R.y + (R.h - gridS) / 2, g = gridS * .018, cs = (gridS - g * 9) / 10;
    owner.forEach((o, idx) => {
      const r = Math.floor(idx / 10), c = idx % 10, x = gx + c * (cs + g), y = gy + r * (cs + g), e = box(C, '', x, y, cs, cs, `background:${PAL(o)};${V === 2 ? 'border-radius:50%' : ''}`); C.tw(e, { s: [0, 1], o: [0, 1] }, C.base + idx * .008 + o * .1, .3, 'back');
    });
    { // dots, with the biggest share as the headline
      const top = items.reduce((a, b) => b.p > a.p ? b : a), hx = P ? R.x : R.x, hy = P ? gy + gridS + 30 * u : R.y, hw = P ? R.w : R.w - gridS - 60 * u;
      const big = txt(C, 'n acc', top.pc + '%', P ? 230 : 300, hx, hy, hw, { min: 50 }); C.num(big, top.pc + '%', C.base, 1.2); const hl = txt(C, 'h', top.l, 44, hx, hy + big.__m.h + 6 * u, hw, { min: 16 }); C.enter(hl, 2);
      const rest = items.filter(i => i !== top), ly = hy + big.__m.h + 80 * u, lh = R.y + R.h - ly, rh = Math.min(lh / Math.max(rest.length, 1), 70 * u); if (lh > 60 * u && rest.length) legend(C, rest.map((i) => Object.assign({}, i)), hx, ly, Math.min(hw, 520 * u), rh, 26);
    }
  }
  T.share_waffle = three(waffle);

  /* -------------------------------------------------------------- treemap */
  function squarify(vals, x, y, w, h) {
    const tot = vals.reduce((a, b) => a + b, 0), area = vals.map(v => v / tot * w * h), out = []; let rest = area.slice(), rx = x, ry = y, rw = w, rh = h;
    const worst = (row, side) => { const s = row.reduce((a, b) => a + b, 0); return Math.max(side * side * Math.max(...row) / (s * s), s * s / (side * side * Math.min(...row))); };
    while (rest.length) {
      const side = Math.min(rw, rh); let row = [rest[0]], k = 1;
      while (k < rest.length && worst(row.concat(rest[k]), side) <= worst(row, side)) { row.push(rest[k]); k++; }
      const s = row.reduce((a, b) => a + b, 0);
      if (rw >= rh) { const cw = s / rh; let cy = ry; row.forEach(a => { const hh = a / cw; out.push({ x: rx, y: cy, w: cw, h: hh }); cy += hh; }); rx += cw; rw -= cw; }
      else { const ch = s / rw; let cx = rx; row.forEach(a => { const ww = a / ch; out.push({ x: cx, y: ry, w: ww, h: ch }); cx += ww; }); ry += ch; rh -= ch; }
      rest = rest.slice(k);
    }
    return out;
  }
  function binary(vals, idx, x, y, w, h, out) {
    if (idx.length === 1) { out[idx[0]] = { x, y, w, h }; return; }
    const tot = idx.reduce((a, i) => a + vals[i], 0); let acc = 0, cut = 1, best = 1e18;
    for (let k = 1; k < idx.length; k++) { acc += vals[idx[k - 1]]; const dd = Math.abs(acc - tot / 2); if (dd < best) { best = dd; cut = k; } }
    const a = idx.slice(0, cut), b = idx.slice(cut), fa = a.reduce((s, i) => s + vals[i], 0) / tot;
    if (w >= h) { binary(vals, a, x, y, w * fa, h, out); binary(vals, b, x + w * fa, y, w * (1 - fa), h, out); } else { binary(vals, a, x, y, w, h * fa, out); binary(vals, b, x, y + h * fa, w, h * (1 - fa), out); }
  }
  function treemap(C, d, V) {
    const items = shares(d).sort((a, b) => b.v - a.v), u = C.u, P = C.portrait; if (!items.length) return;
    items.forEach((i, k) => { i.k = k; });
    const R = C.head(d.title, d.kicker || 'Share'), vals = items.map(i => i.v), gap = 6 * u;
    let rects = [];
    if (V === 0) rects = squarify(vals, R.x, R.y, R.w, R.h);
    else if (V === 1) { let x = R.x; const tot = vals.reduce((a, b) => a + b, 0); vals.forEach(v => { const w = R.w * v / tot; rects.push({ x, y: R.y, w, h: R.h }); x += w; }); if (P) { rects = []; let y = R.y; vals.forEach(v => { const h = R.h * v / tot; rects.push({ x: R.x, y, w: R.w, h }); y += h; }); } }
    else binary(vals, items.map((_, i) => i), R.x, R.y, R.w, R.h, rects);
    items.forEach((it, i) => {
      const r = rects[i], x = r.x + gap / 2, y = r.y + gap / 2, w = r.w - gap, h = r.h - gap, first = i === 0, col = PAL(i);
      const cell = box(C, '', x, y, w, h, V === 2 ? `border:${5 * u}px solid ${col};background:${first ? 'color-mix(in srgb,var(--a) 14%,transparent)' : 'transparent'}` : (first ? 'background:var(--a)' : 'background:var(--panel);border:var(--bw) solid var(--line)'));
      cell.dataset.layer = 1; C.enter(cell, i, { dir: 'u', dist: 40 });
      if (V !== 2 && !first) box(C, '', x, y, w, 8 * u, `background:${col}`).dataset.layer = 1;
      const fg = first && V !== 2 ? 'var(--ona)' : 'var(--ink)', pad = 22 * u;
      if (w > 170 * u && h > 120 * u) {
        const l = wrap(C, 'b', it.l, 34, x + pad, y + pad, w - pad * 2, h * .4, { min: 13 }); l.style.color = fg; C.enter(l, i, { at: C.base + .15, mode: 'rise', dist: 12 });
        const p = txt(C, 'n', it.pc + '%', Math.min(150, h / u * .36), x + pad, y + h - pad, w - pad * 2, { min: 20 }); p.style.top = (y + h - pad - p.__m.h) + 'px'; p.style.color = V === 2 ? col : fg; C.num(p, it.pc + '%', C.base + .2 + i * .08, .9);
      } else if (w > 70 * u && h > 56 * u) {
        const sz = Math.min(40, w / u * .24), p = txt(C, 'n', it.pc + '%', sz, x + w / 2, y + h / 2, w - 12 * u, { anchor: 'c', mid: true, min: 11 }); p.style.color = fg; C.enter(p, i, { at: C.base + .2 });
      }
    });
  }
  T.share_treemap = three(treemap);

  /* ------------------------------------------------------------ area line */
  function areaLine(C, d, V) {
    const pts = pairs(d.points || d.items, 'label', 'value').slice(0, 10), n = pts.length, u = C.u, P = C.portrait, unit = S(d.unit); if (n < 2) return;
    const R = C.head(d.title, d.kicker || unit || 'Trend'), vals = pts.map(p => p.v), sc = niceScale(vals, 4), mx = Math.max(...vals), svg = C.svg(C.stage, 0, 0, C.W, C.H); C.check('line', mx, sc.max);
    const sp = sc.max - sc.min || 1, lastI = n - 1, hiI = vals.indexOf(mx);
    const geo = (x0, y0, w, h) => ({ X: i => x0 + w * i / (n - 1), Y: v => y0 + h * (1 - (v - sc.min) / sp) });
    const labels = (X, yb, step) => pts.forEach((p, i) => { if (i % step && i !== lastI) return; const l = txt(C, 'm', p.l, 17, X(i), yb, 140 * u, { anchor: i === 0 ? 'l' : i === lastI ? 'r' : 'c', min: 9 }); C.enter(l, i * .3, { mode: 'rise', dist: 8 }); });
    const step = n > 8 || (P && n > 6) ? 2 : 1;
    const gradient = (id, y0, y1) => { const defs = C.sv(svg, 'defs', {}), g = C.sv(defs, 'linearGradient', { id, x1: 0, y1: 0, x2: 0, y2: 1, gradientUnits: 'userSpaceOnUse' }); g.setAttribute('y1', y0); g.setAttribute('y2', y1); [[0, .55], [1, 0]].forEach(([o, a]) => { const s = C.sv(g, 'stop', { offset: o }); s.style.stopColor = 'var(--a)'; s.style.stopOpacity = a; }); };
    const reveal = (el, t0, dur) => C.run(t0, dur, p => { el.style.clipPath = `inset(0 ${((1 - p) * 100).toFixed(2)}% 0 0)`; }, 'out5');
    if (V === 0) { // axis, gradient area, line, dots
      const axW = 90 * u, x0 = R.x + axW + 20 * u, w = R.w - axW - 60 * u, y0 = R.y + 30 * u, h = R.h - 100 * u, { X, Y } = geo(x0, y0, w, h);
      sc.ticks.forEach((t, i) => { const y = Y(t), g = box(C, 'rule', x0, y, w, t === 0 ? 2 : 1); g.style.opacity = t === 0 ? 1 : .45; C.tw(g, { sx: [0, 1] }, C.base + i * .05, .6, 'out'); g.style.transformOrigin = '0 50%'; const l = txt(C, 'm', fmtN(t), 16, R.x + axW, y, axW, { anchor: 'r', mid: true }); C.enter(l, i * .5, { mode: 'rise', dist: 8 }); });
      gradient('ga' + C.W, y0, y0 + h);
      const line = pts.map((p, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)} ${Y(p.v).toFixed(1)}`).join(''), ar = C.sv(svg, 'path', { d: `${line}L${X(lastI)} ${Y(Math.max(sc.min, 0))}L${X(0)} ${Y(Math.max(sc.min, 0))}Z`, fill: `url(#ga${C.W})`, stroke: 'none' }); reveal(ar, C.base, 1.4);
      const ln = C.sv(svg, 'path', { d: line, fill: 'none', stroke: 'var(--a)', 'stroke-width': 5 * u, 'stroke-linejoin': 'round' }); C.draw(ln, C.base, 1.4, 'out5');
      pts.forEach((p, i) => { const dot = C.sv(svg, 'circle', { cx: X(i), cy: Y(p.v), r: (i === hiI ? 11 : 7) * u, fill: i === hiI ? 'var(--a)' : 'var(--bg)', stroke: 'var(--a)', 'stroke-width': 4 * u }); const el = dot; C.run(C.base + 1.4 * i / n, .3, q => el.setAttribute('opacity', q > 0 ? 1 : 0), 'lin'); });
      const hl = txt(C, 'n acc', pts[hiI].s, 44, X(hiI), Y(mx) - 44 * u, 200 * u, { anchor: hiI === 0 ? 'l' : hiI === lastI ? 'r' : 'c', mid: true, min: 14 }); C.enter(hl, 3, { at: C.base + 1.3 });
      labels(X, y0 + h + 24 * u, step);
    } else if (V === 1) { // big end value + delta, bare sparkline
      const first = vals[0], last = vals[lastI], dp = first ? Math.round((last - first) / Math.abs(first) * 100) : 0, tx = R.x, tw = P ? R.w : R.w * .38;
      const big = txt(C, 'n acc', pts[lastI].s, P ? 220 : 270, tx, P ? R.y : R.y + R.h * .12, tw, { min: 40 }); C.num(big, pts[lastI].s, C.base, 1.2);
      if (unit) { const k = txt(C, 'm', unit, 26, tx + 4 * u, parseFloat(big.style.top) + big.__m.h + 4 * u, tw, { min: 12 }); C.enter(k, 2); }
      const dl = txt(C, 'tag', (dp > 0 ? '+' : dp < 0 ? '-' : '') + Math.abs(dp) + '% since ' + pts[0].l, 30, tx, parseFloat(big.style.top) + big.__m.h + 56 * u, tw, { min: 12 }); C.enter(dl, 3, { at: C.base + 1 });
      const cx0 = P ? R.x : R.x + tw + 50 * u, cw = P ? R.w : R.w - tw - 50 * u - 20 * u, cy0 = P ? R.y + R.h * .5 : R.y + 40 * u, ch = P ? R.h * .44 : R.h - 110 * u, { X } = geo(cx0, cy0, cw, ch), lo = Math.min(...vals), span = (mx - lo) || 1, Y = v => cy0 + ch * (1 - (v - lo) / span * .86 - .07);
      const gx = X, line = pts.map((p, i) => `${i ? 'L' : 'M'}${gx(i).toFixed(1)} ${Y(p.v).toFixed(1)}`).join('');
      const ln = C.sv(svg, 'path', { d: line, fill: 'none', stroke: 'var(--a)', 'stroke-width': 6 * u, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }); C.draw(ln, C.base, 1.5, 'out5');
      const loI = vals.indexOf(Math.min(...vals));
      [[loI, 'low'], [hiI, 'high']].forEach(([i, nm], k) => { if (i === lastI && nm === 'low') return; C.sv(svg, 'circle', { cx: gx(i), cy: Y(vals[i]), r: 8 * u, fill: 'var(--ink)' }); const t = txt(C, 'm', pts[i].s + (unit ? '' : ''), 20, gx(i), nm === 'high' ? Y(vals[i]) - 30 * u : Y(vals[i]) + 14 * u, 160 * u, { anchor: i === 0 ? 'l' : i === lastI ? 'r' : 'c', min: 10 }); t.style.color = 'var(--ink)'; C.enter(t, k, { at: C.base + 1.3, mode: 'rise', dist: 8 }); });
      const dot = C.sv(svg, 'circle', { cx: gx(lastI), cy: Y(last), r: 13 * u, fill: 'var(--a)' }); C.run(C.base + 1.4, .3, q => dot.setAttribute('opacity', q > 0 ? 1 : 0), 'lin');
      labels(gx, cy0 + ch + 40 * u, step);
    } else { // period-on-period change as columns up and down from zero, level shown under each period
      const ds = pts.slice(1).map((p, i) => ({ d: p.v - pts[i].v, l: p.l, s: p.s })), dsc = niceScale(ds.every(x => x.d === 0) ? [1, 0] : ds.map(x => x.d), 4), m = ds.length, axW = 90 * u, x0 = R.x + axW + 20 * u, w = R.w - axW - 40 * u, y0 = R.y + 40 * u, h = R.h - 130 * u, bw = Math.min(w / m * .6, 150 * u), cw = w / m;
      const Y = v => y0 + h * (1 - (v - dsc.min) / (dsc.max - dsc.min)), zy = Y(0); ds.forEach(x => C.check('line', x.d, dsc.max));
      dsc.ticks.forEach((t, i) => { const y = Y(t), g = box(C, 'rule', x0, y, w, t === 0 ? 2 : 1); g.style.opacity = t === 0 ? 1 : .35; const l = txt(C, 'm', (t > 0 ? '+' : '') + fmtN(t), 16, R.x + axW, y, axW, { anchor: 'r', mid: true }); C.enter(l, i * .5, { mode: 'rise', dist: 8 }); });
      const bigI = ds.reduce((b2, x, i) => Math.abs(x.d) > Math.abs(ds[b2].d) ? i : b2, 0);
      ds.forEach((x, i) => {
        const cx = x0 + (i + .5) * cw, up = x.d >= 0, top = Math.min(zy, Y(x.d)), hgt = Math.max(3, Math.abs(zy - Y(x.d)));
        const b = box(C, '', cx - bw / 2, top, bw, hgt, `background:${up ? (i === bigI ? 'var(--a)' : 'color-mix(in srgb,var(--a) 62%,var(--bg))') : 'var(--neg)'}`); b.style.transformOrigin = up ? '50% 100%' : '50% 0'; C.tw(b, { sy: [0, 1] }, C.base + i * .1, .8, C.pers.mode === 'snap' ? 'step8' : 'out5');
        const dl = (x.d > 0 ? '+' : x.d < 0 ? '-' : '') + fmtN(Math.abs(x.d)), v = txt(C, 'n', dl, P ? 30 : 38, cx, up ? top - 10 * u : top + hgt + 10 * u, cw, { anchor: 'c', min: 10 }); if (up) v.style.top = (top - 10 * u - v.__m.h) + 'px'; if (i === bigI) v.style.color = up ? 'var(--a)' : 'var(--neg)'; C.num(v, dl, C.base + i * .1, .7);
        const l = txt(C, 'm', x.l, 17, cx, y0 + h + 20 * u, cw, { anchor: 'c', min: 9 }), l2 = txt(C, 'm', x.s, 17, cx, y0 + h + 44 * u, cw, { anchor: 'c', min: 9 }); l2.style.color = 'var(--ink)'; C.enter(l, i * .3, { mode: 'rise', dist: 8 }); C.enter(l2, i * .3 + .1, { mode: 'rise', dist: 8 });
      });
    }
  }
  T.line_area = three(areaLine);
})();

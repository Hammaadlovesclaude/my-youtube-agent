/* More charts: score rings, linear gauges, horizontal bars, ranking ladders, split-screen versus.
   Scales come from niceScale() (axis max >= data max) or from the stated maximum. */
(function () {
  const { S, DIM, PAL, place, txt, box, grow, growY, ring, pairs, clamp01 } = K;
  const three = f => ({ v: [(C, d) => f(C, d, 0), (C, d) => f(C, d, 1), (C, d) => f(C, d, 2)] });
  const unitTop = (m, fs) => m.h * .92 - fs * 1.25; // baseline-ish offset for a small unit beside a big number

  /* ---------------------------------------------------------- score ring */
  function scoreRing(C, d, V) {
    const u = C.u, v = parseNum(d.value), mx = parseNum(d.max), max = isFinite(mx) && mx > 0 ? mx : 10, sv = S(d.value); if (!isFinite(v)) return;
    C.check('score', v, max);
    const br = pairs(d.breakdown, 'label', 'value').slice(0, V === 1 ? 4 : 6); br.forEach(b => C.check('score part', b.v, max));
    const R = C.head(d.title, d.kicker || 'Verdict'), P = C.portrait, svg = C.svg(C.stage, 0, 0, C.W, C.H), has = br.length > 0;
    const zw = P || !has ? R.w : R.w * .44, zh = P && has ? R.h * .52 : R.h, cx = R.x + zw / 2, cy = R.y + zh / 2;
    const rr = Math.min(zw * .42, zh * .42, 320 * u);
    const mainRing = (r, sw) => { ring(C, svg, cx, cy, r, sw, clamp01(v / max), C.base, 1.4, 'var(--a)'); };
    const center = (r, size) => {
      const big = txt(C, 'n acc', sv, size, cx, cy - 8 * u, r * 1.5, { anchor: 'c', mid: true, min: 30 }); C.num(big, sv, C.base, 1.3);
      const of = txt(C, 'm', '/ ' + fmtN(max), Math.max(20, size * .2), cx, cy + big.__m.h * .5 + 4 * u, r * 1.4, { anchor: 'c' }); C.enter(of, 3);
    };
    const bx = P || !has ? R.x : R.x + zw + 50 * u, bw = P || !has ? R.w : R.w - zw - 50 * u, by = P ? R.y + zh + 20 * u : R.y, bh = P ? R.h - zh - 20 * u : R.h;
    if (V === 0) { // one big ring; breakdown as pip meters
      mainRing(rr, rr * .16); center(rr, rr * .9);
      const n = br.length, rh = Math.min(bh / Math.max(n, 1), 120 * u), y0 = by + (bh - rh * n) / 2;
      br.forEach((b, i) => {
        const y = y0 + i * rh, l = txt(C, 'b', b.l, 28, bx, y, bw * .66, { min: 12 }), vs = txt(C, 'n', b.s, 34, bx + bw, y - 4 * u, bw * .3, { anchor: 'r', min: 12 });
        C.enter(l, i, { dir: 'l', dist: 30, at: C.base + .3 }); C.num(vs, b.s, C.base + .5 + i * .1, .9);
        const N = 10, gap = 5 * u, pw = (bw - gap * (N - 1)) / N, on = Math.round(clamp01(b.v / max) * N);
        for (let k = 0; k < N; k++) { const p = box(C, '', bx + k * (pw + gap), y + rh * .62, pw, 14 * u, `background:${k < on ? 'var(--a)' : 'var(--line)'}`); C.tw(p, { sy: [0, 1], o: [0, 1] }, C.base + .5 + i * .1 + k * .03, .3, 'out'); }
      });
    } else if (V === 1) { // concentric rings, legend beside
      const sw = rr * .085, step = sw * 1.5;
      mainRing(rr - sw / 2, sw);
      br.forEach((b, i) => ring(C, svg, cx, cy, rr - sw / 2 - (i + 1) * step, sw, clamp01(b.v / max), C.base + .15 * (i + 1), 1.3, PAL(i + 1)));
      const ri = rr - sw / 2 - (br.length + 1) * step; center(Math.max(ri, rr * .3), Math.max(40 * u, ri * .8));
      const n = br.length, rh = Math.min(bh / Math.max(n + 1, 1), 110 * u), y0 = by + (bh - rh * (n + 1)) / 2;
      [{ l: 'Overall', s: sv, c: 'var(--a)' }].concat(br.map((b, i) => ({ l: b.l, s: b.s, c: PAL(i + 1) }))).forEach((b, i) => {
        const y = y0 + i * rh; box(C, '', bx, y + 8 * u, 20 * u, 20 * u, `background:${b.c}`);
        const l = txt(C, 'b', b.l, 30, bx + 38 * u, y, bw * .6, { min: 12 }), vs = txt(C, 'n', b.s, 36, bx + bw, y - 4 * u, bw * .26, { anchor: 'r', min: 12 });
        C.enter(l, i, { dir: 'l', dist: 30, at: C.base + .4 }); C.num(vs, b.s, C.base + .5 + i * .1, .9);
      });
    } else { // one ring, then a grid of small rings
      mainRing(rr, rr * .16); center(rr, rr * .9);
      const n = br.length, cols = P ? 3 : n > 4 ? 3 : 2, rows = Math.ceil(n / cols), cw = bw / cols, chh = Math.min(bh / Math.max(rows, 1), 260 * u);
      br.forEach((b, i) => {
        const gx = bx + (i % cols) * cw + cw / 2, gy = by + (bh - chh * rows) / 2 + Math.floor(i / cols) * chh, r = Math.min(cw * .3, chh * .3, 95 * u);
        ring(C, svg, gx, gy + r + 4 * u, r, r * .2, clamp01(b.v / max), C.base + .4 + i * .12, 1, PAL(i + 1));
        const vs = txt(C, 'n', b.s, r * .75, gx, gy + r + 4 * u, r * 1.5, { anchor: 'c', mid: true, min: 12 }); C.num(vs, b.s, C.base + .5 + i * .12, .9);
        const l = txt(C, 'm', b.l, 20, gx, gy + 2 * r + 18 * u, cw - 16 * u, { anchor: 'c', min: 11 }); C.enter(l, i, { at: C.base + .6, mode: 'rise', dist: 12 });
      });
    }
  }
  T.score_ring = three(scoreRing);

  /* --------------------------------------------------------- linear gauge */
  function gaugeBar(C, d, V) {
    const u = C.u, v = parseNum(d.value); if (!isFinite(v)) return;
    const mx0 = parseNum(d.max), scale = isFinite(mx0) && mx0 > 0 ? Math.max(mx0, v) : v <= 100 ? 100 : niceScale([v], 5).max; C.check('gauge', v, scale);
    const sv = S(d.value), unit = S(d.unit), lab = S(d.label), R = C.head(d.title, d.kicker || lab), frac = clamp01(v / scale), P = C.portrait;
    const sc = niceScale([scale], 5), ticks = sc.ticks.filter(t => t <= scale + 1e-9); if (scale - ticks[ticks.length - 1] > sc.step * .3) ticks.push(scale);
    const val = (size, x, y, maxW, cls, o = {}) => { // big value with its unit set beside it
      const un = unit ? C.measure('m', unit, 28 * u).w + 14 * u : 0, big = txt(C, cls || 'n acc', sv, size, x, y, Math.max(maxW - un, 60 * u), Object.assign({ min: 30 }, o)); C.num(big, sv, C.base, 1.3);
      if (unit) { const m = big.__m, uf = Math.min(34, Math.max(20, parseFloat(big.style.fontSize) * .2)), ue = txt(C, 'm', unit, uf, x + m.w + 14 * u, y + unitTop(m, uf * u), maxW - m.w - 14 * u, { min: 12 }); C.enter(ue, 2); }
      return big;
    };
    const tickLbl = (t, x, y, o) => txt(C, 'm', fmtN(t), 17, x, y, 120 * u, o);
    if (V === 0) { // thermometer bar with a ruler under it
      const vs = P ? 200 : 250, bh = 76 * u, vh = vs * u * .92, tot = vh + 50 * u + bh + 70 * u, y0 = R.y + Math.max(0, (R.h - tot) / 2);
      val(vs, R.x, y0, R.w); const by = y0 + vh + 50 * u;
      box(C, 'bgL', R.x, by, R.w, bh, 'opacity:.7'); const f = box(C, 'bgA', R.x, by, R.w * frac, bh); grow(C, f, C.base, 1.4);
      ticks.forEach((t, i) => { const x = R.x + R.w * t / scale; box(C, 'tick', x - 1, by + bh, 2, 14 * u, 'background:var(--ink)'); const l = tickLbl(t, x, by + bh + 22 * u, { anchor: i === 0 ? 'l' : i === ticks.length - 1 ? 'r' : 'c' }); C.enter(l, i * .4, { mode: 'rise', dist: 10 }); });
    } else if (V === 1) { // vertical tube
      const tw = 150 * u, th = Math.min(R.h * .95, 640 * u), tx = R.x + (P ? 30 * u : R.w * .1), ty = R.y + (R.h - th) / 2;
      const tube = box(C, '', tx, ty, tw, th, 'border:4px solid var(--ink);border-radius:var(--r);background:var(--panel)'); tube.dataset.layer = 1;
      const f = box(C, 'bgA', tx + 4, ty + 4 + (th - 8) * (1 - frac), tw - 8, (th - 8) * frac); f.dataset.layer = 1; growY(C, f, C.base, 1.4);
      ticks.forEach((t, i) => { const y = ty + 4 + (th - 8) * (1 - t / scale); box(C, 'tick', tx + tw, y - 1, 16 * u, 2, 'background:var(--ink)'); const l = tickLbl(t, tx + tw + 28 * u, y, { mid: true }); C.enter(l, i * .4, { mode: 'rise', dist: 10 }); });
      const vx = tx + tw + 150 * u; val(P ? 190 : 260, vx, ty + th / 2 - (P ? 100 : 130) * u, R.x + R.w - vx);
      if (lab) { const l = txt(C, 'b', lab, 36, vx, ty + th / 2 + (P ? 120 : 170) * u, R.x + R.w - vx, { min: 16 }); C.enter(l, 3); }
    } else { // fat bar, the value written on the bar
      const bh = (P ? 220 : 260) * u, by = R.y + (R.h - bh) / 2, ry = by - 40 * u;
      box(C, '', R.x, by, R.w, bh, 'background:var(--panel);border:var(--bw) solid var(--line)').dataset.layer = 1;
      const f = box(C, 'bgA', R.x, by, R.w * frac, bh); f.dataset.layer = 1; grow(C, f, C.base, 1.4);
      const fs = bh * .62, tw = C.measure('n', sv, fs).w + (unit ? C.measure('m', unit, 28 * u).w + 30 * u : 0), inside = R.w * frac > tw + 60 * u;
      const vx = inside ? R.x + R.w * frac - 30 * u - tw : R.x + R.w * frac + 30 * u;
      if (inside || R.x + R.w - vx >= tw) { const big = txt(C, 'n', sv, fs / u, vx, by + (bh - fs * .92) / 2, R.x + R.w - vx, { min: 30 }); big.style.color = inside ? 'var(--ona)' : 'var(--a)'; C.num(big, sv, C.base, 1.3); if (unit) { const m = big.__m, ue = txt(C, 'm', unit, 28, vx + m.w + 14 * u, by + (bh - fs * .92) / 2 + unitTop(m, 28 * u), R.x + R.w - vx - m.w, { min: 12 }); ue.style.color = inside ? 'var(--ona)' : 'var(--mute)'; C.enter(ue, 2); } }
      else { const big = txt(C, 'n acc', sv, fs / u, R.x + 30 * u, by + (bh - fs * .92) / 2, R.w - 60 * u, { min: 30 }); C.num(big, sv, C.base, 1.3); }
      ticks.forEach((t, i) => { const x = R.x + R.w * t / scale; box(C, 'tick', x - 1, ry, 2, 26 * u, 'background:var(--ink)'); const l = tickLbl(t, x, ry - 22 * u, { anchor: i === 0 ? 'l' : i === ticks.length - 1 ? 'r' : 'c' }); C.enter(l, i * .4, { mode: 'rise', dist: 10 }); });
      if (lab) { const l = txt(C, 'b', lab, 36, R.x, by + bh + 36 * u, R.w, { min: 16 }); C.enter(l, 3); }
    }
  }
  T.gauge_bar = three(gaugeBar);

  /* ------------------------------------------------------ horizontal bars */
  function barsH(C, d, V) {
    const pts = pairs(d.points || d.items, 'label', 'value').slice(0, 8), u = C.u, unit = S(d.unit), n = pts.length; if (!n) return;
    const R = C.head(d.title, d.kicker || unit || 'Chart'), sc = niceScale(pts.map(p => p.v), 5), P = C.portrait, hi = pts.findIndex(p => p.v === Math.max(...pts.map(q => q.v)));
    pts.forEach(p => C.check('bars', p.v, sc.max));
    const labW = V === 2 ? 0 : Math.min(R.w * (P ? .3 : .22), 330 * u), valW = 150 * u, axH = V === 0 ? 50 * u : 0;
    const px = R.x + labW + 16 * u, pw = R.w - labW - 16 * u - valW, rh = Math.min((R.h - axH) / n, 120 * u), y0 = R.y + (R.h - axH - rh * n) / 2;
    const X = v => px + pw * (v - sc.min) / (sc.max - sc.min), zx = X(0);
    if (V === 0) sc.ticks.forEach((t, i) => { const x = X(t); const g = box(C, 'rule', x, y0 - 6 * u, 1.5, rh * n + 12 * u); g.style.opacity = t === 0 ? 1 : .5; C.tw(g, { sy: [0, 1] }, C.base + i * .05, .5, 'out'); g.style.transformOrigin = '50% 0'; const l = txt(C, 'm', fmtN(t), 16, x, y0 + rh * n + 14 * u, 100 * u, { anchor: 'c' }); C.enter(l, i * .5, { mode: 'rise', dist: 8 }); });
    pts.forEach((p, i) => {
      const y = y0 + i * rh, bh = V === 1 ? rh * .72 : V === 2 ? rh * .78 : rh * .56, by = y + (rh - bh) / 2, x0 = Math.min(zx, X(p.v)), w = Math.abs(X(p.v) - zx), top = i === hi;
      if (V === 2) { const tr = box(C, 'bgL', px - 16 * u - 0, by, pw + valW, bh, 'opacity:.55'); tr.dataset.layer = 1; }
      if (V === 1) { // segmented: one block per tick step
        const N = Math.max(8, Math.min(30, Math.round(pw / (28 * u)))), bw = pw / N, on = Math.max(.0001, clamp01((p.v - sc.min) / (sc.max - sc.min)) * N);
        for (let k = 0; k < N; k++) { const fillk = clamp01(on - k), s = box(C, '', px + k * bw, by, bw - 5 * u, bh, `background:${fillk >= .5 ? (top ? 'var(--a)' : 'color-mix(in srgb,var(--a) 62%,var(--bg))') : 'var(--line)'};opacity:${fillk >= .5 ? 1 : .6}`); C.tw(s, { sy: [0, 1] }, C.base + i * .08 + k * .02, .3, 'out'); }
      } else { const bar = box(C, top ? 'bgA' : '', x0, by, Math.max(w, 2), bh, top ? '' : 'background:' + (V === 2 ? 'color-mix(in srgb,var(--a) 70%,var(--bg))' : 'var(--ink)') + ';opacity:' + (V === 2 ? 1 : .82)); grow(C, bar, C.base + i * .08, .9, p.v < 0 ? '100% 50%' : '0 50%'); }
      if (V === 2) { const l = txt(C, 'b', p.l, 30, px + 18 * u, by + bh / 2, pw - 30 * u, { mid: true, min: 12 }); l.style.color = top ? 'var(--ona)' : 'var(--ink)'; C.enter(l, i, { dir: 'l', dist: 30 }); }
      else { const l = txt(C, 'b', p.l, 28, R.x, y + rh / 2, labW, { mid: true, min: 12 }); C.enter(l, i, { dir: 'l', dist: 30 }); }
      const vs = V === 1 ? txt(C, 'n', p.s + (unit ? '' : ''), 34, px + pw + 26 * u, y + rh / 2, valW - 26 * u, { mid: true, min: 12, color: top ? 'var(--a)' : undefined })
        : V === 2 ? txt(C, 'n', p.s, 36, px + pw + valW - 20 * u, by + bh / 2, valW - 30 * u, { mid: true, anchor: 'r', min: 12 })
          : txt(C, 'n', p.s, 32, Math.min(Math.max(X(p.v), zx) + 18 * u, px + pw - 10 * u), by + bh / 2, 150 * u, { mid: true, min: 12 });
      C.num(vs, p.s, C.base + .2 + i * .08, .9);
    });
  }
  T.bars_horizontal = three(barsH);

  /* ------------------------------------------------------- ranking ladder */
  function rankLadder(C, d, V) {
    const items = pairs(d.items, 'name', 'value').sort((a, b) => d.order === 'asc' ? a.v - b.v : b.v - a.v).slice(0, 8), n = items.length, unit = S(d.unit), u = C.u; if (!n) return;
    const R = C.head(d.title, d.kicker || (unit ? 'Ranked in ' + unit : 'Ranking')), P = C.portrait, sc = niceScale(items.map(i => i.v), 4); items.forEach(i => C.check('rank', i.v, sc.max));
    const lead = items[0].v, X0 = v => (v - sc.min) / (sc.max - sc.min), z0 = X0(0);
    if (V === 0) { // leaderboard whose rows shrink down the list
      const wts = items.map((_, i) => 1 - i * .075), sum = wts.reduce((a, b) => a + b, 0), cap = (P ? 190 : 150) * u; let y = R.y + Math.max(0, (R.h - Math.min(R.h, cap * sum)) / 2);
      const k = Math.min(R.h / sum, cap);
      items.forEach((it, i) => {
        const rh = k * wts[i], fs = Math.max(26, 96 * wts[i] * (P ? .78 : 1) * Math.min(1, rh / (96 * u))), top = i === 0;
        const nm = txt(C, top ? 'h' : 'b', it.l, fs * .72, R.x, y + rh / 2, R.w * .6, { mid: true, min: 12 }); nm.style.color = top ? 'var(--a)' : 'var(--ink)';
        const vs = txt(C, 'n', it.s + (unit ? ' ' + unit : ''), fs, R.x + R.w, y + rh / 2, R.w * .36, { mid: true, anchor: 'r', min: 12 }); if (top) vs.style.color = 'var(--a)';
        const r = box(C, 'rule', R.x, y + rh - 1, R.w, 2); r.style.transformOrigin = '0 50%'; C.tw(r, { sx: [0, 1] }, C.base + i * .08, .6, 'out');
        C.enter(nm, i, { dir: 'l', dist: 40 }); C.num(vs, vs.textContent, C.base + .1 + i * .08, .9); y += rh;
      });
    } else if (V === 1) { // dots on a shared track
      const labW = P ? 0 : R.w * .26, axH = 50 * u, px = R.x + labW + (P ? 10 * u : 20 * u), pw = R.w - labW - (P ? 20 * u : 40 * u) - 130 * u, rh = Math.min((R.h - axH) / n, (P ? 150 : 110) * u), y0 = R.y + (R.h - axH - rh * n) / 2, X = v => px + pw * X0(v);
      sc.ticks.forEach((t, i) => { const g = box(C, 'rule', X(t), y0, 1.5, rh * n); g.style.opacity = .5; C.tw(g, { sy: [0, 1] }, C.base + i * .05, .5, 'out'); g.style.transformOrigin = '50% 0'; const l = txt(C, 'm', fmtN(t), 16, X(t), y0 + rh * n + 14 * u, 100 * u, { anchor: 'c' }); C.enter(l, i * .4, { mode: 'rise', dist: 8 }); });
      items.forEach((it, i) => {
        const y = y0 + i * rh, ty = P ? y + rh * .68 : y + rh / 2, top = i === 0, r = (top ? 17 : 12) * u;
        const nm = txt(C, 'b', it.l, 28, P ? R.x : R.x, P ? y + rh * .3 : ty, P ? R.w * .8 : labW - 10 * u, { mid: true, min: 12 }); C.enter(nm, i, { dir: 'l', dist: 30 });
        const ln = box(C, '', Math.min(X(0), X(it.v)), ty - 1.5, Math.abs(X(it.v) - X(0)), 3, 'background:' + (top ? 'var(--a)' : 'var(--mute)')); grow(C, ln, C.base + i * .08, .9);
        const dot = box(C, '', X(it.v) - r, ty - r, r * 2, r * 2, `border-radius:50%;background:${top ? 'var(--a)' : 'var(--bg)'};border:${4 * u}px solid ${top ? 'var(--a)' : 'var(--ink)'}`); C.tw(dot, { x: [X(0) - X(it.v), 0], o: [0, 1] }, C.base + i * .08, .9, 'out5');
        const vs = txt(C, 'n', it.s, 32, X(it.v) + r + 16 * u, ty, 140 * u, { mid: true, min: 12 }); if (top) vs.style.color = 'var(--a)'; C.num(vs, it.s, C.base + .3 + i * .08, .8);
      });
    } else { // gap to the leader
      const rh = Math.min(R.h / n, 130 * u), y0 = R.y + (R.h - rh * n) / 2, tw = R.w - 170 * u - (P ? 0 : 0);
      items.forEach((it, i) => {
        const y = y0 + i * rh, top = i === 0, bh = Math.max(14 * u, rh * .2), by = y + rh * .62, gap = it.v - lead;
        const nm = txt(C, 'b', it.l, 30, R.x, y + 6 * u, R.w * .56, { min: 12 }); if (top) nm.style.color = 'var(--a)'; C.enter(nm, i, { dir: 'l', dist: 30 });
        const vs = txt(C, 'n', it.s + (unit ? ' ' + unit : ''), 34, R.x + R.w, y + 2 * u, R.w * .4, { anchor: 'r', min: 12 }); C.num(vs, vs.textContent, C.base + .2 + i * .08, .8);
        box(C, 'bgL', R.x, by, R.w, bh, 'opacity:.6'); const f = box(C, top ? 'bgA' : '', R.x + R.w * Math.min(z0, X0(it.v)), by, Math.max(2, R.w * Math.abs(X0(it.v) - z0)), bh, top ? '' : 'background:var(--ink);opacity:.85'); grow(C, f, C.base + i * .08, .9, it.v < 0 ? '100% 50%' : '0 50%');
        if (!top) { const g = txt(C, 'm', (gap > 0 ? '+' : '-') + fmtN(Math.abs(gap)) + (unit ? ' ' + unit : ''), 22, R.x + R.w, by - 30 * u - 0, 220 * u, { anchor: 'r', min: 10 }); g.style.color = 'var(--neg)'; C.enter(g, i, { at: C.base + .5, mode: 'rise', dist: 10 }); }
        else { const g = txt(C, 'm', 'Leader', 22, R.x + R.w, by - 30 * u, 220 * u, { anchor: 'r' }); g.style.color = 'var(--a)'; C.enter(g, i, { at: C.base + .5, mode: 'rise', dist: 10 }); }
      });
    }
  }
  T.rank_ladder = three(rankLadder);

  /* -------------------------------------------------------- versus, split */
  function vsItems(d) {
    const LOWER = /price|cost|weight|heav|thick|latency|lag|time to|noise|gap|bezel|power draw|wait|fee|charge time|boot|delay/i;
    return (d.items || []).map(i => { const a = parseNum(i.a), b = parseNum(i.b), dir = i.better === 'lower' || i.better === 'higher' ? i.better : (LOWER.test(S(i.label)) ? 'lower' : 'higher'); return { l: S(i.label), a, b, sa: S(i.a), sb: S(i.b), unit: S(i.unit), win: a === b ? -1 : ((dir === 'lower') === (a < b) ? 0 : 1) }; }).filter(i => isFinite(i.a) && isFinite(i.b)).slice(0, 5);
  }
  function versusSplit(C, d, V) {
    const items = vsItems(d), names = (d.names && d.names.length >= 2 ? d.names : ['A', 'B']).map(S), n = items.length, u = C.u; if (!n) return;
    const R = C.head(d.title, d.kicker || 'Head to head'), P = C.portrait, hw = R.w / 2;
    if (V === 0) { // two halves, winner filled
      const hh = 70 * u, rh = Math.min((R.h - hh - 10 * u) / n, 190 * u), y0 = R.y + (R.h - hh - 10 * u - rh * n) / 2;
      names.slice(0, 2).forEach((nm, k) => { const t = txt(C, 'h', nm, 34, R.x + k * hw + hw / 2, y0 + hh / 2, hw - 30 * u, { anchor: 'c', mid: true, min: 12 }); C.enter(t, k, { dir: 'd', dist: 20 }); });
      items.forEach((it, i) => {
        const y = y0 + hh + 10 * u + i * rh;
        [[it.a, it.sa, 0], [it.b, it.sb, 1]].forEach(([, s, k]) => {
          const win = it.win === k, cell = box(C, '', R.x + k * hw + (k ? 4 * u : 0), y + 4 * u, hw - 4 * u, rh - 8 * u, win ? 'background:var(--a)' : 'border:var(--bw) solid var(--line);background:var(--panel)'); cell.dataset.layer = 1; C.enter(cell, i, { dir: k ? 'r' : 'l', dist: 80 });
          const v = txt(C, 'n', s + (it.unit ? ' ' + it.unit : ''), 100, R.x + k * hw + hw / 2, y + rh / 2 + 16 * u, hw - 50 * u, { anchor: 'c', mid: true, min: 18 }); v.style.color = win ? 'var(--ona)' : 'var(--ink)'; C.num(v, v.textContent, C.base + .2 + i * .1, .9);
        });
        const l = txt(C, 'm', it.l, 18, R.x + hw, y + 16 * u, hw * .9, { anchor: 'c', min: 11 }); l.style.cssText += ';background:var(--bg);padding:.25em .7em;border:var(--bw) solid var(--line)'; l.style.left = (parseFloat(l.style.left) - 0) + 'px'; C.enter(l, i, { at: C.base + .3, mode: 'rise', dist: 10 });
      });
    } else if (V === 1) { // tug of war: one bar per item split by the ratio
      const rh = Math.min(R.h / n, 200 * u), y0 = R.y + (R.h - rh * n) / 2, bh = Math.min(rh * .36, 56 * u);
      const h0 = txt(C, 'h', names[0], 30, R.x, y0 - 28 * u, hw - 20 * u, { min: 12 }); h0.style.color = 'var(--a)'; const h1 = txt(C, 'h', names[1], 30, R.x + R.w, y0 - 28 * u, hw - 20 * u, { anchor: 'r', min: 12 }); C.enter(h0, 0); C.enter(h1, 1);
      items.forEach((it, i) => {
        const y = y0 + i * rh + 12 * u, tot = Math.abs(it.a) + Math.abs(it.b) || 1, wa = (R.w - 6 * u) * Math.abs(it.a) / tot, wb = R.w - 6 * u - wa, by = y + rh * .4;
        const l = txt(C, 'm', it.l, 20, R.x + R.w / 2, y + 4 * u, R.w * .5, { anchor: 'c', min: 11 }); C.enter(l, i, { mode: 'rise', dist: 10 });
        const ba = box(C, it.win === 0 ? 'bgA' : '', R.x, by, wa, bh, it.win === 0 ? '' : 'background:color-mix(in srgb,var(--a) 45%,var(--bg))'); grow(C, ba, C.base + i * .1, 1, '0 50%');
        const bb = box(C, '', R.x + wa + 6 * u, by, wb, bh, 'background:' + (it.win === 1 ? 'var(--ink)' : DIM)); grow(C, bb, C.base + i * .1, 1, '100% 50%');
        const va = txt(C, 'n', it.sa + (it.unit ? ' ' + it.unit : ''), 40, R.x, by + bh + 8 * u, R.w * .4, { min: 14 }), vb = txt(C, 'n', it.sb + (it.unit ? ' ' + it.unit : ''), 40, R.x + R.w, by + bh + 8 * u, R.w * .4, { anchor: 'r', min: 14 });
        if (it.win === 0) va.style.color = 'var(--a)'; C.num(va, va.textContent, C.base + .2 + i * .1, .9); C.num(vb, vb.textContent, C.base + .2 + i * .1, .9);
      });
    } else { // butterfly: bars out from a centre axis, each row on its own scale (units differ)
      const hh = 56 * u, rh = Math.min((R.h - hh) / n, 190 * u), y0 = R.y + hh + (R.h - hh - rh * n) / 2, cx = R.x + hw, half = hw - 190 * u;
      const nm0 = txt(C, 'h', names[0], 30, cx - 20 * u, R.y + 4 * u, hw - 30 * u, { anchor: 'r', min: 12 }); nm0.style.color = 'var(--a)'; const nm1 = txt(C, 'h', names[1], 30, cx + 20 * u, R.y + 4 * u, hw - 30 * u, { min: 12 }); C.enter(nm0, 0); C.enter(nm1, 1);
      items.forEach((it, i) => {
        const y = y0 + i * rh, bh = Math.min(rh * .34, 54 * u), by = y + rh * .42, sc = niceScale([Math.abs(it.a), Math.abs(it.b)], 3), wa = half * Math.abs(it.a) / sc.max, wb = half * Math.abs(it.b) / sc.max; C.check('versus', Math.max(Math.abs(it.a), Math.abs(it.b)), sc.max);
        const ax = box(C, '', cx - 1.5, by - 10 * u, 3, bh + 20 * u, 'background:var(--ink)'); ax.style.transformOrigin = '50% 50%'; C.tw(ax, { sy: [0, 1] }, C.base + i * .1, .5, 'out');
        const l = txt(C, 'm', it.l, 20, cx, y + 8 * u, R.w * .5, { anchor: 'c', min: 11 }); C.enter(l, i, { mode: 'rise', dist: 10 });
        const ba = box(C, it.win === 0 ? 'bgA' : '', cx - 3 * u - wa, by, wa, bh, it.win === 0 ? '' : 'background:color-mix(in srgb,var(--a) 45%,var(--bg))'); grow(C, ba, C.base + i * .1, 1, '100% 50%');
        const bb = box(C, '', cx + 3 * u, by, wb, bh, 'background:' + (it.win === 1 ? 'var(--ink)' : DIM)); grow(C, bb, C.base + i * .1, 1, '0 50%');
        const va = txt(C, 'n', it.sa + (it.unit ? ' ' + it.unit : ''), 36, cx - 3 * u - wa - 14 * u, by + bh / 2, 180 * u, { anchor: 'r', mid: true, min: 12 }), vb = txt(C, 'n', it.sb + (it.unit ? ' ' + it.unit : ''), 36, cx + 3 * u + wb + 14 * u, by + bh / 2, 180 * u, { mid: true, min: 12 });
        va.style.color = it.win === 0 ? 'var(--a)' : 'var(--ink)'; C.num(va, va.textContent, C.base + .2 + i * .1, .9); C.num(vb, vb.textContent, C.base + .2 + i * .1, .9);
      });
    }
  }
  T.versus_split = three(versusSplit);
})();

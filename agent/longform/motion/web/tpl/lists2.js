/* More list-shaped and number graphics: price comparison, counters, checklists, vertical timelines. */
(function () {
  const { S, DIM, PAL, place, txt, wrap, box, grow, pairs, clamp01 } = K;
  const three = f => ({ v: [(C, d) => f(C, d, 0), (C, d) => f(C, d, 1), (C, d) => f(C, d, 2)] });
  const NUMRE2 = /^([^\d\-]*)(-?\d[\d,]*(?:\.\d+)?)([\s\S]*)$/;

  /* ------------------------------------------------------- price compare */
  function priceCompare(C, d, V) {
    const u = C.u, val = S(d.value), old = S(d.old), nv = parseNum(val), ov = parseNum(old); if (!isFinite(nv)) return;
    const R = C.head(d.title, d.kicker || d.label), has = isFinite(ov) && ov > 0 && ov !== nv, P = C.portrait, delta = has ? Math.round((nv - ov) / ov * 100) : 0, good = delta < 0;
    const dtxt = (delta > 0 ? '+' : '-') + Math.abs(delta) + '%', lab = S(d.label);
    if (has) C.check('price', Math.max(nv, ov), Math.max(nv, ov));
    if (V === 0) { // two cards: was, now
      const gap = 36 * u, cw = has ? (P ? R.w : (R.w - gap) / 2) : Math.min(R.w, 900 * u), ch = has ? (P ? Math.min((R.h - gap) / 2, 400 * u) : Math.min(R.h * .8, 480 * u)) : Math.min(R.h * .8, 480 * u);
      const x0 = has ? R.x : R.x + (R.w - cw) / 2, y0 = has ? (P ? R.y + (R.h - ch * 2 - gap) / 2 : R.y + (R.h - ch) / 2) : R.y + (R.h - ch) / 2;
      const card = (k, x, y, label, s, now) => {
        const c = box(C, '', x, y, cw, ch, now ? 'background:var(--a)' : 'border:var(--bw) solid var(--line);background:var(--panel)'); c.dataset.layer = 1; C.enter(c, k, { dir: P ? 'd' : (k ? 'r' : 'l'), dist: 120 });
        const l = txt(C, 'm', label, 24, x + 36 * u, y + 30 * u, cw - 72 * u, { min: 12 }); if (now) l.style.color = 'var(--ona)'; C.enter(l, k + 1, { mode: 'rise', dist: 10 });
        const v = txt(C, 'n', s, 230, x + 36 * u, y + ch * .52, cw - 72 * u, { mid: true, min: 30 }); v.style.color = now ? 'var(--ona)' : 'var(--mute)'; C.num(v, s, C.base + .2 + k * .4, 1);
        if (!now) { const m = v.__m; const st = box(C, '', x + 30 * u, y + ch * .52 + 4 * u, m.w + 12 * u, 9 * u, 'background:var(--neg)'); grow(C, st, C.base + .9, .4, '0 50%'); }
      };
      if (has) { card(0, x0, y0, 'Was', old, false); card(1, P ? x0 : x0 + cw + gap, P ? y0 + ch + gap : y0, lab || 'Now', val, true); const t = txt(C, 'tag', dtxt, 40, R.x + R.w - 28 * u, P ? y0 + ch + gap + 52 * u : y0 + 52 * u, 220 * u, { anchor: 'r', mid: true }); t.style.background = good ? 'var(--ink)' : 'var(--neg)'; t.style.color = good ? 'var(--bg)' : '#fff'; C.enter(t, 3, { at: C.base + 1 }); }
      else card(1, x0, y0, lab || 'Price', val, true);
    } else if (V === 1) { // two bars on one scale, the saving below
      const mx = Math.max(nv, has ? ov : nv), rows = has ? [['Was', old, ov, 0], [lab || 'Now', val, nv, 1]] : [[lab || 'Price', val, nv, 1]], bh = (P ? 120 : 130) * u, gap = 28 * u, labW = 0;
      const dh = has ? (P ? 330 : 300) * u : 0, tot = rows.length * bh + (rows.length - 1) * gap + 56 * u * rows.length + dh, y0 = R.y + Math.max(0, (R.h - tot) / 2);
      rows.forEach(([l, s, v, now], i) => {
        const y = y0 + i * (bh + gap + 56 * u), w = R.w * clamp01(v / mx);
        const lt = txt(C, 'm', l, 24, R.x, y, R.w, { min: 12 }); C.enter(lt, i, { mode: 'rise', dist: 10 });
        const by = y + 44 * u, b = box(C, now ? 'bgA' : '', R.x, by, Math.max(w, 4), bh, now ? '' : 'background:' + DIM); grow(C, b, C.base + i * .4, 1.1);
        const fs = bh * .7, tw = C.measure('n', s, fs).w, inside = w > tw + 50 * u, vx = inside ? R.x + w - 24 * u - tw : R.x + w + 24 * u;
        const big = txt(C, 'n', s, fs / u, vx, by + bh / 2, R.x + R.w - vx, { mid: true, min: 24 }); big.style.color = inside ? (now ? 'var(--ona)' : 'var(--ink)') : (now ? 'var(--a)' : 'var(--ink)'); C.num(big, s, C.base + .2 + i * .4, 1);
        if (!now) { const m = big.__m, st = box(C, '', parseFloat(big.style.left) - 6 * u, by + bh / 2, m.w + 12 * u, 8 * u, 'background:var(--neg)'); grow(C, st, C.base + 1, .4); }
      });
      if (has) { const y = y0 + rows.length * (bh + gap + 56 * u) - gap, big = txt(C, 'n', dtxt, P ? 200 : 210, R.x, y + 20 * u, R.w * .6, { min: 40 }); big.style.color = good ? 'var(--a)' : 'var(--neg)'; C.num(big, dtxt, C.base + 1, 1.1);
        const w = txt(C, 'm', good ? 'cheaper than before' : 'more than before', 26, R.x + big.__m.w + 28 * u, y + 20 * u + big.__m.h * .55, R.w - big.__m.w - 28 * u, { min: 12 }); C.enter(w, 4, { at: C.base + 1.3 }); }
    } else { // the saving as the headline
      if (!has) { const big = txt(C, 'n acc', val, P ? 300 : 380, R.x + R.w / 2, R.y + R.h / 2, R.w, { anchor: 'c', mid: true, min: 40 }); C.num(big, val, C.base, 1.2); if (lab) { const l = txt(C, 'm', lab, 28, R.x + R.w / 2, R.y + R.h / 2 + big.__m.h * .55, R.w, { anchor: 'c', min: 12 }); C.enter(l, 2); } return; }
      const hs = P ? 330 : 430, hero = txt(C, 'n', dtxt, hs, R.x, R.y + R.h * (P ? .08 : .04), R.w, { min: 60 }); hero.style.color = good ? 'var(--a)' : 'var(--neg)'; C.num(hero, dtxt, C.base, 1.2);
      const ry = R.y + R.h * (P ? .08 : .04) + hero.__m.h + 24 * u, fs = P ? 70 : 90;
      const o = txt(C, 'n', old, fs, R.x, ry, R.w * (P ? .42 : .3), { min: 20 }); o.style.color = 'var(--mute)'; C.enter(o, 2, { at: C.base + .6 }); const om = o.__m;
      const st = box(C, '', R.x - 6 * u, ry + om.h * .52, om.w + 12 * u, 7 * u, 'background:var(--neg)'); grow(C, st, C.base + 1.1, .4);
      const ax = R.x + om.w + 40 * u, sv = C.svg(C.stage, 0, 0, C.W, C.H), ay = ry + om.h * .5, ap = C.sv(sv, 'path', { d: `M${ax} ${ay}H${ax + 70 * u}M${ax + 46 * u} ${ay - 22 * u}L${ax + 72 * u} ${ay}L${ax + 46 * u} ${ay + 22 * u}`, fill: 'none', stroke: 'var(--a)', 'stroke-width': 7 * u }); C.draw(ap, C.base + 1, .5, 'out');
      const nx = ax + 120 * u, nn = txt(C, 'n', val, fs * 1.25, nx, ry - 8 * u, R.x + R.w - nx, { min: 20 }); C.num(nn, val, C.base + 1.1, 1, { from: ov });
      if (lab) { const l = txt(C, 'm', lab, 26, R.x, ry + om.h + 30 * u, R.w, { min: 12 }); C.enter(l, 4, { at: C.base + 1.4 }); }
    }
  }
  T.price_compare = three(priceCompare);

  /* --------------------------------------------------------- stat counter */
  function statCounter(C, d, V) {
    const u = C.u, val = S(d.value), lab = S(d.label), ctx = S(d.context), P = C.portrait, b = C.box; if (!val) return;
    const m = NUMRE2.exec(val.trim());
    if (V === 0 && m) { // odometer tiles
      const pre = m[1], numS = m[2], suf = m[3].trim(), raw = numS.replace(/,/g, ''), target = parseFloat(raw), dec = raw.includes('.') ? raw.split('.')[1].length : 0, comma = numS.includes(',');
      const chars = (pre + numS).split(''), fac = chars.map(ch => /\d/.test(ch) ? 1 : ch === ',' || ch === '.' ? .34 : .8), units = fac.reduce((a, c) => a + c, 0);
      const sufW = suf && !P ? b.w * .26 : 0, avail = b.w - sufW - (suf && !P ? 30 * u : 0), tw = Math.min(300 * u, avail / (units + chars.length * .08)), th = tw * 1.5, gap = tw * .08;
      const ctxH = ctx ? 130 * u : 0, labH = lab ? 50 * u : 0, sufH = suf && P ? 110 * u : 0, tot = labH + th + sufH + (ctx ? 36 * u + ctxH : 0), y0 = b.y + (b.h - tot) / 2, ty = y0 + labH, rowW = units * tw + (chars.length - 1) * gap;
      if (lab) { const k = txt(C, 'm acc', lab, 30, b.x, y0, b.w, { min: 12 }); C.enter(k, 0, { dir: 'd', dist: 20 }); }
      let x = b.x; const tiles = [];
      chars.forEach((ch, i) => {
        const w = fac[i] * tw, isD = /\d/.test(ch), t = box(C, '', x, ty, w, th, isD ? 'background:var(--panel);border:var(--bw) solid var(--line);display:flex;align-items:center;justify-content:center' : 'display:flex;align-items:center;justify-content:center'), fs = th * .66;
        t.className = 'n'; t.style.fontSize = fs + 'px'; t.style.color = 'var(--a)'; t.dataset.layer = 1; t.textContent = ch; C.enter(t, i * .4, { dir: 'u', dist: 40 });
        if (isD) { const ln = box(C, '', x, ty + th / 2 - 1.5 * u, w, 3 * u, 'background:var(--bg)'); ln.dataset.layer = 1; C.enter(ln, i * .4, { mode: 'rise', dist: 0 }); }
        tiles.push({ t, ch, i }); x += w + gap;
      });
      const fmt = v => { let s = v.toFixed(dec); if (comma) { const [a, c] = s.split('.'); s = a.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (c ? '.' + c : ''); } return s; }, nn = numS.length, pl = pre.length;
      C.run(C.base, 1.5, (p, t) => {
        if (C.pers.count === 'tick') p = Math.floor(p * 9) / 9;
        const s = p >= 1 ? numS : fmt(target * p), pad = (' '.repeat(nn) + s).slice(-nn);
        tiles.forEach(o => { if (o.i >= pl) o.t.textContent = pad[o.i - pl] === ' ' ? '' : pad[o.i - pl]; });
      }, 'out5');
      if (suf) { const sz = Math.min(110, tw / u * .62), s = txt(C, 'h', suf, sz, P ? b.x : b.x + rowW + 30 * u, P ? ty + th + 20 * u : ty + th / 2, P ? b.w : b.x + b.w - (b.x + rowW + 30 * u), { mid: !P, min: 16 }); s.style.color = 'var(--ink)'; C.enter(s, 6, { at: C.base + .6, dir: 'l', dist: 40 }); }
      if (ctx) { const c = wrap(C, 'b', ctx, 36, b.x, ty + th + sufH + 36 * u, b.w * (P ? 1 : .8), ctxH, { min: 16 }); c.style.color = 'var(--mute)'; C.enter(c, 8, { at: C.base + .8, dir: 'u', dist: 20 }); }
    } else if (V === 1) { // tape above and below, giant number between
      const bh = 76 * u, sz = P ? 250 : 380, c0 = b.y + b.h / 2, unitS = [lab, val].filter(Boolean).join('   /   ').toUpperCase() + '   /   ', uw = C.measure('m', unitS, 28 * u).w || 400;
      const tape = (y, dir) => {
        const cont = box(C, 'bgA', 0, y, C.W, bh, 'clip-path:inset(0)'); cont.dataset.bleed = 1; cont.dataset.layer = 1;
        const inner = C.el('div', 'm', cont, unitS.repeat(Math.ceil(C.W * 2 / uw) + 2)); inner.style.cssText += `;position:absolute;left:0;top:${(bh - 34 * u) / 2}px;font-size:${28 * u}px;white-space:nowrap;color:var(--ona);font-weight:800;line-height:1.2`; inner.dataset.layer = 1;
        C.amb(t => { const o = (t * 90 * u) % uw; inner.style.transform = `translateX(${dir < 0 ? -o : o - uw}px)`; });
        C.enter(cont, 0, { dir: dir < 0 ? 'l' : 'r', dist: 200, mode: 'rise' });
      };
      tape(b.y, -1); tape(b.y + b.h - bh, 1);
      const big = txt(C, 'n', val, sz, b.x + b.w / 2, c0 - (ctx ? 50 : 0) * u, b.w, { anchor: 'c', mid: true, min: 50 }); C.num(big, val, C.base, 1.2);
      if (ctx) { const c = wrap(C, 'b', ctx, 34, b.x + b.w * (P ? 0 : .15), c0 + big.__m.h / 2 - 20 * u, b.w * (P ? 1 : .7), Math.max(60 * u, b.y + b.h - bh - 20 * u - (c0 + big.__m.h / 2)), { min: 16, align: 'center' }); c.style.textAlign = 'center'; C.enter(c, 4, { at: C.base + .8 }); }
    } else { // number over a ruler that fills as it counts
      const sz = P ? 260 : 340, big = txt(C, 'n acc', val, sz, b.x, b.y + b.h / 2 - (P ? 300 : 260) * u, b.w, { min: 50 }), bm = big.__m; C.num(big, val, C.base, 1.4);
      if (lab) { const k = txt(C, 'm acc', lab, 30, b.x + 4 * u, parseFloat(big.style.top) - 48 * u, b.w, { min: 12 }); C.enter(k, 0, { dir: 'd', dist: 20 }); }
      const ry = parseFloat(big.style.top) + bm.h + 50 * u, N = 60, tks = [];
      for (let i = 0; i <= N; i++) { const major = i % 5 === 0, x = b.x + (b.w - 3 * u) * i / N, t = box(C, '', x, ry + (major ? 0 : 14 * u), 3 * u, (major ? 56 : 30) * u, 'background:var(--line)'); tks.push(t); }
      C.run(C.base, 1.4, p => tks.forEach((t, i) => { t.style.background = i / N <= p + 1e-9 && p > 0 ? 'var(--a)' : 'var(--line)'; }), 'out5');
      const l0 = txt(C, 'm', '0', 18, b.x, ry + 68 * u, 100 * u); const l1 = txt(C, 'm', m ? m[2] : val, 18, b.x + b.w, ry + 68 * u, 300 * u, { anchor: 'r' }); C.enter(l0, 2, { mode: 'rise', dist: 8 }); C.enter(l1, 3, { mode: 'rise', dist: 8 });
      if (ctx) { const c = wrap(C, 'b', ctx, 36, b.x, ry + 120 * u, b.w * (P ? 1 : .75), 140 * u, { min: 16 }); c.style.color = 'var(--ink)'; C.enter(c, 4, { at: C.base + .6, dir: 'u', dist: 20 }); }
    }
    if (V === 0 && !m) { const big = txt(C, 'n acc', val, P ? 240 : 320, b.x + b.w / 2, b.y + b.h / 2, b.w, { anchor: 'c', mid: true, min: 40 }); C.enter(big, 0); }
  }
  T.stat_counter = three(statCounter);

  /* ------------------------------------------------------------ checklist */
  function checklist(C, d, V) {
    const items = (Array.isArray(d.items) ? d.items : []).map(S).filter(Boolean).slice(0, 7), n = items.length, u = C.u, P = C.portrait; if (!n) return;
    const R = C.head(d.title, d.kicker || 'Checklist');
    if (V === 0) { // ticked boxes in ruled rows
      const rh = Math.min(R.h / n, 124 * u), y0 = R.y + (R.h - rh * n) / 2, sq = Math.min(rh * .56, 64 * u), svg = C.svg(C.stage, 0, 0, C.W, C.H);
      items.forEach((s, i) => {
        const y = y0 + i * rh, by = y + (rh - sq) / 2, bx = box(C, '', R.x, by, sq, sq, 'border:4px solid var(--a);border-radius:var(--r)'); C.tw(bx, { s: [0, 1] }, C.base + i * .16, .3, 'back');
        const p = C.sv(svg, 'path', { d: `M${R.x + sq * .2} ${by + sq * .52}L${R.x + sq * .42} ${by + sq * .74}L${R.x + sq * .82} ${by + sq * .26}`, fill: 'none', stroke: 'var(--a)', 'stroke-width': Math.max(5, sq * .14), 'stroke-linecap': 'square' }); C.draw(p, C.base + i * .16 + .25, .3, 'out');
        const t = wrap(C, 'b', s, 44, R.x + sq + 34 * u, y, R.w - sq - 34 * u, rh, { mid: true, min: 16 }); C.enter(t, i, { dir: 'l', dist: 40 });
        const r = box(C, 'rule', R.x, y + rh - 1, R.w, 2); r.style.transformOrigin = '0 50%'; C.tw(r, { sx: [0, 1] }, C.base + i * .1, .6, 'out');
      });
    } else if (V === 1) { // cards in a grid
      const cols = P || n < 3 ? 1 : 2, rows = Math.ceil(n / cols), gap = 22 * u, cw = (R.w - gap * (cols - 1)) / cols, ch = Math.min((R.h - gap * (rows - 1)) / rows, 200 * u), y0 = R.y + (R.h - ch * rows - gap * (rows - 1)) / 2;
      items.forEach((s, i) => {
        const x = R.x + (i % cols) * (cw + gap), y = y0 + Math.floor(i / cols) * (ch + gap), c = box(C, 'panel', x, y, cw, ch, ''); c.dataset.layer = 1; C.enter(c, i, { dir: 'u', dist: 50 });
        box(C, 'bgA', x, y, 10 * u, ch).dataset.layer = 1;
        const t = wrap(C, 'b', s, 40, x + 38 * u, y + 14 * u, cw - 64 * u, ch - 28 * u, { mid: true, min: 16 }); C.enter(t, i, { at: C.base + .15, mode: 'rise', dist: 14 });
      });
    } else { // chips that flow and wrap
      let fs = P ? 56 : 76, ph, gx = 18 * u, rowH, rowsUsed, pos;
      for (let tries = 0; tries < 14; tries++) { // shrink until every row fits the free height
        ph = Math.max(14, fs * .4) * u; rowH = fs * u * 1.25 + ph * 2 + 16 * u; let x = R.x, y = R.y; rowsUsed = 1; pos = [];
        items.forEach(s => { const f = C.fitSize('b', s, fs * u, R.w - ph * 2, 0, 14 * u), w = Math.min(R.w, C.measure('b', s, f.size).w + ph * 2 + 4); if (x + w > R.x + R.w + 1 && x > R.x) { x = R.x; y += rowH; rowsUsed++; } pos.push([x, y, w, f.size]); x += w + gx; });
        if (rowsUsed * rowH <= R.h || fs < 26) break; fs *= .86;
      }
      const off = Math.max(0, (R.h - rowsUsed * rowH) / 2);
      items.forEach((s, i) => { const [x, y, w, fz] = pos[i], hot = i % 3 === 0, c = box(C, '', x, y + off, w, rowH - 16 * u, hot ? 'background:var(--a)' : 'border:var(--bw) solid var(--ink);background:var(--panel)'); c.dataset.layer = 1; C.enter(c, i, { dir: 'u', dist: 40 });
        const t = txt(C, 'b', s, fz / u, x + w / 2, y + off + (rowH - 16 * u) / 2, w - ph, { anchor: 'c', mid: true, min: 14 }); t.style.color = hot ? 'var(--ona)' : 'var(--ink)'; C.enter(t, i, { at: C.base + .1, mode: 'rise', dist: 10 }); });
    }
  }
  T.list_checklist = three(checklist);

  /* ----------------------------------------------------- vertical timeline */
  function timelineV(C, d, V) {
    const ev = (d.events || []).map(e => ({ when: S(e.when), what: S(e.what || e.label) })).filter(e => e.what).slice(0, 6), n = ev.length, u = C.u, P = C.portrait; if (!n) return;
    const R = C.head(d.title, d.kicker || 'Timeline'), rh = Math.min(R.h / n, (V === 2 ? 150 : 160) * u), y0 = R.y + (R.h - rh * n) / 2, svg = C.svg(C.stage, 0, 0, C.W, C.H);
    if (V === 0) { // alternating either side of a spine (one side on portrait)
      const sx = P ? R.x + 30 * u : R.x + R.w / 2, cw = P ? R.w - 90 * u : R.w / 2 - 60 * u;
      const sp = box(C, 'bgL', sx - 2 * u, y0, 4 * u, rh * n); sp.style.transformOrigin = '50% 0'; C.tw(sp, { sy: [0, 1] }, C.base, 1.2, 'io');
      ev.forEach((e, i) => {
        const y = y0 + i * rh, left = !P && i % 2 === 0, cx = left ? R.x : sx + 60 * u + (P ? 0 : 0), px = P ? sx + 56 * u : cx, w = cw;
        box(C, 'bgA', sx - 11 * u, y + rh / 2 - 11 * u, 22 * u, 22 * u, 'border-radius:50%').dataset.layer = 1;
        const wh = txt(C, 'm acc', e.when, 26, left ? px + w : px, y + 4 * u, w, { anchor: left ? 'r' : 'l', min: 11 });
        const wt = wrap(C, 'b', e.what, 46, px, y + 40 * u, w, rh - 44 * u, { min: 14, align: left ? 'right' : 'left' }); wt.style.textAlign = left ? 'right' : 'left';
        C.enter(wh, i, { at: C.base + .2, dir: left ? 'r' : 'l', dist: 40 }); C.enter(wt, i, { at: C.base + .3, dir: left ? 'r' : 'l', dist: 40 });
      });
    } else if (V === 1) { // dates in a column, spine fills as it goes
      const dw = Math.min(R.w * (P ? .3 : .24), 330 * u), sx = R.x + dw + 36 * u, tx = sx + 40 * u;
      box(C, 'bgL', sx - 2 * u, y0 + rh / 2, 4 * u, rh * (n - 1));
      const fill = box(C, 'bgA', sx - 3 * u, y0 + rh / 2, 6 * u, rh * (n - 1)); fill.style.transformOrigin = '50% 0'; C.tw(fill, { sy: [0, 1] }, C.base, 1.2 + n * .12, 'lin');
      ev.forEach((e, i) => {
        const y = y0 + i * rh, wh = txt(C, 'h', e.when, 56, R.x + dw, y + rh / 2, dw, { anchor: 'r', mid: true, min: 14 }); wh.style.color = 'var(--a)';
        const dot = box(C, 'bgA', sx - 12 * u, y + rh / 2 - 12 * u, 24 * u, 24 * u, 'border-radius:50%'); C.tw(dot, { s: [0, 1] }, C.base + (i / Math.max(n - 1, 1)) * (1.2 + n * .12) - .1, .3, 'back');
        const wt = wrap(C, 'b', e.what, 50, tx, y, R.x + R.w - tx, rh, { mid: true, min: 14 });
        C.enter(wh, i, { at: C.base + .1, dir: 'r', dist: 30 }); C.enter(wt, i, { at: C.base + .2, dir: 'l', dist: 40 });
      });
    } else { // cascade of cards stepping down and across
      const cw = R.w * (P ? .74 : .5), step = n > 1 ? (R.w - cw) / (n - 1) : 0, ch = Math.min(rh - 14 * u, 140 * u);
      ev.forEach((e, i) => {
        const x = R.x + i * step, y = y0 + i * rh + (rh - ch) / 2, c = box(C, 'panel', x, y, cw, ch, ''); c.dataset.layer = 1; C.enter(c, i, { dir: 'l', dist: 80 });
        box(C, 'bgA', x, y, 8 * u, ch).dataset.layer = 1;
        const wh = txt(C, 'm acc', e.when, 24, x + 30 * u, y + 12 * u, cw - 50 * u, { min: 10 }), wt = wrap(C, 'b', e.what, 40, x + 30 * u, y + 44 * u, cw - 50 * u, ch - 50 * u, { min: 13 });
        C.enter(wh, i, { at: C.base + .15, mode: 'rise', dist: 10 }); C.enter(wt, i, { at: C.base + .25, mode: 'rise', dist: 10 });
        if (i < n - 1) { const nx = R.x + (i + 1) * step; const p = C.sv(svg, 'path', { d: `M${x + 22 * u} ${y + ch}V${y + rh - ((rh - ch) / 2) * 0 + (rh - ch) / 2}H${nx}`, fill: 'none', stroke: 'var(--a)', 'stroke-width': 3 * u }); C.draw(p, C.base + .3 + i * .15, .4, 'out'); }
      });
    }
  }
  T.timeline_vertical = three(timelineV);
})();

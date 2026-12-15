/* Charts: versus, ranking, bars, line, share, gauge, score, sizes. Every scale comes from niceScale(),
   so an axis maximum is never smaller than the data. */
(function () {
  const S = x => String(x == null ? '' : x);
  const LOWER = /price|cost|weight|heav|thick|latency|lag|time to|noise|gap|bezel|power draw|wait|fee|charge time|boot|delay/i;
  const DIM = 'color-mix(in srgb,var(--ink) 24%,var(--bg))';
  const pct = (a, b) => { const hi = Math.max(a, b), lo = Math.min(a, b); return lo > 0 ? Math.round((hi - lo) / lo * 100) : 0; };
  const rowBox = (C, R, n, maxH) => { const rh = Math.min(R.h / n, maxH * C.u); return { rh, y0: R.y + (R.h - rh * n) / 2 }; };
  const valEl = (C, parent, str, size, t0, cls, maxW) => { const e = C.txt(parent, 'n ' + (cls || ''), str, { size, maxW: maxW || 400, min: 14 }); C.num(e, str, t0, .9); return e; };

  /* ------------------------------------------------------------- versus */
  function vsData(d) {
    const names = (d.names && d.names.length >= 2 ? d.names : ['A', 'B']).map(S);
    const items = (d.items || []).map(i => { const a = parseNum(i.a), b = parseNum(i.b); const dir = i.better === 'lower' || i.better === 'higher' ? i.better : (LOWER.test(S(i.label)) ? 'lower' : 'higher'); const win = a === b ? -1 : ((dir === 'lower') === (a < b) ? 0 : 1); return { label: S(i.label), a, b, sa: S(i.a), sb: S(i.b), unit: S(i.unit), win, sc: niceScale([a, b], 4) }; }).filter(i => isFinite(i.a) && isFinite(i.b));
    return { names, items };
  }
  function versus(C, d, V) {
    const { names, items } = vsData(d), u = C.u, R = C.head(d.title, d.kicker || 'Head to head'), n = items.length; if (!n) return;
    const { rh, y0 } = rowBox(C, R, n, C.portrait ? 230 : 190);
    const labW = V === 1 || C.portrait ? 0 : R.w * .24, delW = C.portrait ? 0 : R.w * .13, barX = R.x + labW, barW = R.w - labW - delW - (V === 2 ? 0 : 200 * u);
    items.forEach((it, i) => {
      const y = y0 + i * rh, bh = Math.min(rh * (V === 1 ? .26 : .3), 54 * u), row = C.abs('', C.stage, R.x, y, R.w, rh); row.dataset.row = i;
      const lab = C.txt(row, 'b', it.label, { size: 30, maxW: (labW || R.w) - 10 * u, min: 14 }); lab.style.cssText += `;position:absolute;left:0;top:${V === 1 || C.portrait ? 0 : rh / 2 - 18 * u}px;font-weight:600`; C.enter(lab, i, { dir: 'l', dist: 40 });
      [it.a, it.b].forEach((v, k) => {
        const lead = it.win === k, tiedWin = it.win === -1, by = (V === 1 || C.portrait ? 40 * u : rh / 2 - bh - 3 * u) + k * (bh + 6 * u);
        const full = V === 2 ? (R.w - labW - delW - 400 * u) / 2 : barW, ratio = Math.max(0, v) / it.sc.max; C.check('versus bar', v, it.sc.max);
        const bar = C.abs('', row, V === 2 ? barX - R.x + barW / 2 - (k === 0 ? full * ratio : 0) : barX - R.x, by, full * ratio, bh);
        bar.style.background = lead || tiedWin ? 'var(--a)' : DIM; bar.style.borderRadius = 'var(--r)';
        if (V === 1) { bar.style.background = lead ? 'var(--a)' : 'transparent'; bar.style.border = `2px solid ${lead ? 'var(--a)' : 'var(--mute)'}`; }
        bar.style.transformOrigin = V === 2 && k === 0 ? '100% 50%' : '0 50%'; C.tw(bar, { sx: [0, 1] }, C.base + .2 + i * C.pers.gap + k * .08, 1, C.pers.mode === 'snap' ? 'step9' : 'out5');
        const str = k ? it.sb : it.sa, vs = C.txt(row, 'n' + (lead ? ' acc' : ''), str, { size: Math.min(bh * .9 / u, 44), maxW: 280 * u, min: 14 });
        vs.style.cssText += `;position:absolute;top:${by + bh / 2 - parseFloat(vs.style.fontSize) * .5}px;${V === 2 ? (k === 0 ? `right:${R.w - (barX - R.x + barW / 2 - full * ratio) + 12 * u}px` : `left:${barX - R.x + barW / 2 + full * ratio + 12 * u}px`) : `left:${barX - R.x + full * ratio + 12 * u}px`}`;
        vs.style.color = lead ? 'var(--a)' : 'var(--mute)'; C.num(vs, str, C.base + .3 + i * C.pers.gap, 1);
      });
      if (delW && it.win >= 0) { const dl = C.txt(row, 'n acc', ((it.win === 0 || it.win === 1 ? (LOWER.test(it.label) || (d.items[i] && d.items[i].better === 'lower') ? '-' : '+') : '') + (pct(it.a, it.b) > 999 ? '>999' : pct(it.a, it.b)) + '%').replace(/^[+-]>/, '>'), { size: 44, maxW: delW }); dl.style.cssText += `;position:absolute;right:0;top:${rh / 2 - 24 * u}px`; C.enter(dl, i + 2, { dir: 'r', dist: 30, at: C.base + 1 }); }
    });
    // legend chips at the top right
    const lg = C.abs('row', C.stage, R.x, R.y - 6 * u, R.w, 30 * u); lg.style.cssText += `;gap:${24 * u}px;justify-content:flex-end;align-items:center;font-size:${16 * u}px`; lg.dataset.layer = 1;
    names.slice(0, 2).forEach((nm, k) => { const c = C.el('span', 'm', lg, nm); c.style.color = 'var(--ink)'; const sw = C.el('i', '', lg); sw.style.cssText = `display:inline-block;width:${14 * u}px;height:${14 * u}px;background:${k ? DIM : 'var(--a)'};order:${k * 2 - 1}`; c.style.order = k * 2; });
    C.enter(lg, 0, { dir: 'd', dist: 20 });
  }
  T.versus_bars = { v: [(C, d) => versus(C, d, 0), (C, d) => versus(C, d, 1), (C, d) => versus(C, d, 2)] };

  function versusCols(C, d, V) {
    const { names, items } = vsData(d), u = C.u, R = C.head(d.title, d.kicker || 'Head to head'), n = items.length; if (!n) return;
    const gap = 26 * u, cs = C.cols(n, R.w, gap), axisH = 56 * u, plotH = R.h - axisH - 44 * u, y0 = R.y + 44 * u;
    names.slice(0, 2).forEach((nm, k) => { const c = C.txt(C.stage, 'm', nm, { size: 16, maxW: 190 * u }); c.style.cssText += `;position:absolute;left:${R.x + k * 220 * u + 24 * u}px;top:${R.y}px;color:var(--ink)`; const sw = C.abs('', C.stage, R.x + k * 220 * u, R.y + 2 * u, 14 * u, 14 * u); sw.style.background = k ? DIM : 'var(--a)'; C.enter(c, 0); C.enter(sw, 0); });
    items.forEach((it, i) => {
      const cell = C.abs('', C.stage, R.x + cs[i].x, y0, cs[i].w, plotH + axisH), bw = Math.min(cs[i].w * .36, 120 * u);
      const base = C.abs('rule', cell, 0, plotH, cs[i].w, 2);
      if (V === 1) it.sc.ticks.forEach(t => { const gy = plotH - plotH * .9 * t / it.sc.max; if (t > 0) { const gl = C.abs('rule', cell, 0, gy, cs[i].w, 1); gl.style.opacity = .6; const tl = C.txt(cell, 'm', fmtN(t), { size: 13, maxW: 80 * u }); tl.style.cssText += `;position:absolute;left:0;top:${gy - 15 * u}px`; } });
      [it.a, it.b].forEach((v, k) => {
        const lead = it.win === k || it.win === -1, ratio = Math.max(0, v) / it.sc.max, hgt = plotH * .9 * ratio; C.check('versus col', v, it.sc.max);
        const x = cs[i].w / 2 + (k ? 6 * u : -bw - 6 * u);
        const bar = C.abs('', cell, x, plotH - hgt, bw, hgt); bar.style.background = lead ? 'var(--a)' : DIM; bar.style.transformOrigin = '50% 100%'; bar.style.borderRadius = 'var(--r)';
        if (V === 2 && !lead) { bar.style.background = 'repeating-linear-gradient(135deg,var(--mute) 0 3px,transparent 3px 9px)'; bar.style.border = '2px solid var(--mute)'; }
        C.tw(bar, { sy: [0, 1] }, C.base + .2 + i * C.pers.gap, 1, C.pers.mode === 'snap' ? 'step9' : 'out5');
        const s = k ? it.sb : it.sa, vs = C.txt(cell, 'n' + (lead ? ' acc' : ''), s, { size: 38, maxW: bw * 1.5, min: 12 }); vs.style.cssText += `;position:absolute;left:${x + bw / 2 - vs.offsetWidth / 2}px;top:${plotH - hgt - parseFloat(vs.style.fontSize) * 1.15}px;text-align:center`; C.num(vs, s, C.base + .3 + i * C.pers.gap, 1);
        vs.style.left = x + bw / 2 - C.measure('n', s, parseFloat(vs.style.fontSize)).w / 2 + 'px';
      });
      const lb = C.txt(cell, 'b', it.label, { size: 26, maxW: cs[i].w, align: 'center', min: 13 }); lb.style.cssText += `;position:absolute;left:0;width:${cs[i].w}px;top:${plotH + 14 * u}px;text-align:center;font-weight:600`; C.enter(lb, i, { dir: 'u', dist: 24 });
    });
  }
  T.versus_columns = { v: [(C, d) => versusCols(C, d, 0), (C, d) => versusCols(C, d, 1), (C, d) => versusCols(C, d, 2)] };

  /* ------------------------------------------------------------ ranking */
  function rdata(d) {
    let items = (d.items || []).map(i => ({ name: S(i.name || i.label), v: parseNum(i.value), s: S(i.value) })).filter(i => isFinite(i.v));
    items.sort((a, b) => d.order === 'asc' ? a.v - b.v : b.v - a.v);
    const hi = d.highlight ? items.findIndex(i => i.name.toLowerCase() === S(d.highlight).toLowerCase()) : 0;
    return { items: items.slice(0, 8), hi: Math.max(hi, 0), sc: niceScale(items.map(i => i.v), 4), unit: S(d.unit) };
  }
  function rankBars(C, d, V) {
    const { items, hi, sc, unit } = rdata(d), u = C.u, R = C.head(d.title, d.kicker || 'Ranked'), n = items.length; if (!n) return;
    const { rh, y0 } = rowBox(C, R, n, 110), labW = R.w * (C.portrait ? .34 : .24), valW = 190 * u, barW = R.w - labW - (V === 2 ? 0 : valW);
    items.forEach((it, i) => {
      const y = y0 + i * rh, lead = i === hi, bh = rh * (V === 1 ? .34 : .62), row = C.abs('', C.stage, R.x, y, R.w, rh);
      const lab = C.txt(row, 'b', it.name, { size: 30, maxW: labW - 16 * u, min: 13 }); lab.style.cssText += `;position:absolute;left:0;top:${rh / 2 - parseFloat(lab.style.fontSize) * .62}px;font-weight:${lead ? 800 : 500};color:${lead ? 'var(--ink)' : 'var(--mute)'}`; C.enter(lab, i, { dir: 'l', dist: 40 });
      C.check('rank bar', it.v, sc.max); const w = barW * Math.max(0, it.v) / sc.max;
      const bar = C.abs('', row, labW, rh / 2 - bh / 2, w, bh); bar.style.background = lead ? 'var(--a)' : (V === 1 ? 'var(--ink)' : DIM); bar.style.borderRadius = 'var(--r)'; bar.style.transformOrigin = '0 50%';
      if (V === 1 && !lead) bar.style.opacity = .55;
      C.tw(bar, { sx: [0, 1] }, C.base + .15 + i * C.pers.gap, 1, C.pers.mode === 'snap' ? 'step9' : 'out5');
      const vs = C.txt(row, 'n' + (lead ? ' acc' : ''), it.s + (unit && !/[a-z%]/i.test(it.s.replace(/[\d,.\s$]/g, '')) ? ' ' + unit : ''), { size: Math.min(rh * .55 / u, 46), maxW: V === 2 ? w - 20 * u : valW - 10 * u, min: 12 });
      vs.style.cssText += `;position:absolute;top:${rh / 2 - parseFloat(vs.style.fontSize) * .5}px;${V === 2 ? `left:${labW + 14 * u}px;color:${lead ? 'var(--bg)' : 'var(--ink)'}` : `left:${labW + w + 14 * u}px`}`; C.num(vs, vs.textContent, C.base + .3 + i * C.pers.gap, 1);
    });
  }
  function rankPodium(C, d, V) {
    const { items, hi, sc, unit } = rdata(d), u = C.u, R = C.head(d.title, d.kicker || 'Ranked'); if (items.length < 2) return rankBars(C, d, V);
    const top = items.slice(0, 3), rest = items.slice(3), order = top.length === 3 ? [1, 0, 2] : [1, 0], plotH = R.h * (rest.length && !C.portrait ? .8 : rest.length ? .6 : .88), cw = Math.min(R.w / (rest.length && !C.portrait ? 1.8 : 1) / order.length, 360 * u), x0 = R.x + (C.portrait || !rest.length ? (R.w - cw * order.length) / 2 : 0);
    order.forEach((idx, k) => {
      const it = top[idx], lead = idx === 0, hgt = (plotH - 90 * u) * (V === 1 ? .35 + .65 * Math.max(0, it.v) / sc.max : [.96, .7, .52][idx]), x = x0 + k * cw; C.check('podium', it.v, sc.max);
      const blk = C.abs('', C.stage, x + 6 * u, R.y + plotH - hgt + (R.h - plotH) * .0, cw - 12 * u, hgt); blk.style.background = V === 2 ? 'transparent' : (lead ? 'var(--a)' : DIM); if (V === 2) blk.style.border = `4px solid ${lead ? 'var(--a)' : 'var(--ink)'}`; blk.style.borderRadius = 'var(--r)'; blk.style.transformOrigin = '50% 100%';
      C.tw(blk, { sy: [0, 1] }, C.base + .1 + (2 - idx) * .2, .9, 'out5');
      const vs = C.txt(C.stage, 'n', it.s, { size: lead ? 70 : 52, maxW: cw - 24 * u, min: 14 }); vs.style.cssText += `;position:absolute;left:${x + 6 * u}px;width:${cw - 12 * u}px;text-align:center;top:${R.y + plotH - hgt - parseFloat(vs.style.fontSize) * 1.1}px;color:${lead ? 'var(--a)' : 'var(--ink)'}`; C.num(vs, it.s, C.base + .4 + (2 - idx) * .2, .9);
      const nm = C.txt(C.stage, 'h', it.name, { size: lead ? 34 : 28, maxW: cw - 28 * u, maxH: hgt - 20 * u, min: 12, align: 'center' }); nm.style.cssText += `;position:absolute;left:${x + 14 * u}px;width:${cw - 28 * u}px;text-align:center;top:${R.y + plotH - hgt + 16 * u}px;color:${lead && V !== 2 ? 'var(--bg)' : 'var(--ink)'}`; C.enter(nm, 2 - idx, { dir: 'u', dist: 20, at: C.base + .6 });
    });
    if (rest.length) {
      const rx = C.portrait ? R.x : x0 + cw * order.length + 40 * u, ry = C.portrait ? R.y + plotH + 30 * u : R.y, rw = C.portrait ? R.w : R.x + R.w - rx, rh = Math.min((C.portrait ? R.h - plotH - 30 * u : R.h) / rest.length, 70 * u);
      rest.forEach((it, i) => { const row = C.abs('', C.stage, rx, ry + i * rh, rw, rh); row.style.cssText += `;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line)`; const a = C.txt(row, 'b mute', it.name, { size: 26, maxW: rw * .6, min: 12 }); const b = C.txt(row, 'n', it.s, { size: 30, maxW: rw * .35, min: 12 }); C.enter(row, 3 + i, { dir: 'r', dist: 40 }); });
    }
  }
  T.rank_bars = { v: [(C, d) => rankBars(C, d, 0), (C, d) => rankBars(C, d, 1), (C, d) => rankBars(C, d, 2)] };
  T.rank_podium = { v: [(C, d) => rankPodium(C, d, 0), (C, d) => rankPodium(C, d, 1), (C, d) => rankPodium(C, d, 2)] };

  /* ---------------------------------------------------------- bar chart */
  function pdata(d) { const pts = (d.points || []).map(p => ({ label: S(p.label), v: parseNum(p.value), s: S(p.value) })).filter(p => isFinite(p.v)); return { pts, sc: niceScale(pts.map(p => p.v), 5), unit: S(d.unit) }; }
  function barsCols(C, d, V) {
    const { pts, sc, unit } = pdata(d), u = C.u, R = C.head(d.title, d.kicker || (unit ? unit : 'Chart')), n = pts.length; if (!n) return;
    const axW = 90 * u, plotX = R.x + axW, plotW = R.w - axW, plotY = R.y + 20 * u, plotH = R.h - 80 * u, cw = plotW / n, bw = Math.min(cw * .6, 170 * u), maxI = pts.findIndex(p => p.v === Math.max(...pts.map(q => q.v)));
    sc.ticks.forEach((t, i) => {
      const y = plotY + plotH * (1 - (t - sc.min) / (sc.max - sc.min)), ln = C.abs('rule', C.stage, plotX, y, plotW, V === 1 ? 2 : 1); ln.style.opacity = V === 2 ? .5 : 1; if (V === 2) { ln.className = ''; ln.style.borderTop = '2px dashed var(--line)'; ln.style.height = 0; }
      const tl = C.txt(C.stage, 'm', fmtN(t), { size: 16, maxW: axW - 12 * u }); tl.style.cssText += `;position:absolute;left:${R.x}px;width:${axW - 12 * u}px;text-align:right;top:${y - 9 * u}px`; C.tw(ln, { sx: [0, 1] }, C.base + i * .05, .6, 'out'); ln.style.transformOrigin = '0 50%'; C.enter(tl, i * .5, { dir: 'n', mode: 'rise', dur: .5 });
    });
    pts.forEach((p, i) => {
      C.check('bar', p.v, sc.max); const zy = plotY + plotH * (1 - (0 - sc.min) / (sc.max - sc.min)), vy = plotY + plotH * (1 - (p.v - sc.min) / (sc.max - sc.min)), hgt = Math.abs(zy - vy), top = Math.min(zy, vy), neg = p.v < 0, x = plotX + i * cw + (cw - bw) / 2, lead = i === maxI;
      const bar = C.abs('', C.stage, x, top, bw, hgt); bar.style.background = V === 1 ? (lead ? 'var(--a)' : 'transparent') : (lead ? 'var(--a)' : DIM); if (V === 1) bar.style.border = `3px solid ${lead ? 'var(--a)' : 'var(--ink)'}`; bar.style.borderRadius = 'var(--r)'; bar.style.transformOrigin = neg ? '50% 0' : '50% 100%';
      C.tw(bar, { sy: [0, 1] }, C.base + .3 + i * C.pers.gap, .9, C.pers.mode === 'snap' ? 'step8' : 'out5');
      const vs = C.txt(C.stage, 'n', p.s, { size: 36, maxW: cw - 8 * u, min: 12 }); const wv = C.measure('n', p.s, parseFloat(vs.style.fontSize)).w; vs.style.cssText += `;position:absolute;left:${x + bw / 2 - wv / 2}px;top:${neg ? top + hgt + 6 * u : top - parseFloat(vs.style.fontSize) * 1.15}px;color:${lead ? 'var(--a)' : 'var(--ink)'}`; C.num(vs, p.s, C.base + .4 + i * C.pers.gap, .9);
      const lb = C.txt(C.stage, 'm', p.label, { size: 17, maxW: cw - 6 * u, min: 9, align: 'center' }); lb.style.cssText += `;position:absolute;left:${plotX + i * cw}px;width:${cw}px;text-align:center;top:${plotY + plotH + 14 * u}px;color:var(--ink)`; C.enter(lb, i, { dir: 'u', dist: 16 });
    });
  }
  function barsLolli(C, d, V) {
    const { pts, sc } = pdata(d), u = C.u, R = C.head(d.title, d.kicker || 'Chart'), n = pts.length; if (!n) return;
    const { rh, y0 } = rowBox(C, R, n, 100), labW = R.w * (C.portrait ? .3 : .2), valW = 160 * u, trackW = R.w - labW - valW, maxI = pts.findIndex(p => p.v === Math.max(...pts.map(q => q.v)));
    sc.ticks.forEach((t, i) => { const x = R.x + labW + trackW * (t - sc.min) / (sc.max - sc.min), ln = C.abs('rule', C.stage, x, y0 - 6 * u, 1, rh * n + 12 * u); C.enter(ln, i * .3, { mode: 'rise', dir: 'n' }); const tl = C.txt(C.stage, 'm', fmtN(t), { size: 14, maxW: 120 * u }); tl.style.cssText += `;position:absolute;left:${x - 20 * u}px;top:${y0 + rh * n + 10 * u}px`; });
    pts.forEach((p, i) => {
      C.check('lollipop', p.v, sc.max); const y = y0 + i * rh, zx = trackW * (0 - sc.min) / (sc.max - sc.min), ex = trackW * (p.v - sc.min) / (sc.max - sc.min), w = Math.abs(ex - zx), lead = i === maxI, th = V === 1 ? rh * .5 : 6 * u, dot = Math.min(rh * .5, 40 * u);
      const lab = C.txt(C.stage, 'b', p.label, { size: 28, maxW: labW - 14 * u, min: 12 }); lab.style.cssText += `;position:absolute;left:${R.x}px;top:${y + rh / 2 - parseFloat(lab.style.fontSize) * .62}px`; C.enter(lab, i, { dir: 'l', dist: 30 });
      const st = C.abs('', C.stage, R.x + labW + Math.min(zx, ex), y + rh / 2 - th / 2, w, th); st.style.background = lead ? 'var(--a)' : DIM; st.style.transformOrigin = p.v < 0 ? '100% 50%' : '0 50%'; C.tw(st, { sx: [0, 1] }, C.base + .2 + i * C.pers.gap, .9, 'out5');
      const dt = C.abs('', C.stage, R.x + labW + ex - dot / 2, y + rh / 2 - dot / 2, dot, dot); dt.style.background = lead ? 'var(--a)' : 'var(--ink)'; dt.style.borderRadius = V === 2 ? 'var(--r)' : '50%'; if (V === 2) dt.style.transform = 'rotate(45deg)'; C.tw(dt, { s: [0, 1] }, C.base + .9 + i * C.pers.gap, .4, 'back');
      const vs = C.txt(C.stage, 'n' + (lead ? ' acc' : ''), p.s, { size: 40, maxW: valW - 10 * u, min: 12 }); vs.style.cssText += `;position:absolute;left:${p.v < 0 ? R.x + labW + ex - dot / 2 - 12 * u - C.measure('n', p.s, parseFloat(vs.style.fontSize)).w : R.x + labW + ex + dot / 2 + 12 * u}px;top:${y + rh / 2 - parseFloat(vs.style.fontSize) * .5}px`; C.num(vs, p.s, C.base + .3 + i * C.pers.gap, .9);
    });
  }
  T.bars_columns = { v: [(C, d) => barsCols(C, d, 0), (C, d) => barsCols(C, d, 1), (C, d) => barsCols(C, d, 2)] };
  T.bars_lollipop = { v: [(C, d) => barsLolli(C, d, 0), (C, d) => barsLolli(C, d, 1), (C, d) => barsLolli(C, d, 2)] };

  /* --------------------------------------------------------- line chart */
  function tight(vals) { const mx = Math.max(...vals), mn = Math.min(...vals), sc = niceScale([mx, mn], 4); let lo = sc.min; if (mn > 0) { const step = sc.step; lo = Math.floor(mn / step) * step; if (lo > mn - step * .2) lo -= step; lo = Math.max(lo, 0); } const ticks = []; for (let v = lo; v <= sc.max + sc.step * .001; v += sc.step) ticks.push(+v.toFixed(10)); return { min: lo, max: sc.max, ticks }; }
  function line(C, d, V) {
    const { pts, unit } = pdata(d), u = C.u, R = C.head(d.title, d.kicker || (unit || 'Trend')), n = pts.length; if (n < 2) return;
    const sc = tight(pts.map(p => p.v)), axW = 90 * u, plotX = R.x + axW + 20 * u, plotW = R.w - axW - 50 * u, plotY = R.y + 30 * u, plotH = R.h - 90 * u;
    const X = i => plotX + plotW * i / (n - 1), Y = v => plotY + plotH * (1 - (v - sc.min) / (sc.max - sc.min));
    sc.ticks.forEach((t, i) => { const y = Y(t); C.abs('rule', C.stage, plotX - 10 * u, y, plotW + 20 * u, 1).style.opacity = .7; const tl = C.txt(C.stage, 'm', fmtN(t), { size: 16, maxW: axW }); tl.style.cssText += `;position:absolute;left:${R.x}px;width:${axW}px;text-align:right;top:${y - 9 * u}px`; });
    const svg = C.svg(C.stage, 0, 0, C.W, C.H); svg.style.pointerEvents = 'none';
    pts.forEach(p => C.check('line', p.v, sc.max));
    let dpath = ''; pts.forEach((p, i) => { const x = X(i), y = Y(p.v); if (!i) dpath = `M${x} ${y}`; else if (V === 1) dpath += `L${x} ${Y(pts[i - 1].v)}L${x} ${y}`; else { const px = X(i - 1), py = Y(pts[i - 1].v); dpath += `C${px + (x - px) / 2} ${py} ${px + (x - px) / 2} ${y} ${x} ${y}`; } });
    if (V !== 2) { const area = C.sv(svg, 'path', { d: dpath + `L${X(n - 1)} ${plotY + plotH}L${X(0)} ${plotY + plotH}Z`, fill: 'var(--a)', opacity: 0 }); C.tw(area, { '@opacity': [0, V === 1 ? .35 : .16] }, C.base + 1.1, .7, 'out'); }
    const path = C.sv(svg, 'path', { d: dpath, fill: 'none', stroke: 'var(--a)', 'stroke-width': 6 * u, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }); if (V === 2) path.setAttribute('stroke-dasharray', '1 18'); else C.draw(path, C.base, 1.3, 'io');
    if (V === 2) C.tw(path, { '@stroke-opacity': [0, 1] }, C.base, .6);
    const maxI = pts.findIndex(p => p.v === Math.max(...pts.map(q => q.v)));
    pts.forEach((p, i) => {
      const x = X(i), y = Y(p.v), at = C.base + 1.3 * i / (n - 1), big = i === n - 1 || i === maxI || V === 2;
      const dot = C.abs('', C.stage, x - 9 * u, y - 9 * u, 18 * u, 18 * u); dot.style.background = i === n - 1 ? 'var(--a)' : 'var(--bg)'; dot.style.border = `4px solid var(--a)`; dot.style.borderRadius = '50%'; C.tw(dot, { s: [0, 1] }, at, .3, 'back');
      if (big || n <= 6) { const vs = C.txt(C.stage, 'n' + (i === n - 1 ? ' acc' : ''), p.s, { size: i === n - 1 ? 48 : 34, maxW: plotW / n, min: 12 }); const w = C.measure('n', p.s, parseFloat(vs.style.fontSize)).w; vs.style.cssText += `;position:absolute;left:${Math.min(Math.max(x - w / 2, R.x + axW), R.x + R.w - w)}px;top:${y - parseFloat(vs.style.fontSize) * 1.5 - 8 * u}px`; C.enter(vs, 0, { at: at + .1, mode: 'rise', dist: 14 }); }
      const lb = C.txt(C.stage, 'm', p.label, { size: 16, maxW: plotW / n * 1.1, min: 9 }); const lw = C.measure('m', p.label, parseFloat(lb.style.fontSize)).w; lb.style.cssText += `;position:absolute;left:${Math.min(Math.max(x - lw / 2, R.x), R.x + R.w - lw)}px;top:${plotY + plotH + 18 * u}px;color:var(--ink)`; C.enter(lb, i * .3, { dir: 'u', dist: 14 });
    });
  }
  T.line_trend = { v: [(C, d) => line(C, d, 0), (C, d) => line(C, d, 1), (C, d) => line(C, d, 2)] };

  /* ------------------------------------------------------------- share */
  const PAL = i => ['var(--a)', 'var(--b)', 'var(--c)', 'color-mix(in srgb,var(--a) 55%,var(--bg))', 'color-mix(in srgb,var(--b) 55%,var(--bg))', DIM][i % 6];
  function shdata(d) { let items = (d.items || []).map(i => ({ label: S(i.label || i.name), v: parseNum(i.value), s: S(i.value) })).filter(i => isFinite(i.v) && i.v > 0).slice(0, 6); const tot = items.reduce((a, b) => a + b.v, 0); items.forEach(i => i.p = i.v / tot * 100); return { items, tot }; }
  function share(C, d, V) {
    const { items } = shdata(d), u = C.u, R = C.head(d.title, d.kicker || 'Share'); if (!items.length) return;
    const left = !C.portrait ? 1 : 0;
    if (V === 0) { // donut
      const size = Math.min(C.portrait ? R.w * .78 : R.h, R.w * .5), cx = C.portrait ? R.x + R.w / 2 : R.x + size / 2 + 20 * u, cy = C.portrait ? R.y + size / 2 + 10 * u : R.y + R.h / 2, r = size * .4, sw = size * .17;
      const svg = C.svg(C.stage, 0, 0, C.W, C.H); let a0 = -Math.PI / 2; C.sv(svg, 'circle', { cx, cy, r, fill: 'none', stroke: 'var(--line)', 'stroke-width': sw, opacity: .5 });
      items.forEach((it, i) => { const a1 = a0 + it.p / 100 * Math.PI * 2, path = C.sv(svg, 'path', { d: C.arc(cx, cy, r, a0, a1 - (items.length > 1 ? .012 : .0001)), fill: 'none', stroke: PAL(i), 'stroke-width': sw }); C.draw(path, C.base + i * .2, .8, 'io'); a0 = a1; });
      const big = C.txt(C.stage, 'n acc', Math.round(items[0].p) + '%', { size: 110, maxW: r * 1.6, min: 20 }); const bw = C.measure('n', Math.round(items[0].p) + '%', parseFloat(big.style.fontSize)); big.style.cssText += `;position:absolute;left:${cx - bw.w / 2}px;top:${cy - bw.h / 2}px`; C.num(big, Math.round(items[0].p) + '%', C.base, 1.2);
      legend(C, items, C.portrait ? R.x : cx + size / 2 + 60 * u, C.portrait ? R.y + size + 50 * u : R.y + R.h / 2 - items.length * 38 * u, C.portrait ? R.w : R.x + R.w - (cx + size / 2 + 60 * u), 76 * u);
    } else if (V === 1) { // one stacked bar
      const bh = 120 * u, y = R.y + R.h * .28, bar = C.abs('', C.stage, R.x, y, R.w, bh); bar.style.cssText += ';display:flex;overflow:hidden;border-radius:var(--r)'; let acc = 0;
      items.forEach((it, i) => { const seg = C.el('div', '', bar); seg.style.cssText = `width:${it.p}%;background:${PAL(i)};flex:none;height:100%`; C.tw(seg, { sx: [0, 1] }, C.base + i * .12, .8, 'out5'); seg.style.transformOrigin = '0 50%'; });
      let x = R.x; items.forEach((it, i) => { const w = R.w * it.p / 100; const pcs = C.txt(C.stage, 'n', Math.round(it.p) + '%', { size: 44, maxW: w - 4 * u, min: 10 }); pcs.style.cssText += `;position:absolute;left:${x + 8 * u}px;top:${y + bh / 2 - parseFloat(pcs.style.fontSize) * .5}px;color:var(--ona)`; C.enter(pcs, i, { at: C.base + .8, mode: 'rise', dist: 10 }); x += w; });
      legend(C, items, R.x, y + bh + 50 * u, R.w, 70 * u, true);
    } else { // waffle: 100 squares
      const n = 100, cols = 10, side = Math.min(C.portrait ? R.w : R.h * .96, R.w * .5), cell = side / cols, x0 = C.portrait ? R.x + (R.w - side) / 2 : R.x + 20 * u, y0 = R.y; let k = 0; const owner = []; items.forEach((it, i) => { const c = Math.round(it.p); for (let j = 0; j < c && owner.length < n; j++) owner.push(i); }); while (owner.length < n) owner.push(items.length - 1);
      owner.forEach((o, idx) => { const cx = idx % cols, cy = Math.floor(idx / cols), sq = C.abs('', C.stage, x0 + cx * cell + 2, y0 + cy * cell + 2, cell - 4, cell - 4); sq.style.background = PAL(o); sq.style.borderRadius = 'var(--r)'; C.tw(sq, { s: [0, 1], o: [0, 1] }, C.base + (cy * cols + cx) * .006 + (o) * .05, .3, 'out'); });
      legend(C, items, C.portrait ? R.x : x0 + side + 70 * u, C.portrait ? R.y + side + 40 * u : R.y + R.h / 2 - items.length * 38 * u, C.portrait ? R.w : R.x + R.w - (x0 + side + 70 * u), 76 * u);
    }
  }
  function legend(C, items, x, y, w, rh, wrap) {
    const u = C.u; items.forEach((it, i) => {
      const row = C.abs('', C.stage, x, y + i * Math.min(rh, C.portrait ? 64 * u : rh), w, rh); row.style.cssText += `;display:flex;align-items:center;gap:${16 * u}px`;
      const sw = C.el('i', '', row); sw.style.cssText = `width:${22 * u}px;height:${22 * u}px;background:${PAL(i)};flex:none;border-radius:var(--r)`;
      const l = C.txt(row, 'b', it.label, { size: 32, maxW: w * .55, min: 12 }); const v = C.txt(row, 'n', Math.round(it.p) + '%', { size: 36, maxW: w * .3, min: 12 }); v.style.marginLeft = 'auto'; C.enter(row, i + 2, { dir: 'r', dist: 40, at: C.base + .6 });
    });
  }
  T.share_donut = { v: [(C, d) => share(C, d, 0), (C, d) => share(C, d, 1), (C, d) => share(C, d, 2)] };

  /* ------------------------------------------------------------- gauge */
  function gdata(d) { const max = isFinite(parseNum(d.max)) ? parseNum(d.max) : 100, v = parseNum(d.value); return { v, max: Math.max(max, v, 1e-9), sv: S(d.value), label: S(d.label), unit: S(d.unit), sc: niceScale([Math.max(max, v)], 5) }; }
  function gauge(C, d, V) {
    const g = gdata(d), u = C.u; if (!isFinite(g.v)) return; const full = (!isFinite(parseNum(d.max)) || parseNum(d.max) === 100) ? Math.max(100, g.sc.max) : g.sc.max; const scale = d.max == null && g.v <= 100 ? 100 : full; C.check('gauge', g.v, scale);
    const R = C.head(d.title, d.kicker || g.label), cx = R.x + R.w / 2, size = Math.min(R.w * .9, R.h * (V === 1 ? 1.5 : .98), 760 * u), cy = R.y + R.h / 2 + (V === 1 ? size * .15 : 0), r = size * .4, sw = size * .09, frac = g.v / scale, svg = C.svg(C.stage, 0, 0, C.W, C.H);
    const val = () => { const big = C.txt(C.stage, 'n acc', g.sv, { size: V === 1 ? 120 : 130, maxW: r * 1.5, min: 24 }); const m = C.measure('n', g.sv, parseFloat(big.style.fontSize)); big.style.cssText += `;position:absolute;left:${cx - m.w / 2}px;top:${(V === 1 ? cy + 26 * u : cy - m.h / 2 - 14 * u)}px`; C.num(big, g.sv, C.base, 1.3); return m; };
    if (V === 0) { // full ring
      C.sv(svg, 'circle', { cx, cy, r, fill: 'none', stroke: 'var(--line)', 'stroke-width': sw, opacity: .6 });
      const a = C.sv(svg, 'path', { d: C.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.max(frac, .0005) * Math.PI * 2 - .0001), fill: 'none', stroke: 'var(--a)', 'stroke-width': sw, 'stroke-linecap': 'butt' }); C.draw(a, C.base, 1.4, 'out5');
      for (let i = 0; i < 60; i++) { const an = i / 60 * Math.PI * 2 - Math.PI / 2, r0 = r + sw * .75, r1 = r0 + (i % 5 ? 6 : 14) * u; C.sv(svg, 'line', { x1: cx + r0 * Math.cos(an), y1: cy + r0 * Math.sin(an), x2: cx + r1 * Math.cos(an), y2: cy + r1 * Math.sin(an), stroke: 'var(--mute)', 'stroke-width': 2, opacity: .7 }); }
      const m = val(); if (g.unit || g.label) { const l = C.txt(C.stage, 'm', g.unit || g.label, { size: 24, maxW: r * 1.4 }); const w = C.measure('m', l.textContent, parseFloat(l.style.fontSize)).w; l.style.cssText += `;position:absolute;left:${cx - w / 2}px;top:${cy + m.h * .55}px`; C.enter(l, 2); }
    } else if (V === 1) { // dial
      const a0 = Math.PI, a1 = Math.PI * 2; C.sv(svg, 'path', { d: C.arc(cx, cy, r, a0, a1 - .0001), fill: 'none', stroke: 'var(--line)', 'stroke-width': sw, opacity: .6 });
      const a = C.sv(svg, 'path', { d: C.arc(cx, cy, r, a0, a0 + Math.max(frac, .001) * Math.PI - .0001), fill: 'none', stroke: 'var(--a)', 'stroke-width': sw }); C.draw(a, C.base, 1.4, 'out5');
      const ticks = niceScale([scale], 5).ticks.filter(t => t <= scale + 1e-9); ticks.forEach(t => { const an = Math.PI + t / scale * Math.PI, rr = r + sw * .8; C.sv(svg, 'line', { x1: cx + (r - sw * .6) * Math.cos(an), y1: cy + (r - sw * .6) * Math.sin(an), x2: cx + rr * Math.cos(an), y2: cy + rr * Math.sin(an), stroke: 'var(--ink)', 'stroke-width': 3 }); const tl = C.txt(C.stage, 'm', fmtN(t), { size: 17, maxW: 90 * u }); const tm = C.measure('m', fmtN(t), parseFloat(tl.style.fontSize)), dd = rr + 14 * u + Math.abs(Math.cos(an)) * tm.w / 2 + Math.abs(Math.sin(an)) * tm.h / 2; tl.style.cssText += `;position:absolute;left:${cx + dd * Math.cos(an) - tm.w / 2}px;top:${cy + dd * Math.sin(an) - tm.h / 2}px`; C.enter(tl, 1, { mode: 'rise', dist: 8 }); });
      const needle = C.sv(svg, 'line', { x1: cx, y1: cy, x2: cx + (r - sw * .2), y2: cy, stroke: 'var(--ink)', 'stroke-width': 8 * u, 'stroke-linecap': 'round' }); C.run(C.base, 1.4, p => needle.setAttribute('transform', `rotate(${180 + frac * 180 * p} ${cx} ${cy})`), C.pers.mode === 'snap' ? 'step12' : 'out5'); C.sv(svg, 'circle', { cx, cy, r: 16 * u, fill: 'var(--a)' });
      const vm = val(); if (g.unit) { const l = C.txt(C.stage, 'm', g.unit, { size: 24, maxW: r }); l.style.cssText += `;position:absolute;left:${cx - C.measure('m', g.unit, parseFloat(l.style.fontSize)).w / 2}px;top:${cy + 26 * u + vm.h + 8 * u}px`; C.enter(l, 2); }
    } else { // segmented bar
      const w = R.w, h = 130 * u, y = cy - h / 2 - 40 * u, N = 25; const on = Math.round(frac * N);
      for (let i = 0; i < N; i++) { const seg = C.abs('', C.stage, R.x + i * (w / N), y, w / N - 6 * u, h); seg.style.background = i < on ? (i > N * .85 ? 'var(--b)' : 'var(--a)') : 'var(--line)'; if (i >= on) seg.style.opacity = .6; C.tw(seg, { sy: [0, 1], o: [0, i < on ? 1 : .6] }, C.base + i * .025, .35, 'out'); }
      const big = C.txt(C.stage, 'n acc', g.sv, { size: 150, maxW: R.w * .6, min: 30 }); big.style.cssText += `;position:absolute;left:${R.x}px;top:${y + h + 30 * u}px`; C.num(big, g.sv, C.base, 1.3);
      const l = C.txt(C.stage, 'm', [g.label, g.unit].filter(Boolean).join('  ') + (isFinite(parseNum(d.max)) ? '  of  ' + fmtN(scale) : ''), { size: 24, maxW: R.w * .35 }); l.style.cssText += `;position:absolute;right:${C.W - R.x - R.w}px;top:${y + h + 70 * u}px;text-align:right`; C.enter(l, 2);
    }
  }
  T.gauge_dial = { v: [(C, d) => gauge(C, d, 0), (C, d) => gauge(C, d, 1), (C, d) => gauge(C, d, 2)] };

  /* ------------------------------------------------------------- score */
  function score(C, d, V) {
    const u = C.u, v = parseNum(d.value), max = isFinite(parseNum(d.max)) ? parseNum(d.max) : 10, sv = S(d.value); if (!isFinite(v)) return; C.check('score', v, max);
    const br = (d.breakdown || []).map(b => ({ l: S(b.label), v: parseNum(b.value), s: S(b.value) })).filter(b => isFinite(b.v)).slice(0, 6); br.forEach(b => C.check('score part', b.v, max));
    const R = C.head(d.title, d.kicker || 'Verdict'), left = C.portrait ? R.w : R.w * .46;
    const big = C.txt(C.stage, 'n acc', sv, { size: V === 1 ? 300 : 360, maxW: left * .75, min: 40 }); const m = C.measure('n', sv, parseFloat(big.style.fontSize)); big.style.cssText += `;position:absolute;left:${R.x}px;top:${R.y + (C.portrait ? 0 : (R.h - m.h) / 2 - 40 * u)}px`; if (V === 1) { big.style.background = 'var(--a)'; big.style.color = 'var(--ona)'; big.style.padding = '.04em .14em'; big.style.left = R.x + 'px'; } C.num(big, sv, C.base, 1.2, { count: C.pers.count });
    const of = C.txt(C.stage, 'm', '/ ' + fmtN(max), { size: 40, maxW: 200 * u }); of.style.cssText += `;position:absolute;left:${R.x + m.w + 18 * u + (V === 1 ? parseFloat(big.style.fontSize) * .28 : 0)}px;top:${R.y + (C.portrait ? 0 : (R.h - m.h) / 2 - 40 * u) + m.h * .7}px`; C.enter(of, 3);
    if (V === 2) { const N = Math.round(max), sq = Math.min(54 * u, left / N * .8); for (let i = 0; i < N; i++) { const s = C.abs('', C.stage, R.x + i * (sq + 8 * u), R.y + (C.portrait ? m.h + 40 * u : (R.h + m.h) / 2 - 10 * u), sq, sq); s.style.background = i < Math.round(v / max * N) ? 'var(--a)' : 'transparent'; s.style.border = '3px solid var(--a)'; s.style.borderRadius = 'var(--r)'; C.tw(s, { s: [0, 1] }, C.base + .4 + i * .05, .3, 'back'); } }
    const bx = C.portrait ? R.x : R.x + left + 40 * u, by = C.portrait ? R.y + m.h + 120 * u : R.y, bw = C.portrait ? R.w : R.w - left - 40 * u, rh = Math.min((C.portrait ? R.h - m.h - 120 * u : R.h) / Math.max(br.length, 1), 120 * u), y0 = C.portrait ? by : by + (R.h - rh * br.length) / 2;
    br.forEach((b, i) => { const row = C.abs('', C.stage, bx, y0 + i * rh, bw, rh); const l = C.txt(row, 'b', b.l, { size: 28, maxW: bw * .6, min: 12 }); l.style.cssText += ';position:absolute;left:0;top:0'; const vs = C.txt(row, 'n', b.s, { size: 34, maxW: bw * .3, min: 12 }); vs.style.cssText += `;position:absolute;right:0;top:-4px`; C.num(vs, b.s, C.base + .4 + i * .1, .9); const tr = C.abs('bgL', row, 0, rh * .6, bw, 12 * u); const f = C.abs('bgA', row, 0, rh * .6, bw * b.v / max, 12 * u); f.style.transformOrigin = '0 50%'; C.tw(f, { sx: [0, 1] }, C.base + .4 + i * .1, .9, 'out5'); C.enter(l, i, { dir: 'l', dist: 30 }); });
  }
  T.score_big = { v: [(C, d) => score(C, d, 0), (C, d) => score(C, d, 1), (C, d) => score(C, d, 2)] };

  /* ------------------------------------------------------------- sizes */
  function sizes(C, d, V) {
    const items = (d.items || []).map(i => ({ l: S(i.label), w: parseNum(i.w), h: parseNum(i.h) })).filter(i => i.w > 0 && i.h > 0).slice(0, 4), u = C.u, unit = S(d.unit); if (items.length < 2) return;
    const R = C.head(d.title, d.kicker || 'To scale'), mw = Math.max(...items.map(i => i.w)), mh = Math.max(...items.map(i => i.h));
    const overlay = V !== 1, totalW = overlay ? mw : items.reduce((a, i) => a + i.w, 0) + (items.length - 1) * mw * .12, k = Math.min((R.w * (C.portrait ? .92 : .6)) / totalW, (R.h * (C.portrait && overlay ? .42 : .78)) / mh);
    C.check('sizes w', mw * k, R.w); C.check('sizes h', mh * k, R.h);
    const x0 = overlay ? R.x + (C.portrait ? (R.w - mw * k) / 2 : 40 * u) : R.x + (R.w * (C.portrait ? 1 : .64) - totalW * k) / 2, yb = R.y + R.h * (C.portrait && overlay ? .5 : .86);
    let x = x0; const cols = [ 'var(--a)', 'var(--ink)', 'var(--b)', 'var(--mute)' ];
    items.forEach((it, i) => {
      const w = it.w * k, h = it.h * k, ox = overlay ? x0 + (V === 2 ? (mw * k - w) / 2 : 0) : x, oy = overlay && V === 2 ? yb - (mh * k + h) / 2 : yb - h;
      const b = C.abs('', C.stage, ox, oy, w, h); b.style.border = `${i ? 3 : 4}px solid ${cols[i]}`; b.style.borderRadius = 'var(--r)'; if (!overlay || i === 0) b.style.background = `color-mix(in srgb,${cols[i]} 10%,transparent)`; b.style.transformOrigin = '0 100%'; C.tw(b, { sx: [0, 1], sy: [0, 1] }, C.base + i * .25, .9, 'out5');
      const lx = overlay ? (C.portrait ? R.x : x0 + mw * k + 36 * u) : ox, ly = overlay ? (C.portrait ? yb + 24 * u + i * 80 * u : R.y + 20 * u + i * 96 * u) : yb + 16 * u;
      const lb = C.txt(C.stage, 'h', it.l, { size: 30, maxW: Math.max(w, 260 * u), min: 12 }); lb.style.cssText += `;position:absolute;left:${lx}px;top:${ly}px;color:${cols[i]}`; C.enter(lb, i, { at: C.base + .5, mode: 'rise', dist: 14 });
      const dm = C.txt(C.stage, 'm', `${fmtN(it.w, it.w % 1 ? 1 : 0)} x ${fmtN(it.h, it.h % 1 ? 1 : 0)} ${unit}`, { size: 18, maxW: 360 * u }); dm.style.cssText += `;position:absolute;left:${lx}px;top:${ly + 38 * u}px;color:var(--ink)`; C.enter(dm, i, { at: C.base + .6, mode: 'rise', dist: 10 });
      if (!overlay) x += w + mw * k * .12;
    });
  }
  T.sizes_overlay = { v: [(C, d) => sizes(C, d, 0), (C, d) => sizes(C, d, 1), (C, d) => sizes(C, d, 2)] };
})();

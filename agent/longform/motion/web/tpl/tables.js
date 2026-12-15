/* Tables and spec sheets: table_ruled, table_cards, matrix_ticks, specs_sheet. */
(function () {
  const LOWER = /price|cost|weight|heav|thick|latency|lag|time to|noise|gap|bezel|power draw|wait|fee|charge time|boot|delay/i;
  const unitOf = s => String(s).replace(/[\d.,\-+\s]/g, '').toLowerCase();
  /* winners per row: only numbers with the same unit are compared */
  function judge(cols, rows, better) {
    const nv = cols.length - 1, wins = Array(nv).fill(0), out = [];
    rows.forEach((r, i) => {
      const vals = r.slice(1).map(parseNum), us = r.slice(1).map(unitOf), res = { win: -1, tie: false, delta: '', vals };
      const ok = vals.every(v => isFinite(v)) && nv >= 2 && us.every(x => x === us[0]);
      if (ok) {
        const dir = (better && better[i]) || (LOWER.test(r[0]) ? 'lower' : 'higher');
        if (dir !== 'none') {
          const best = dir === 'lower' ? Math.min(...vals) : Math.max(...vals), idx = vals.map((v, k) => v === best ? k : -1).filter(k => k >= 0);
          if (idx.length > 1) res.tie = true; else {
            res.win = idx[0];
            const others = vals.filter((_, k) => k !== idx[0]), ref = dir === 'lower' ? Math.min(...others) : Math.max(...others);
            if (ref > 0 && best > 0) { const pc = Math.round(Math.abs(best - ref) / ref * 100); if (pc >= 1) res.delta = (dir === 'lower' ? '-' : '+') + pc + '%'; }
            wins[idx[0]]++;
          }
        }
      }
      out.push(res);
    });
    return { rows: out, wins };
  }
  window.judgeRows = judge;
  const cellNum = (C, el, v, t0) => { if (/\d/.test(v) && v.length < 14 && C.pers.mode !== 'type') C.num(el, v, t0, .9); else el.textContent = v; };

  function ruled(C, d, V) {
    const cols = (d.columns || []).map(String), rows = (d.rows || []).map(r => r.map(String)), u = C.u;
    const R = C.head(d.title, d.kicker || 'Spec comparison'), nv = Math.max(cols.length - 1, 1), J = judge(cols, rows, d.better);
    const hasTally = J.wins.some(w => w > 0), nrow = rows.length + 1 + (hasTally ? 1 : 0), rh = Math.min(R.h / nrow, (C.portrait ? 150 : 118) * u);
    const lw = R.w * (C.portrait ? .3 : .26), vw = (R.w - lw) / nv, y0 = R.y + (R.h - rh * nrow) / 2;
    const fs = Math.min(rh * .46, C.portrait ? 64 * u : 72 * u);
    const hdr = C.abs('', C.stage, R.x, y0, R.w, rh); hdr.style.cssText += ';display:flex;align-items:flex-end;padding-bottom:' + 8 * u + 'px;border-bottom:' + (V === 1 ? 3 : 1) + 'px solid var(--line)';
    cols.forEach((c, i) => { const e = C.txt(hdr, i ? 'h' : 'm', c, { size: i ? Math.min(34, rh * .3 / u) : 18, maxW: (i ? vw : lw) - 24 * u, min: 12 }); e.style.width = (i ? vw : lw) + 'px'; e.style.paddingLeft = (i ? 22 : 0) * u + 'px'; });
    C.enter(hdr, 0.5, { dir: 'd', dist: 20 });
    rows.forEach((r, ri) => {
      const y = y0 + rh * (ri + 1), row = C.abs('', C.stage, R.x, y, R.w, rh); row.style.cssText += `;display:flex;align-items:center;border-bottom:1px solid var(--line);${V === 2 && ri % 2 ? 'background:color-mix(in srgb,var(--line) 35%,transparent);' : ''}`;
      const lab = C.txt(row, 'b mute', r[0], { size: Math.min(34, rh * .3 / u), maxW: lw - 16 * u, min: 14 }); lab.style.width = lw + 'px'; lab.style.fontWeight = 600;
      const j = J.rows[ri];
      r.slice(1).forEach((v, k) => {
        const cell = C.el('div', '', row); cell.style.cssText = `width:${vw}px;height:${rh - 4}px;position:relative;display:flex;align-items:center;padding-left:${22 * u}px`;
        const win = j.win === k, lose = j.win >= 0 && !win;
        if (win) { const hl = C.el('div', '', cell); hl.style.cssText = `position:absolute;inset:0;background:color-mix(in srgb,var(--a) 16%,transparent);border-left:${5 * u}px solid var(--a)`; hl.dataset.layer = 1; C.tw(hl, { o: [0, 1] }, C.base + .9 + ri * C.pers.gap, .4); if (V === 1) hl.style.borderLeft = 'none', hl.style.borderBottom = `${5 * u}px solid var(--a)`; }
        const vv = C.txt(cell, 'n' + (win ? ' acc' : ''), v, { size: fs / u, maxW: vw - 150 * u, min: 16 }); vv.style.position = 'relative'; if (lose) { vv.style.color = 'var(--mute)'; }
        cellNum(C, vv, v, C.base + .3 + ri * C.pers.gap);
        if (win && j.delta) { const dl = C.txt(cell, 'm acc', j.delta, { size: 20, maxW: 120 * u }); dl.style.cssText += `;position:absolute;right:${14 * u}px;top:${10 * u}px;font-weight:800`; C.tw(dl, { o: [0, 1] }, C.base + 1.1 + ri * C.pers.gap, .3); }
        if (j.tie && k === 0) { const tg = C.el('span', 'chip', cell, 'TIE'); tg.style.cssText += `;position:absolute;right:${12 * u}px;font-size:${14 * u}px;padding:.2em .5em`; }
      });
      C.enter(row, ri + 1, { dir: V === 1 ? 'u' : 'l', dist: 60 });
    });
    if (hasTally) {
      const y = y0 + rh * (rows.length + 1), row = C.abs('', C.stage, R.x, y, R.w, rh); row.style.display = 'flex'; row.style.alignItems = 'center';
      const l = C.txt(row, 'm', 'Rows won', { size: 17, maxW: lw }); l.style.width = lw + 'px';
      const best = Math.max(...J.wins);
      J.wins.forEach((w, k) => { const cell = C.el('div', '', row); cell.style.cssText = `width:${vw}px;padding-left:${22 * u}px;display:flex;align-items:baseline;gap:${10 * u}px`; const n = C.el('span', 'n' + (w === best ? ' acc' : ' mute'), cell); n.style.fontSize = fs * 1.05 + 'px'; C.num(n, String(w), C.base + 1.2 + rows.length * C.pers.gap, .5); });
      C.enter(row, rows.length + 2, { dir: 'u', dist: 30, at: C.base + .4 });
    }
  }
  T.table_ruled = { v: [(C, d) => ruled(C, d, 0), (C, d) => ruled(C, d, 1), (C, d) => ruled(C, d, 2)] };

  /* columns as cards */
  function cards(C, d, V) {
    const cols = (d.columns || []).map(String), rows = (d.rows || []).map(r => r.map(String)), u = C.u, nv = Math.max(cols.length - 1, 1);
    const R = C.head(d.title, d.kicker || 'Side by side'), J = judge(cols, rows, d.better);
    const gap = 22 * u, cs = C.cols(nv, R.w, gap), rowH = Math.min((R.h - 100 * u) / rows.length, 120 * u);
    cols.slice(1).forEach((c, k) => {
      const card = C.abs('panel', C.stage, R.x + cs[k].x, R.y, cs[k].w, R.h); card.style.padding = `${22 * u}px`; card.style.display = 'flex'; card.style.flexDirection = 'column';
      if (V === 2) card.style.borderTop = `${10 * u}px solid ${k % 2 ? 'var(--b)' : 'var(--a)'}`;
      const h = C.txt(card, 'h', c, { size: 40, maxW: cs[k].w - 44 * u, maxH: 100 * u, min: 18 }); h.style.marginBottom = 14 * u + 'px'; if (V === 1) h.className += ' acc';
      rows.forEach((r, ri) => {
        const cell = C.el('div', 'col', card); cell.style.cssText += `;flex:1;justify-content:center;border-top:1px solid var(--line);gap:${4 * u}px;position:relative`;
        const win = J.rows[ri].win === k;
        C.txt(cell, 'm', r[0], { size: 16, maxW: cs[k].w - 44 * u, min: 10 });
        const v = C.txt(cell, 'n' + (win ? ' acc' : ''), r[k + 1], { size: Math.min(rowH * .5 / u, 58), maxW: cs[k].w - 60 * u, min: 14 }); cellNum(C, v, r[k + 1], C.base + .5 + ri * C.pers.gap);
        if (win) { const m = C.el('i', 'bgA', cell); m.style.cssText = `position:absolute;left:${-22 * u}px;top:20%;bottom:20%;width:${6 * u}px`; C.tw(m, { sy: [0, 1] }, C.base + 1 + ri * .1, .4); }
      });
      C.enter(card, k, { dir: V === 1 ? 'd' : 'u', dist: 80 });
    });
  }
  T.table_cards = { v: [(C, d) => cards(C, d, 0), (C, d) => cards(C, d, 1), (C, d) => cards(C, d, 2)] };
})();

/* Text-led graphics: title, keyword, quote, source card, card. */
(function () {
  const cap = s => String(s == null ? '' : s);
  T.title_kinetic = { v: [
    (C, d) => { // stacked words, accent bar
      const b = C.box, u = C.u, words = cap(d.title).split(/\s+/), lines = [];
      let cur = ''; for (const w of words) { const t = (cur + ' ' + w).trim(); if (C.measure('h', t, 150 * u).w > b.w * .9 && cur) { lines.push(cur); cur = w; } else cur = t; } if (cur) lines.push(cur);
      const fs = Math.min(190, 1180 / Math.max(lines.length, 2.2) * (C.portrait ? 1 : .85));
      const wrap = C.abs('', C.stage, b.x, b.y, b.w, b.h); wrap.style.display = 'flex'; wrap.style.flexDirection = 'column'; wrap.style.justifyContent = 'center';
      if (d.kicker) { const k = C.txt(wrap, 'm acc', d.kicker, { size: 26, maxW: b.w }); k.style.marginBottom = 26 * u + 'px'; C.enter(k, 0); }
      lines.forEach((l, i) => { const e = C.txt(wrap, 'h' + (i === lines.length - 1 ? ' acc' : ''), l, { size: fs, maxW: b.w, min: 50 }); C.enter(e, i + 1, { dir: i % 2 ? 'r' : 'l' }); });
      const bar = C.el('div', 'bgA', wrap); bar.style.cssText = `height:${10 * u}px;margin-top:${34 * u}px;width:${b.w * .5}px`; C.tw(bar, { sx: [0, 1] }, C.base + .5, .8, 'expo'); bar.style.transformOrigin = '0 50%';
    },
    (C, d) => { // huge outlined glyph behind, left-aligned title
      const b = C.box, u = C.u, g = C.el('div', 'glyph', C.stage, cap(d.title).trim().charAt(0).toUpperCase()); g.style.fontSize = C.H * .9 + 'px'; g.style.right = -C.W * .03 + 'px'; g.style.top = C.H * .04 + 'px'; g.dataset.bleed = 1; g.dataset.layer = 1; C.tw(g, { x: [C.W * .1, 0], o: [0, 1] }, .1, 1.4, 'out5');
      const wrap = C.abs('', C.stage, b.x, b.y, b.w * .86, b.h); wrap.style.cssText += ';display:flex;flex-direction:column;justify-content:center;gap:' + 22 * u + 'px';
      const k = C.txt(wrap, 'chip', d.kicker || 'Next up', { size: 24, maxW: b.w * .5 }); k.style.alignSelf = 'flex-start'; C.enter(k, 0);
      const t = C.txt(wrap, 'h', cap(d.title), { size: C.portrait ? 120 : 150, maxW: b.w * .86, maxH: b.h * .7, min: 50 }); t.style.whiteSpace = 'normal'; t.style.width = b.w * .86 + 'px'; C.enter(t, 1, { dir: 'l' });
      const r = C.el('div', 'rule', wrap); r.style.cssText = `height:${4 * u}px;width:${b.w * .86}px;transform-origin:0 0`; C.tw(r, { sx: [0, 1] }, C.base + .6, 1, 'io');
      if (d.sub) { const s = C.txt(wrap, 'b mute', d.sub, { size: 34, maxW: b.w * .8 }); C.enter(s, 3); }
    },
    (C, d) => { // centred, banner slab
      const b = C.box, u = C.u, slab = C.abs('bgA', C.stage, 0, C.H * .5 - 120 * u, C.W, 240 * u); C.tw(slab, { sx: [0, 1] }, .1, .7, 'expo'); slab.style.transformOrigin = '0 50%';
      const t = C.txt(C.stage, 'h', cap(d.title), { size: 140, maxW: C.W * .86, maxH: 230 * u, min: 44, align: 'center' });
      t.style.position = 'absolute'; t.style.left = C.W * .07 + 'px'; t.style.width = C.W * .86 + 'px'; t.style.top = C.H * .5 - Math.min(t.offsetHeight, 230 * u) / 2 + 'px'; t.style.color = 'var(--ona)'; t.style.textAlign = 'center'; C.enter(t, 1);
      const k = C.txt(C.stage, 'm', d.kicker || 'Next up', { size: 26, maxW: b.w }); k.style.position = 'absolute'; k.style.left = b.x + 'px'; k.style.top = C.H * .5 - 190 * u + 'px'; C.enter(k, 0, { dir: 'd' });
      if (d.sub) { const s = C.txt(C.stage, 'b', d.sub, { size: 34, maxW: b.w, align: 'center' }); s.style.position = 'absolute'; s.style.left = b.x + 'px'; s.style.width = b.w + 'px'; s.style.top = C.H * .5 + 150 * u + 'px'; C.enter(s, 2); }
    },
  ] };
})();

/* Shared helpers for the newer templates (charts2.js, lists2.js, shares.js). */
window.K = (function () {
  const S = x => String(x == null ? '' : x);
  const DIM = 'color-mix(in srgb,var(--ink) 24%,var(--bg))';
  const PAL = i => ['var(--a)', 'var(--b)', 'var(--c)', 'color-mix(in srgb,var(--a) 55%,var(--bg))', 'color-mix(in srgb,var(--b) 55%,var(--bg))', DIM][i % 6];
  const place = (e, css) => { e.style.cssText += ';position:absolute;' + css; return e; };
  /* fitted text placed by its left / centre / right edge (o.anchor l|c|r) and top or middle (o.mid) */
  const txt = (C, cls, text, size, x, y, maxW, o = {}) => {
    const e = C.txt(o.parent || C.stage, cls, text, Object.assign({ size, maxW }, o)), fs = parseFloat(e.style.fontSize), wrapped = e.style.whiteSpace === 'normal';
    const m = C.measure(cls, text, fs, wrapped ? maxW : 0), a = o.anchor || 'l';
    place(e, `left:${a === 'c' ? x - m.w / 2 : a === 'r' ? x - m.w : x}px;top:${o.mid ? y - m.h / 2 : y}px`);
    e.__m = m; return e;
  };
  /* wrapped text in a w x h box at x,y (shrinks to fit); mid centres it vertically in the box */
  const wrap = (C, cls, text, size, x, y, w, h, o = {}) => {
    const e = C.txt(o.parent || C.stage, cls, text, Object.assign({ size, maxW: w, maxH: h, wrap: true }, o)); e.style.whiteSpace = 'normal'; e.style.width = w + 'px';
    const m = C.measure(cls, text, parseFloat(e.style.fontSize), w); place(e, `left:${x}px;top:${o.mid ? y + (h - m.h) / 2 : y}px`); e.__m = m; return e;
  };
  const box = (C, cls, x, y, w, h, css, parent) => { const e = C.abs(cls, parent || C.stage, x, y, w, h); if (css) e.style.cssText += ';' + css; return e; };
  const grow = (C, e, t0, dur, origin) => { e.style.transformOrigin = origin || '0 50%'; return C.tw(e, { sx: [0, 1] }, t0, dur, C.pers.mode === 'snap' ? 'step8' : 'out5'); };
  const growY = (C, e, t0, dur) => { e.style.transformOrigin = '50% 100%'; return C.tw(e, { sy: [0, 1] }, t0, dur, C.pers.mode === 'snap' ? 'step8' : 'out5'); };
  const ring = (C, svg, cx, cy, r, sw, frac, t0, dur, col) => {
    C.sv(svg, 'circle', { cx, cy, r, fill: 'none', stroke: 'var(--line)', 'stroke-width': sw, opacity: .7 });
    const a = C.sv(svg, 'path', { d: C.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.max(.002, Math.min(.9995, frac)) * Math.PI * 2), fill: 'none', stroke: col || 'var(--a)', 'stroke-width': sw, 'stroke-linecap': 'butt' });
    C.draw(a, t0, dur, 'out5'); return a;
  };
  /* values: parsed numbers keep their original string for display */
  const pairs = (list, lk, vk) => (Array.isArray(list) ? list : []).map(i => ({ l: S(i[lk] || i.label || i.name), v: parseNum(i[vk]), s: S(i[vk]) })).filter(i => isFinite(i.v));
  /* axis from niceScale, clipped to a given maximum, always with a label at the end of the axis */
  const axis = (vals, ticks) => { const sc = niceScale(vals, ticks || 5); return sc; };
  const clamp01 = x => Math.max(0, Math.min(1, x));
  return { S, DIM, PAL, place, txt, wrap, box, grow, growY, ring, pairs, axis, clamp01 };
})();

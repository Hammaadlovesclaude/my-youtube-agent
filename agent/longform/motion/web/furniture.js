/* Per-theme furniture: frame marks, labels, extra layers and their ambient drift. */
(function () {
  const px = n => n + 'px';
  const label = (C, text, x, y, o = {}) => { const e = C.el('div', 'm', C.fx, text); const s = e.style; s.position = 'absolute'; s.fontSize = px((o.size || 15) * C.u); if (o.right) s.right = px(C.W - x); else s.left = px(x); if (o.bottom) s.bottom = px(C.H - y); else s.top = px(y); if (o.color) s.color = o.color; return e; };
  const box = (C, css) => { const e = C.el('div', '', C.fx); e.style.cssText = 'position:absolute;' + css; return e; };
  /* backdrop texture that is meant to sit behind content (excluded from the collision check) */
  const layer = e => { e.dataset.layer = '1'; return e; };
  const marks = (C, col, len = 22, inset = .02) => {
    const u = C.u, i = Math.min(C.W, C.H) * inset;
    [[i, i, 1, 1], [C.W - i, i, -1, 1], [i, C.H - i, 1, -1], [C.W - i, C.H - i, -1, -1]].forEach(([x, y, sx, sy]) => {
      box(C, `left:${x - (sx < 0 ? len * u : 0)}px;top:${y}px;width:${len * u}px;height:1.5px;background:${col}`);
      box(C, `left:${x}px;top:${y - (sy < 0 ? len * u : 0)}px;width:1.5px;height:${len * u}px;background:${col}`);
    });
  };
  const drift = (C, vx, vy, mod) => C.amb(t => { C.bgEl.style.setProperty('--dx', px((vx * t) % mod)); C.bgEl.style.setProperty('--dy', px((vy * t) % mod)); });
  const topLabel = (C, text) => label(C, text, C.W - C.W * .035, C.H * (C.portrait ? .035 : .05), { right: true });

  FURN.spec = C => { marks(C, 'rgba(255,255,255,.22)', 16); topLabel(C, 'Daily tech news'); drift(C, 4, 0, 54); };
  FURN.blueprint = C => {
    drift(C, 3, 2, 160);
    const w = C.W * (C.portrait ? .5 : .2), h = 74 * C.u, x = C.W - w - C.W * .03, y = C.H - h - C.H * (C.portrait ? .15 : .02);
    const b = box(C, `left:${x}px;top:${y}px;width:${w}px;height:${h}px;border:1.5px solid rgba(190,225,255,.75)`);
    box(C, `left:${x + w * .62}px;top:${y}px;width:1.5px;height:${h}px;background:rgba(190,225,255,.75)`);
    box(C, `left:${x}px;top:${y + h * .5}px;width:${w}px;height:1.5px;background:rgba(190,225,255,.75)`);
    label(C, 'SHEET  SPEC-01', x + 10 * C.u, y + 8 * C.u, { size: 13 }); label(C, 'SCALE 1:1', x + 10 * C.u, y + h * .5 + 8 * C.u, { size: 13 }); label(C, 'REV A', x + w * .62 + 10 * C.u, y + 8 * C.u, { size: 13 });
    marks(C, 'rgba(190,225,255,.8)', 28, .018);
  };
  FURN.terminal = C => {
    label(C, 'SPEC-SHEET/NEWS  READY_', C.W - C.W * .035, C.H * (C.portrait ? .035 : .05), { right: true, size: 20 });
    const cur = box(C, `left:${C.W * .035}px;bottom:${C.H * (C.portrait ? .16 : .05)}px;width:${14 * C.u}px;height:${24 * C.u}px;background:var(--a)`);
    C.amb(t => { cur.style.opacity = Math.floor(t * 2) % 2 ? 0 : 1; });
    C.amb(t => { C.fx.style.opacity = 1 - .05 * Math.abs(Math.sin(t * 31)); });
  };
  FURN.editorial = C => {
    box(C, `left:0;top:0;width:100%;height:${9 * C.u}px;background:var(--a)`);
    const ry = C.H * (C.portrait ? .84 : .935);
    box(C, `left:${C.W * .035}px;right:${C.W * .035}px;top:${ry}px;height:3px;background:var(--ink)`);
    label(C, 'SPEC SHEET / THE DAILY SPEC', C.W * .035, ry + 14 * C.u, { size: 15 }).style.color = 'var(--ink)';
    label(C, 'Tech news, checked', C.W - C.W * .035, C.H * (C.portrait ? .035 : .05), { right: true }).style.color = 'var(--ink)';
  };
  FURN.metal = C => {
    drift(C, 6, 0, 5);
    [[0, 0], [1, 0], [0, 1], [1, 1]].forEach(([x, y]) => box(C, `left:${x ? C.W - 29 * C.u : 15 * C.u}px;top:${y ? C.H - 29 * C.u : 15 * C.u}px;width:${14 * C.u}px;height:${14 * C.u}px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#fff,#7d868e 60%,#3b4147);box-shadow:0 1px 2px rgba(0,0,0,.6)`));
    topLabel(C, 'Model SS-01');
    box(C, `left:0;top:${C.H * (C.portrait ? .692 : .915)}px;width:100%;height:2px;background:linear-gradient(90deg,transparent,rgba(255,255,255,.35),transparent)`);
  };
  FURN.neon = C => {
    const f = box(C, `left:${C.W * .018}px;top:${C.H * .018}px;right:${C.W * .018}px;bottom:${C.H * .018}px;border:1.5px solid var(--b);box-shadow:0 0 14px var(--b),inset 0 0 14px color-mix(in srgb,var(--b) 40%,transparent);opacity:.8`);
    C.amb(t => { f.style.opacity = .7 + .12 * Math.sin(t * 5); });
    topLabel(C, 'Spec Sheet live');
  };
  FURN.swiss = C => {
    const n = C.portrait ? 6 : 12, m = C.W * .06, g = (C.W - 2 * m) / n;
    for (let i = 0; i <= n; i++) box(C, `left:${m + i * g}px;top:0;width:1px;height:100%;background:rgba(12,12,12,.08)`);
    box(C, `left:${C.W - m - 26 * C.u}px;top:${C.H * (C.portrait ? .03 : .043)}px;width:${26 * C.u}px;height:${26 * C.u}px;border-radius:50%;background:var(--a)`);
    marks(C, 'rgba(12,12,12,.5)', 14);
  };
  FURN.warm = C => {
    box(C, `left:${C.W * .035}px;right:${C.W * .035}px;bottom:${C.H * (C.portrait ? .135 : .05)}px;height:1px;background:linear-gradient(90deg,var(--a),transparent 60%)`);
    const g = layer(box(C, `left:0;top:0;width:100%;height:100%;background:radial-gradient(circle at 20% 10%,color-mix(in srgb,var(--a) 14%,transparent),transparent 55%)`));
    C.amb(t => { g.style.transform = `translate(${Math.sin(t * .5) * 30 * C.u}px,${Math.cos(t * .4) * 20 * C.u}px)`; });
    topLabel(C, 'Daily tech news');
  };
  FURN.synth = C => {
    const hz = C.H * (C.portrait ? .72 : .925);
    const sr = C.portrait ? C.W * .2 : C.H * .2;
    const sun = layer(box(C, `left:${C.W * .5 - sr}px;top:${hz - sr * 1.3}px;width:${sr * 2}px;height:${sr * 1.3}px;background:linear-gradient(180deg,var(--b),var(--a));border-radius:${sr}px ${sr}px 0 0;opacity:.9;-webkit-mask:repeating-linear-gradient(180deg,#000 0 ${10 * C.u}px,transparent ${10 * C.u}px ${15 * C.u}px)`));
    const floor = layer(box(C, `left:-50%;top:${hz}px;width:200%;height:${C.H - hz}px;background:repeating-linear-gradient(90deg,var(--a) 0 2px,transparent 2px ${C.W * .1}px),repeating-linear-gradient(0deg,var(--a) 0 2px,transparent 2px ${C.H * .05}px);opacity:.35;transform:perspective(${C.H * .7}px) rotateX(58deg);transform-origin:50% 0`));
    C.amb(t => { floor.style.backgroundPosition = `0 ${(t * 30 * C.u) % (C.H * .05)}px`; });
    box(C, `left:0;top:${hz}px;width:100%;height:2px;background:var(--a);box-shadow:0 0 12px var(--a)`);
    sun.style.opacity = .16;
  };
  FURN.newsprint = C => {
    box(C, `left:${C.W * .035}px;right:${C.W * .035}px;top:${C.H * (C.portrait ? .075 : .1)}px;height:3px;background:var(--ink)`);
    box(C, `left:${C.W * .035}px;right:${C.W * .035}px;top:${C.H * (C.portrait ? .075 : .1) + 7}px;height:1px;background:var(--ink)`);
    topLabel(C, 'Late edition');
    drift(C, 1.5, 1.5, 9);
  };
  FURN.graphite = C => {
    box(C, `left:${C.W * .012}px;top:${C.H * .012}px;right:${C.W * .012}px;bottom:${C.H * .012}px;border:1px solid rgba(255,255,255,.07);border-radius:16px`);
    topLabel(C, 'Spec Sheet');
    for (let i = 0; i < 9; i++) box(C, `left:${C.W * .035 + i * 12 * C.u}px;bottom:${C.H * (C.portrait ? .14 : .045)}px;width:2px;height:${(i % 3 ? 7 : 12) * C.u}px;background:var(--mute)`);
  };
  FURN.pop = C => {
    const s = Math.min(C.H * .2, C.W * .3);
    const a = box(C, `right:${-s * .35}px;top:${-s * .58}px;width:${s}px;height:${s}px;border-radius:50%;background:var(--b);border:4px solid #0d0d0d`);
    const b = box(C, `left:${-s * .25}px;bottom:${C.H * (C.portrait ? .05 : -.1)}px;width:${s * .8}px;height:${s * .8}px;background:var(--c);border:4px solid #0d0d0d;transform:rotate(14deg)`);
    C.amb(t => { a.style.transform = `translateY(${Math.sin(t * 1.2) * 10 * C.u}px)`; b.style.transform = `rotate(${14 + t * 6}deg)`; });
    a.style.zIndex = 0;
  };
  FURN.carbon = C => {
    drift(C, 2, 2, 12);
    box(C, `left:0;top:${C.H * (C.portrait ? .027 : .035)}px;width:${C.W * .012}px;height:${C.H * .05}px;background:var(--a)`);
    box(C, `right:0;bottom:0;width:${C.W * (C.portrait ? .45 : .2)}px;height:${12 * C.u}px;background:var(--a)`);
    box(C, `right:0;bottom:${18 * C.u}px;width:${C.W * (C.portrait ? .3 : .13)}px;height:${5 * C.u}px;background:var(--b)`);
    topLabel(C, 'Spec Sheet GT');
  };
  FURN.holo = C => {
    const r = box(C, `left:${C.W * .015}px;top:${C.H * .02}px;right:${C.W * .015}px;bottom:${C.H * .02}px;border:2px solid transparent;border-radius:14px;background:conic-gradient(from 0deg,var(--a),var(--b),var(--a)) border-box;-webkit-mask:linear-gradient(#000 0 0) padding-box,linear-gradient(#000 0 0);-webkit-mask-composite:xor;mask-composite:exclude;opacity:.85`);
    C.amb(t => { r.style.background = `conic-gradient(from ${t * 40}deg,var(--a),var(--b),var(--a)) border-box`; });
    topLabel(C, 'Spec Sheet');
  };
  FURN.riso = C => {
    const s = Math.min(C.H * .26, C.W * .4);
    box(C, `right:${-s * .2}px;top:${-s * .62}px;width:${s}px;height:${s}px;border-radius:50%;background:var(--a);mix-blend-mode:multiply;opacity:.9`);
    box(C, `left:${-s * .15}px;bottom:${C.H * (C.portrait ? .05 : -.13)}px;width:${s * .8}px;height:${s * .8}px;border-radius:50%;background:var(--b);mix-blend-mode:multiply;opacity:.85`);
    marks(C, 'rgba(20,22,43,.7)', 18);
    label(C, 'Two-colour print', C.W - C.W * .035, C.H - C.H * (C.portrait ? .06 : .03), { right: true, bottom: true });
  };
  FURN.brutal = C => {
    box(C, `left:${C.W * .012}px;top:${C.H * .016}px;right:${C.W * .012}px;bottom:${C.H * .016}px;border:3px solid #000`);
    box(C, `right:${C.W * .012}px;bottom:${C.H * .016}px;width:${C.W * .14}px;height:${18 * C.u}px;background:repeating-linear-gradient(135deg,#000 0 12px,var(--a) 12px 24px);border-top:3px solid #000;border-left:3px solid #000`);
    topLabel(C, 'NO. SPEC / MONO');
  };
})();

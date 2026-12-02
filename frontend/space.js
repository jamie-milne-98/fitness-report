/* Starfield background: twinkling stars with a slow drift and the occasional shooting star.
   Static when the viewer prefers reduced motion; pauses while the tab is hidden. */
(function () {
  const cv = document.getElementById("space");
  if (!cv || !cv.getContext) return;
  const g = cv.getContext("2d");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let stars = [], shoot = null, w = 0, h = 0, dpr = 1, last = 0;

  function resize() {
    dpr = Math.min(2, window.devicePixelRatio || 1);
    w = window.innerWidth; h = window.innerHeight;
    cv.width = w * dpr; cv.height = h * dpr;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const n = Math.round((w * h) / 2600);
    stars = Array.from({ length: n }, () => ({
      x: Math.random() * w, y: Math.random() * h,
      r: Math.random() < 0.08 ? 1.2 + Math.random() * 0.8 : 0.3 + Math.random() * 0.8,
      a: 0.3 + Math.random() * 0.7, t: Math.random() * Math.PI * 2, s: 0.4 + Math.random() * 1.4,
      c: Math.random() < 0.15 ? "169,200,255" : Math.random() < 0.08 ? "255,220,180" : "255,255,255",
      v: 0.02 + Math.random() * 0.05,
    }));
    draw(0);
  }

  function draw(dt) {
    g.clearRect(0, 0, w, h);
    for (const s of stars) {
      if (!still) { s.t += dt * 0.001 * s.s; s.x -= s.v * dt * 0.06; if (s.x < -2) s.x = w + 2; }
      const a = still ? s.a : s.a * (0.65 + 0.35 * Math.sin(s.t));
      g.fillStyle = `rgba(${s.c},${a.toFixed(3)})`;
      g.beginPath(); g.arc(s.x, s.y, s.r, 0, Math.PI * 2); g.fill();
    }
    if (still) return;
    if (!shoot && Math.random() < dt / 9000) shoot = { x: Math.random() * w * 0.8 + w * 0.2, y: Math.random() * h * 0.4, life: 0 };
    if (shoot) {
      shoot.life += dt;
      const p = shoot.life / 900, x = shoot.x - p * 380, y = shoot.y + p * 160;
      const grad = g.createLinearGradient(x, y, x + 90, y - 38);
      grad.addColorStop(0, `rgba(200,240,255,${(1 - p).toFixed(2)})`); grad.addColorStop(1, "rgba(200,240,255,0)");
      g.strokeStyle = grad; g.lineWidth = 1.4; g.beginPath(); g.moveTo(x, y); g.lineTo(x + 90, y - 38); g.stroke();
      if (p >= 1) shoot = null;
    }
  }

  function frame(t) {
    const dt = Math.min(100, t - (last || t)); last = t;
    if (!document.hidden) draw(dt);
    setTimeout(() => requestAnimationFrame(frame), 33); // ~30 fps is plenty for a background
  }

  let rz; window.addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(resize, 150); });
  resize();
  if (!still) requestAnimationFrame(frame);
})();

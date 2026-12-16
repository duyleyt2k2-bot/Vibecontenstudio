(() => {
  const canvas = document.getElementById("sakura-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const STORAGE_FX = "vibe_jp_sakura_fx";

  let enabled = localStorage.getItem(STORAGE_FX) !== "off";
  let W = 0, H = 0, rafId = 0;

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = window.innerWidth;
    H = window.innerHeight;
    canvas.width = Math.floor(W * dpr);
    canvas.height = Math.floor(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  resize();
  window.addEventListener("resize", resize);

  const PETAL_COUNT = 38;
  const FIREFLY_COUNT = 18;

  const petals = Array.from({ length: PETAL_COUNT }, () => ({
    x: Math.random() * W,
    y: Math.random() * H,
    r: 5 + Math.random() * 7.5,
    vx: 0.45 + Math.random() * 0.9,
    vy: 0.65 + Math.random() * 1.15,
    rot: Math.random() * Math.PI * 2,
    vrot: (Math.random() - 0.5) * 0.035,
    sway: Math.random() * Math.PI * 2,
    swaySpeed: 0.015 + Math.random() * 0.02,
    alpha: 0.42 + Math.random() * 0.45,
    tint: Math.random() > 0.35 ? "#ff9ec7" : "#ffd6e9"
  }));

  const fireflies = Array.from({ length: FIREFLY_COUNT }, () => ({
    x: Math.random() * W,
    y: H * (0.35 + Math.random() * 0.62),
    r: 1.5 + Math.random() * 2.4,
    phase: Math.random() * Math.PI * 2,
    speed: 0.012 + Math.random() * 0.02,
    vx: (Math.random() - 0.5) * 0.35,
    vy: -0.12 - Math.random() * 0.25
  }));

  function drawPetal(p) {
    ctx.save();
    ctx.translate(p.x, p.y);
    ctx.rotate(p.rot);
    const tilt = 0.55 + Math.abs(Math.cos(p.sway)) * 0.45;
    ctx.scale(1, tilt);
    ctx.globalAlpha = p.alpha;

    const g = ctx.createRadialGradient(-p.r * 0.25, -p.r * 0.2, 1, 0, 0, p.r * 1.2);
    g.addColorStop(0, "#fff4fa");
    g.addColorStop(0.55, p.tint);
    g.addColorStop(1, "rgba(255, 114, 174, 0.72)");
    ctx.fillStyle = g;

    // Classic notched Japanese Sakura petal shape
    ctx.beginPath();
    ctx.moveTo(0, -p.r);
    ctx.bezierCurveTo(p.r * 0.9, -p.r * 0.65, p.r * 0.85, p.r * 0.7, 0, p.r);
    ctx.bezierCurveTo(-p.r * 0.85, p.r * 0.7, -p.r * 0.9, -p.r * 0.65, 0, -p.r);
    ctx.fill();
    ctx.restore();
  }

  function tick() {
    if (!enabled) return;
    ctx.clearRect(0, 0, W, H);

    // Warm floating lantern fireflies
    for (const f of fireflies) {
      f.phase += f.speed;
      f.x += f.vx + Math.sin(f.phase) * 0.25;
      f.y += f.vy;
      if (f.y < H * 0.15) { f.y = H + 10; f.x = Math.random() * W; }
      if (f.x < -10) f.x = W + 10;
      if (f.x > W + 10) f.x = -10;
      const glow = 0.25 + (Math.sin(f.phase * 2) * 0.5 + 0.5) * 0.65;
      ctx.save();
      ctx.globalAlpha = glow;
      const g = ctx.createRadialGradient(f.x, f.y, 0.5, f.x, f.y, f.r * 5);
      g.addColorStop(0, "#fff5c2");
      g.addColorStop(0.4, "rgba(255, 198, 92, 0.65)");
      g.addColorStop(1, "rgba(255, 198, 92, 0)");
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(f.x, f.y, f.r * 5, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    // Drifting 3D Sakura petals
    for (const p of petals) {
      p.sway += p.swaySpeed;
      p.x += p.vx + Math.sin(p.sway) * 0.75;
      p.y += p.vy;
      p.rot += p.vrot;
      if (p.y > H + 20) {
        p.y = -18;
        p.x = Math.random() * (W + 120) - 60;
      }
      if (p.x > W + 24) p.x = -18;
      drawPetal(p);
    }

    rafId = requestAnimationFrame(tick);
  }

  function applyState() {
    document.body.classList.toggle("jp-fx-off", !enabled);
    const btn = document.getElementById("btn-toggle-jp-fx");
    if (btn) btn.textContent = enabled ? "🌸 Nền Nhật: Bật" : "🌸 Nền Nhật: Tắt";
    cancelAnimationFrame(rafId);
    if (enabled) rafId = requestAnimationFrame(tick);
  }

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) cancelAnimationFrame(rafId);
    else if (enabled) rafId = requestAnimationFrame(tick);
  });

  const btn = document.getElementById("btn-toggle-jp-fx");
  if (btn) {
    btn.addEventListener("click", () => {
      enabled = !enabled;
      localStorage.setItem(STORAGE_FX, enabled ? "on" : "off");
      applyState();
    });
  }

  applyState();
})();

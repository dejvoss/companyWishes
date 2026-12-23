/**
 * Tiny particle system (confetti, snow, stars, hearts). No-op with reduced motion.
 * Confetti settles after ~8 s; ambient motifs loop but pause in background tabs.
 */
export function startMotif({ motif, colors = [], reducedMotion }) {
  if (reducedMotion || !motif || motif === "none") return () => {};
  const canvas = document.createElement("canvas");
  canvas.className = "motif";
  canvas.setAttribute("aria-hidden", "true");
  document.body.prepend(canvas);
  const ctx = canvas.getContext("2d");
  if (!ctx) return () => {};

  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const resize = () => {
    canvas.width = innerWidth * dpr;
    canvas.height = innerHeight * dpr;
  };
  resize();
  addEventListener("resize", resize);

  const snow = motif === "snow";
  const glyph = { stars: "✦", hearts: "♥" }[motif];
  const palette = colors.length ? colors : ["#ffd166", "#06d6a0", "#ef476f", "#118ab2"];
  const particles = Array.from({ length: snow ? 70 : 90 }, () => ({
    x: Math.random() * canvas.width,
    y: Math.random() * -canvas.height,
    size: (snow ? 2 + Math.random() * 3 : 5 + Math.random() * 6) * dpr,
    speed: (snow ? 0.4 + Math.random() * 0.8 : 1 + Math.random() * 2) * dpr,
    drift: (Math.random() - 0.5) * dpr,
    spin: Math.random() * Math.PI,
    color: palette[Math.floor(Math.random() * palette.length)],
  }));

  const maxFrames = motif === "confetti" ? 60 * 8 : Number.POSITIVE_INFINITY;
  let frame = 0;
  let stopped = false;

  function draw(p) {
    ctx.fillStyle = snow ? "rgba(255,255,255,0.9)" : p.color;
    if (snow) {
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
      ctx.fill();
    } else if (glyph) {
      ctx.font = `${p.size * 2}px sans-serif`;
      ctx.fillText(glyph, p.x, p.y);
    } else {
      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.rotate(p.spin);
      ctx.fillRect(-p.size / 2, -p.size / 4, p.size, p.size / 2);
      ctx.restore();
    }
  }

  function tick() {
    if (stopped) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    for (const p of particles) {
      p.y += p.speed;
      p.x += p.drift + Math.sin((frame + p.spin * 100) / 40) * 0.4 * dpr;
      p.spin += 0.05;
      if (p.y > canvas.height + 20 && frame < maxFrames - 120) {
        p.y = -20;
        p.x = Math.random() * canvas.width;
      }
      draw(p);
    }
    frame += 1;
    if (frame >= maxFrames) return canvas.remove();
    if (document.hidden) document.addEventListener("visibilitychange", tick, { once: true });
    else requestAnimationFrame(tick);
  }
  tick();
  return () => {
    stopped = true;
    canvas.remove();
  };
}

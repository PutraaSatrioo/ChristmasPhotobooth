/* ========================================================================= */
/* FESTIVE 2D FLAT CHRISTMAS INTERACTIVE PARTICLE BURSTS (bg-decor.js)       */
/* Lightweight Canvas2D celebration bursts — zero toasts, zero dependencies  */
/* ========================================================================= */

(function () {
  'use strict';

  var reducedMotionQuery = window.matchMedia
    ? window.matchMedia('(prefers-reduced-motion: reduce)')
    : null;

  function prefersReducedMotion() {
    return Boolean(reducedMotionQuery && reducedMotionQuery.matches);
  }

  // Cheerful pastel-festive 2D flat palette matching static/christmas-tree.png
  var PALETTE = [
    '#ffd166', // warm star gold
    '#fef08a', // pale lemon sparkle
    '#ef4444', // christmas red
    '#f87171', // coral red
    '#6eb361', // pastel pine green
    '#a7f3d0', // soft mint ornament
    '#ffffff', // snow white
    '#6366f1'  // cozy bauble indigo
  ];

  var SHAPES = ['star', 'sparkle', 'snowflake', 'pill', 'dot'];

  var canvas = null;
  var ctx = null;
  var dpr = 1;
  var viewW = 0;
  var viewH = 0;
  var particles = [];
  var rafId = 0;
  var lastTs = 0;
  var MAX_PARTICLES = 140;

  function ensureCanvas() {
    if (canvas) return canvas;
    canvas = document.getElementById('festive-burst-canvas');
    if (!canvas) {
      canvas = document.createElement('canvas');
      canvas.id = 'festive-burst-canvas';
      canvas.className = 'festive-burst-canvas';
      canvas.setAttribute('aria-hidden', 'true');
      document.body.appendChild(canvas);
    }
    ctx = canvas.getContext('2d');
    resizeCanvas();
    return canvas;
  }

  function resizeCanvas() {
    if (!canvas || !ctx) return;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    viewW = window.innerWidth;
    viewH = window.innerHeight;
    canvas.width = Math.max(1, Math.floor(viewW * dpr));
    canvas.height = Math.max(1, Math.floor(viewH * dpr));
    canvas.style.width = viewW + 'px';
    canvas.style.height = viewH + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function rand(min, max) {
    return min + Math.random() * (max - min);
  }

  function pick(list) {
    return list[Math.floor(Math.random() * list.length)];
  }

  function spawnBurst(x, y, opts) {
    if (prefersReducedMotion()) return;
    ensureCanvas();
    if (!ctx) return;

    var options = opts || {};
    var count = options.count || 20;
    var speedMin = options.speedMin || 120;
    var speedMax = options.speedMax || 320;
    var lift = options.lift != null ? options.lift : 95;
    var scale = options.scale || 1;

    // Keep total active particles capped for 60fps mobile smoothness
    if (particles.length + count > MAX_PARTICLES) {
      particles.splice(0, Math.max(0, particles.length + count - MAX_PARTICLES));
    }

    for (var i = 0; i < count; i++) {
      var angle = (Math.PI * 2 * i) / count + rand(-0.28, 0.28);
      var speed = rand(speedMin, speedMax);
      var shape = pick(SHAPES);
      var size =
        shape === 'dot'
          ? rand(3.5, 6.2) * scale
          : shape === 'pill'
            ? rand(5.5, 9.5) * scale
            : rand(6.5, 11.5) * scale;

      particles.push({
        x: x + rand(-8, 8),
        y: y + rand(-6, 6),
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - lift,
        gravity: rand(340, 520),
        drag: rand(0.955, 0.978),
        size: size,
        color: pick(PALETTE),
        shape: shape,
        rotation: rand(0, Math.PI * 2),
        vRot: rand(-6.5, 6.5),
        age: 0,
        life: rand(0.58, 0.96)
      });
    }

    if (!rafId) {
      lastTs = performance.now();
      rafId = window.requestAnimationFrame(tick);
    }
  }

  function drawStar(c, r) {
    var inner = r * 0.46;
    c.beginPath();
    for (var i = 0; i < 10; i++) {
      var rad = i % 2 === 0 ? r : inner;
      var a = (i * Math.PI) / 5 - Math.PI / 2;
      var px = Math.cos(a) * rad;
      var py = Math.sin(a) * rad;
      if (i === 0) c.moveTo(px, py);
      else c.lineTo(px, py);
    }
    c.closePath();
    c.fill();
  }

  function drawSparkle(c, r) {
    var k = r * 0.28;
    c.beginPath();
    c.moveTo(0, -r);
    c.quadraticCurveTo(k, -k, r, 0);
    c.quadraticCurveTo(k, k, 0, r);
    c.quadraticCurveTo(-k, k, -r, 0);
    c.quadraticCurveTo(-k, -k, 0, -r);
    c.closePath();
    c.fill();
  }

  function drawSnowflake(c, r) {
    c.lineWidth = Math.max(1.6, r * 0.22);
    c.lineCap = 'round';
    c.beginPath();
    for (var i = 0; i < 3; i++) {
      var a = (i * Math.PI) / 3;
      var dx = Math.cos(a) * r;
      var dy = Math.sin(a) * r;
      c.moveTo(-dx, -dy);
      c.lineTo(dx, dy);
    }
    c.stroke();
  }

  function drawPill(c, r) {
    var w = r * 1.35;
    var h = r * 0.56;
    var rad = h * 0.5;
    c.beginPath();
    c.moveTo(-w / 2 + rad, -h / 2);
    c.lineTo(w / 2 - rad, -h / 2);
    c.arc(w / 2 - rad, 0, rad, -Math.PI / 2, Math.PI / 2);
    c.lineTo(-w / 2 + rad, h / 2);
    c.arc(-w / 2 + rad, 0, rad, Math.PI / 2, -Math.PI / 2);
    c.closePath();
    c.fill();
  }

  function tick(ts) {
    var dt = Math.min(0.05, Math.max(0.004, (ts - lastTs) / 1000));
    lastTs = ts;

    ctx.clearRect(0, 0, viewW, viewH);

    for (var i = particles.length - 1; i >= 0; i--) {
      var p = particles[i];
      p.age += dt;
      if (p.age >= p.life) {
        particles.splice(i, 1);
        continue;
      }

      var damp = Math.pow(p.drag, dt * 60);
      p.vx *= damp;
      p.vy = p.vy * damp + p.gravity * dt;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.rotation += p.vRot * dt;

      var progress = p.age / p.life;
      var alpha = progress < 0.16
        ? progress / 0.16
        : Math.max(0, 1 - (progress - 0.16) / 0.84);
      var popScale = progress < 0.18
        ? 0.55 + (progress / 0.18) * 0.55
        : 1.1 - progress * 0.35;

      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rotation);
      ctx.scale(popScale, popScale);
      ctx.fillStyle = p.color;
      ctx.strokeStyle = p.color;

      if (p.shape === 'star') {
        drawStar(ctx, p.size);
      } else if (p.shape === 'sparkle') {
        drawSparkle(ctx, p.size * 1.05);
      } else if (p.shape === 'snowflake') {
        drawSnowflake(ctx, p.size * 0.88);
      } else if (p.shape === 'pill') {
        drawPill(ctx, p.size);
      } else {
        ctx.beginPath();
        ctx.arc(0, 0, p.size * 0.58, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    if (particles.length > 0) {
      rafId = window.requestAnimationFrame(tick);
    } else {
      rafId = 0;
      ctx.clearRect(0, 0, viewW, viewH);
    }
  }

  function getBurstOrigin(event, el) {
    if (
      event &&
      typeof event.clientX === 'number' &&
      typeof event.clientY === 'number' &&
      (event.clientX > 0 || event.clientY > 0)
    ) {
      return { x: event.clientX, y: event.clientY };
    }
    var rect = el.getBoundingClientRect();
    return {
      x: rect.left + rect.width * 0.5,
      y: rect.top + rect.height * 0.5
    };
  }

  // Selector map: supports both requested class names & existing template classes
  var BIG_BURST_SELECTOR = '.festive-shutter-cta, .primary-christmas-cta, .new-session-btn';
  var SOFT_BURST_SELECTOR =
    '.frame-card, .studio-frame-btn, .result-tab, .tab-btn, .mobile-google-btn, .mobile-continue-btn, .dl-btn';

  function handleInteraction(event) {
    var target = event.target;
    if (!target || typeof target.closest !== 'function') return;

    var bigEl = target.closest(BIG_BURST_SELECTOR);
    if (bigEl && !bigEl.disabled) {
      var bigPos = getBurstOrigin(event, bigEl);
      spawnBurst(bigPos.x, bigPos.y, {
        count: 30,
        speedMin: 150,
        speedMax: 390,
        lift: 130,
        scale: 1.12
      });
      return;
    }

    var softEl = target.closest(SOFT_BURST_SELECTOR);
    if (softEl && !softEl.disabled) {
      var softPos = getBurstOrigin(event, softEl);
      spawnBurst(softPos.x, softPos.y, {
        count: 18,
        speedMin: 105,
        speedMax: 270,
        lift: 88,
        scale: 0.94
      });
    }
  }

  var resizeTimer = 0;
  function handleResize() {
    if (!canvas) return;
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(resizeCanvas, 120);
  }

  function init() {
    document.addEventListener('click', handleInteraction, { passive: true });
    window.addEventListener('resize', handleResize, { passive: true });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }

  // Expose lightweight helper for optional reuse
  window.triggerFestiveBurst = spawnBurst;
})();

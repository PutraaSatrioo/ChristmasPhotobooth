(() => {
  // ---------------------------------------------------------------------------
  // DOM Elements
  // ---------------------------------------------------------------------------
  const snowCanvas = document.getElementById('snow-canvas');
  const video = document.getElementById('camera');
  const trackingVideo = document.getElementById('tracking-camera');
  const handCursor = document.getElementById('hand-cursor');
  const cameraPlaceholder = document.getElementById('camera-placeholder');
  const cameraFlash = document.getElementById('camera-flash');
  const fullscreenHud = document.getElementById('fullscreen-hud');
  const fsCountdown = document.getElementById('fs-countdown');
  const fsShotBadge = document.getElementById('fs-shot-badge');
  const fsPosePrompt = document.getElementById('fs-pose-prompt');
  const liveLookText = document.getElementById('live-look-text');
  const fileInput = document.getElementById('photo-upload');
  const processingModal = document.getElementById('processing-modal');
  const toastEl = document.getElementById('toast');

  const mobileLoginStage = document.getElementById('mobile-login-stage');
  const mirrorStage = document.getElementById('mirror-stage');
  const studioStage = document.getElementById('studio-stage');
  const resultStage = document.getElementById('result-stage');

  function detectMobileDevice() {
    const byWidth = window.matchMedia('(max-width: 900px)').matches;
    const byTouch = window.matchMedia('(pointer: coarse)').matches && window.innerWidth <= 1024;
    const byUA = /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i.test(navigator.userAgent || '');
    return byWidth || byTouch || byUA;
  }
  const isMobile = detectMobileDevice();

  // ---------------------------------------------------------------------------
  // State
  // ---------------------------------------------------------------------------
  const POSE_PROMPTS = [
    'Senyum Natal Terbaikmu!',
    'Gaya Ceria & Peace!',
    'Pose Bebas Paling Seru!',
  ];

  let cameraStream = null;
  let capturedShots = [null, null, null]; // exactly 3 direct slots
  let isCapturing = false;
  let captureAborted = false;
  let loggedInEmail = '';
  let loggedInName = '';
  let mobileLoginPassed = !isMobile;

  let activeStyleId = (window.CHRISTMAS_STYLES && window.CHRISTMAS_STYLES[0]) ? window.CHRISTMAS_STYLES[0].id : 'classic_noel';
  let activeStyleName = (window.CHRISTMAS_STYLES && window.CHRISTMAS_STYLES[0]) ? window.CHRISTMAS_STYLES[0].name : 'Classic Noel';
  let activeStyleFilter = (window.CHRISTMAS_STYLES && window.CHRISTMAS_STYLES[0]) ? window.CHRISTMAS_STYLES[0].css_filter : '';
  let activeFrameId = (window.CHRISTMAS_FRAMES && window.CHRISTMAS_FRAMES[0]) ? window.CHRISTMAS_FRAMES[0].id : '';
  let activeFrameUrl = (window.CHRISTMAS_FRAMES && window.CHRISTMAS_FRAMES[0]) ? window.CHRISTMAS_FRAMES[0].url : '';
  let renderEngine = 'filter'; // 'filter' | 'ai'

  let currentJobId = null;
  let currentResultData = null;
  let currentDriveUrl = '';
  let currentDriveQr = '';
  let currentLocalUrl = '';
  let currentLocalQr = '';
  let activeResultTab = 'frame';
  let isGenerating = false;
  let jobPollTimer = null;
  let bgDrivePollTimer = null;

  let snowEnabled = true;
  let sfxEnabled = true;
  let toastTimer = null;
  let adminPinCache = '';

  // ---------------------------------------------------------------------------
  // Silent Notify (Zero Toast Popups!) & Festive Sound Effects (Web Audio API)
  // ---------------------------------------------------------------------------
  function notify() {
    // Intentionally silent so screen stays 100% clean without toast popups
  }

  let audioCtx = null;
  function getAudioCtx() {
    if (!sfxEnabled) return null;
    if (!audioCtx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (Ctx) audioCtx = new Ctx();
    }
    if (audioCtx && audioCtx.state === 'suspended') {
      audioCtx.resume().catch(() => {});
    }
    return audioCtx;
  }

  function playTone(freq, duration = 0.14, type = 'triangle', volume = 0.13, delay = 0) {
    const ctx = getAudioCtx();
    if (!ctx) return;
    const now = ctx.currentTime + delay;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);
    gain.gain.setValueAtTime(0.001, now);
    gain.gain.exponentialRampToValueAtTime(volume, now + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + duration + 0.02);
  }

  function playCountdownBeep(isFinal = false) {
    playTone(isFinal ? 1046.5 : 783.99, isFinal ? 0.24 : 0.14, 'triangle', 0.14);
  }

  function playShutterSound() {
    playTone(1320, 0.06, 'sine', 0.12, 0);
    playTone(660, 0.09, 'triangle', 0.10, 0.04);
  }

  function playChristmasJingle() {
    const notes = [
      [659.25, 0.00], [659.25, 0.14], [659.25, 0.28],
      [783.99, 0.46], [523.25, 0.60], [587.33, 0.74], [659.25, 0.88],
    ];
    notes.forEach(([f, t]) => playTone(f, 0.18, 'triangle', 0.11, t));
  }

  // ---------------------------------------------------------------------------
  // Layered Snowfall Canvas
  // ---------------------------------------------------------------------------
  const snowCtx = snowCanvas ? snowCanvas.getContext('2d') : null;
  const flakes = [];
  const FLAKE_COUNT = 92;

  function resizeSnow() {
    if (!snowCanvas) return;
    snowCanvas.width = window.innerWidth;
    snowCanvas.height = window.innerHeight;
  }

  function initFlakes() {
    flakes.length = 0;
    for (let i = 0; i < FLAKE_COUNT; i++) {
      flakes.push({
        x: Math.random() * window.innerWidth,
        y: Math.random() * window.innerHeight,
        r: 1.5 + Math.random() * 4.2,
        speedY: 0.45 + Math.random() * 1.35,
        swayAmp: 0.35 + Math.random() * 1.1,
        swayFreq: 0.005 + Math.random() * 0.015,
        phase: Math.random() * Math.PI * 2,
        alpha: 0.38 + Math.random() * 0.56,
        crystal: i % 5 === 0,
        angle: Math.random() * Math.PI * 2,
        spin: (Math.random() - 0.5) * 0.018,
      });
    }
  }

  function drawCrystal(ctx, x, y, r, angle, alpha) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(angle);
    ctx.strokeStyle = `rgba(255, 255, 255, ${alpha})`;
    ctx.lineWidth = 1.25;
    for (let i = 0; i < 6; i++) {
      ctx.rotate(Math.PI / 3);
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(0, -r * 2.1);
      ctx.stroke();
    }
    ctx.restore();
  }

  function tickSnow() {
    if (snowCtx && snowCanvas) {
      snowCtx.clearRect(0, 0, snowCanvas.width, snowCanvas.height);
      if (snowEnabled) {
        for (const f of flakes) {
          f.y += f.speedY;
          f.phase += f.swayFreq;
          f.x += Math.sin(f.phase) * f.swayAmp;
          f.angle += f.spin;
          if (f.y > snowCanvas.height + 14) {
            f.y = -12;
            f.x = Math.random() * snowCanvas.width;
          }
          if (f.x < -16) f.x = snowCanvas.width + 16;
          if (f.x > snowCanvas.width + 16) f.x = -16;

          if (f.crystal) {
            drawCrystal(snowCtx, f.x, f.y, f.r, f.angle, f.alpha);
          } else {
            snowCtx.beginPath();
            snowCtx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
            snowCtx.fillStyle = `rgba(255, 255, 255, ${f.alpha})`;
            snowCtx.fill();
          }
        }
      }
    }
    requestAnimationFrame(tickSnow);
  }

  resizeSnow();
  initFlakes();
  window.addEventListener('resize', resizeSnow);
  requestAnimationFrame(tickSnow);

  document.getElementById('btn-toggle-snow')?.addEventListener('click', (e) => {
    snowEnabled = !snowEnabled;
    e.currentTarget.textContent = snowEnabled ? 'SALJU: ON' : 'SALJU: OFF';
  });

  document.getElementById('btn-toggle-sfx')?.addEventListener('click', (e) => {
    sfxEnabled = !sfxEnabled;
    e.currentTarget.textContent = sfxEnabled ? 'SFX: ON' : 'SFX: OFF';
    if (sfxEnabled) playCountdownBeep(false);
  });

  // ---------------------------------------------------------------------------
  // Stage Switcher & Mobile Google OAuth Login (with Skip!)
  // ---------------------------------------------------------------------------
  function showStage(name) {
    if (mobileLoginStage) mobileLoginStage.hidden = name !== 'mobile-login';
    mirrorStage.hidden = name !== 'mirror';
    studioStage.hidden = name !== 'studio';
    resultStage.hidden = name !== 'result';
    if (name === 'mirror') {
      if (!cameraStream) {
        startCamera();
      } else if (video.paused) {
        video.play().catch(() => {});
      }
    }
  }

  function initMobileGoogleLogin() {
    const googleStartBtn = document.getElementById('btn-mobile-google-start');
    const loginDesc = document.getElementById('mobile-login-desc');
    const emailForm = document.getElementById('mobile-email-form');
    const emailInput = document.getElementById('mobile-email-input');
    const emailErr = document.getElementById('mobile-email-error');
    const submitBtn = document.getElementById('btn-mobile-email-submit');
    const skipBtn = document.getElementById('btn-mobile-skip-login');

    const isValidEmail = (val) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val);

    const syncSubmitState = () => {
      const val = (emailInput?.value || '').trim();
      if (submitBtn) submitBtn.disabled = !isValidEmail(val);
    };

    if (googleStartBtn) {
      googleStartBtn.addEventListener('click', () => {
        googleStartBtn.hidden = true;
        if (loginDesc) {
          loginDesc.textContent = 'Ketik akun Google (email) kamu, lalu tekan Lanjut untuk mulai berfoto.';
        }
        if (emailForm) emailForm.hidden = false;
        syncSubmitState();
        setTimeout(() => emailInput?.focus(), 60);
      });
    }

    if (skipBtn) {
      skipBtn.addEventListener('click', () => {
        loggedInEmail = '';
        loggedInName = '';
        mobileLoginPassed = true;
        showStage('mirror');
      });
    }

    if (emailForm) {
      emailForm.addEventListener('submit', (e) => {
        e.preventDefault();
        const val = (emailInput?.value || '').trim();
        if (!isValidEmail(val)) {
          if (emailErr) emailErr.hidden = false;
          emailInput?.focus();
          return;
        }
        if (emailErr) emailErr.hidden = true;
        loggedInEmail = val;
        loggedInName = val.split('@')[0].slice(0, 32);
        mobileLoginPassed = true;
        showStage('mirror');
      });
    }

    emailInput?.addEventListener('input', () => {
      if (emailErr) emailErr.hidden = true;
      syncSubmitState();
    });

    if (isMobile && !mobileLoginPassed) {
      showStage('mobile-login');
    } else {
      showStage('mirror');
    }
  }

  // ---------------------------------------------------------------------------
  // Camera Initialization (Compatible across iOS Safari, Android Chrome & Desktop!)
  // ---------------------------------------------------------------------------
  async function startCamera() {
    const retryBtn = document.getElementById('camera-retry');
    const title = document.getElementById('camera-status-title');
    const msg = document.getElementById('camera-status-message');
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      if (title) title.textContent = 'Kamera Tidak Tersedia';
      if (msg) msg.textContent = 'Pastikan halaman dibuka lewat HTTPS atau localhost dan izinkan akses kamera.';
      return;
    }

    const constraintFallbacks = [
      { video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false },
      { video: { facingMode: 'user' }, audio: false },
      { video: true, audio: false },
    ];

    let stream = null;
    for (const constraints of constraintFallbacks) {
      try {
        stream = await navigator.mediaDevices.getUserMedia(constraints);
        break;
      } catch (_) {}
    }

    if (stream) {
      cameraStream = stream;
      video.srcObject = cameraStream;
      video.setAttribute('playsinline', '');
      video.setAttribute('webkit-playsinline', '');
      video.muted = true;
      await video.play().catch(() => {});
      video.hidden = false;
      if (cameraPlaceholder) cameraPlaceholder.hidden = true;
      if (retryBtn) retryBtn.hidden = true;
      applyStyleVisuals();

      // Desktop-only persistent MediaPipe Hand Tracking!
      if (!isMobile) {
        if (trackingVideo) {
          trackingVideo.srcObject = cameraStream;
          trackingVideo.play().catch(() => {});
        }
        startDesktopHandTracking();
      }
    } else {
      cameraStream = null;
      if (title) title.textContent = 'Izinkan Akses Kamera';
      if (msg) msg.textContent = 'Ketuk tombol di bawah dan izinkan akses kamera agar Photobooth siap digunakan.';
      if (retryBtn) retryBtn.hidden = false;
    }
  }

  document.getElementById('camera-retry')?.addEventListener('click', startCamera);
  initMobileGoogleLogin();

  // ---------------------------------------------------------------------------
  // Sync Style & Render Engine Across Mirror Stage and Live Strip Studio
  // ---------------------------------------------------------------------------
  function applyStyleVisuals() {
    // Pure classic Christmas photobooth — keep natural crisp camera & photos!
    if (video) video.style.filter = '';
    for (let i = 0; i < 3; i++) {
      const slotImg = document.getElementById(`studio-slot-img-${i}`);
      if (slotImg) slotImg.style.filter = '';
    }
  }

  function setRenderEngine(mode) {
    renderEngine = mode === 'ai' ? 'ai' : 'filter';
    document.querySelectorAll('#mirror-engine-toggle .seg-btn, #studio-engine-toggle .mini-eng-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.engine === renderEngine);
    });
    applyStyleVisuals();
  }

  document.querySelectorAll('#mirror-engine-toggle .seg-btn, #studio-engine-toggle .mini-eng-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      setRenderEngine(btn.dataset.engine);
      notify(renderEngine === 'ai'
        ? 'Mode Pixora AI Natal aktif! Foto akan dilukis ulang bertema Natal.'
        : 'Mode Filter Cepat Natal aktif! Hasil langsung jadi dalam 2 detik.');
    });
  });

  function selectStyle(styleId, styleName, styleFilter) {
    activeStyleId = styleId;
    activeStyleName = styleName;
    activeStyleFilter = styleFilter || '';
    applyStyleVisuals();
  }

  document.querySelectorAll('#dock-styles .look-chip, #studio-style-grid .studio-style-pill').forEach((btn) => {
    btn.addEventListener('click', () => {
      selectStyle(btn.dataset.style, btn.dataset.name, btn.dataset.filter);
    });
  });

  applyStyleVisuals();

  // ---------------------------------------------------------------------------
  // Pure CSS Edge-to-Edge Fullscreen Capture (Zero Browser "Press Esc" Banner!)
  // ---------------------------------------------------------------------------
  async function enterBrowserFullscreen() {
    document.body.classList.add('is-capturing-fullscreen');
  }

  async function exitBrowserFullscreen() {
    document.body.classList.remove('is-capturing-fullscreen');
  }

  function updateFilmstripPreview(activeSlotIdx) {
    document.querySelectorAll('#fs-filmstrip .fs-slot').forEach((slotEl) => {
      const idx = Number(slotEl.dataset.slot);
      const img = slotEl.querySelector('img');
      const shot = capturedShots[idx];
      slotEl.classList.toggle('active-shot', idx === activeSlotIdx);
      slotEl.classList.toggle('filled', !!shot);
      if (shot) {
        img.src = shot.url;
        img.hidden = false;
      } else {
        img.hidden = true;
      }
    });
  }

  function snapFrameFromVideo(slotIndex) {
    return new Promise((resolve, reject) => {
      const canvas = document.getElementById('capture-canvas');
      const srcW = video.videoWidth || 1280;
      const srcH = video.videoHeight || 720;
      const maxW = 1440;
      const scale = srcW > maxW ? maxW / srcW : 1;
      canvas.width = Math.round(srcW * scale);
      canvas.height = Math.round(srcH * scale);
      const ctx = canvas.getContext('2d');
      ctx.setTransform(-1, 0, 0, 1, canvas.width, 0);
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      canvas.toBlob((blob) => {
        if (!blob) return reject(new Error('Gagal menangkap foto dari kamera.'));
        resolve({
          blob,
          url: URL.createObjectURL(blob),
          name: `pose_${slotIndex + 1}.jpg`,
        });
      }, 'image/jpeg', 0.93);
    });
  }

  async function startFullscreenCapture(singleRetakeIndex = null) {
    if (isCapturing) return;
    if (!cameraStream) {
      notify('Kamera belum aktif. Izinkan kamera atau klik "Unggah 3 Foto".');
      startCamera();
      return;
    }

    isCapturing = true;
    captureAborted = false;
    const slotsToShoot = singleRetakeIndex === null ? [0, 1, 2] : [singleRetakeIndex];

    if (singleRetakeIndex === null) {
      capturedShots.forEach((s) => { if (s) URL.revokeObjectURL(s.url); });
      capturedShots = [null, null, null];
    }

    showStage('mirror');
    fullscreenHud.hidden = false;
    await enterBrowserFullscreen();
    await new Promise((r) => setTimeout(r, 380));

    try {
      for (const slotIdx of slotsToShoot) {
        if (captureAborted) break;
        updateFilmstripPreview(slotIdx);
        fsShotBadge.textContent = singleRetakeIndex === null
          ? `POSE ${slotIdx + 1} / 3`
          : `FOTO ULANG POSE ${slotIdx + 1}`;
        fsPosePrompt.textContent = POSE_PROMPTS[slotIdx] || 'Tersenyum ke Kamera!';

        for (const num of ['3', '2', '1']) {
          if (captureAborted) break;
          fsCountdown.textContent = num;
          fsCountdown.hidden = false;
          fsCountdown.style.animation = 'none';
          void fsCountdown.offsetWidth;
          fsCountdown.style.animation = '';
          playCountdownBeep(num === '1');
          await new Promise((r) => setTimeout(r, 920));
        }
        fsCountdown.hidden = true;
        if (captureAborted) break;

        const shotObj = await snapFrameFromVideo(slotIdx);
        if (capturedShots[slotIdx]) URL.revokeObjectURL(capturedShots[slotIdx].url);
        capturedShots[slotIdx] = shotObj;

        playShutterSound();
        cameraFlash.classList.remove('active');
        void cameraFlash.offsetWidth;
        cameraFlash.classList.add('active');
        updateFilmstripPreview(-1);

        await new Promise((r) => setTimeout(r, 620));
        cameraFlash.classList.remove('active');
      }

      fullscreenHud.hidden = true;
      await exitBrowserFullscreen();

      if (!captureAborted && capturedShots.every(Boolean)) {
        openLiveStripStudio();
      } else if (singleRetakeIndex !== null && capturedShots.every(Boolean)) {
        openLiveStripStudio();
      }
    } catch (err) {
      fullscreenHud.hidden = true;
      await exitBrowserFullscreen();
      notify(err.message || 'Gagal mengambil foto.');
    } finally {
      isCapturing = false;
      fsCountdown.hidden = true;
    }
  }

  document.getElementById('btn-start-shoot')?.addEventListener('click', () => startFullscreenCapture(null));
  document.getElementById('btn-cancel-capture')?.addEventListener('click', () => {
    captureAborted = true;
  });

  // Spacebar shortcut on mirror stage to start fullscreen shoot immediately; Ctrl+Shift+A opens Admin
  window.addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.shiftKey && (e.key === 'A' || e.key === 'a')) {
      e.preventDefault();
      openAdminModal();
      return;
    }
    if (e.code === 'Space' && !mirrorStage.hidden && !isCapturing && document.getElementById('admin-modal').hidden) {
      if (['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName)) return;
      e.preventDefault();
      startFullscreenCapture(null);
    }
    if (e.key === 'Escape' && isCapturing) {
      captureAborted = true;
    }
  });

  // Upload 3 Photos Fallback
  document.getElementById('btn-upload-3')?.addEventListener('click', () => {
    if (isCapturing) return;
    fileInput.value = '';
    fileInput.click();
  });

  fileInput?.addEventListener('change', () => {
    const files = Array.from(fileInput.files || []).slice(0, 3);
    if (files.length !== 3) {
      notify(`Pilih tepat 3 foto sekaligus untuk Photostrip Natal (terpilih: ${files.length}).`);
      return;
    }
    capturedShots.forEach((s) => { if (s) URL.revokeObjectURL(s.url); });
    capturedShots = files.map((file, idx) => ({
      blob: file,
      url: URL.createObjectURL(file),
      name: file.name || `upload_${idx + 1}.jpg`,
    }));
    openLiveStripStudio();
  });

  // ---------------------------------------------------------------------------
  // Stage 2: Interactive Live Christmas Strip Studio (Dynamic Strip + Collage Layout!)
  // ---------------------------------------------------------------------------
  function applyActiveFrameLayout() {
    const canvasEl = document.getElementById('live-strip-canvas');
    const overlay = document.getElementById('live-strip-frame-overlay');
    const frames = window.CHRISTMAS_FRAMES || [];
    const meta = frames.find((f) => f.id === activeFrameId) || frames[0];
    if (!meta) return;

    if (overlay && meta.url) overlay.src = meta.url;
    if (canvasEl && meta.width && meta.height) {
      canvasEl.style.aspectRatio = `${meta.width} / ${meta.height}`;
      canvasEl.classList.toggle('is-wide-collage', (meta.width / meta.height) > 0.52);
    }
    if (Array.isArray(meta.slots) && meta.slots.length === 3) {
      meta.slots.forEach((slot, idx) => {
        const slotBtn = document.querySelector(`.strip-slot-btn[data-retake-slot="${idx}"]`);
        if (!slotBtn) return;
        slotBtn.style.left = `${slot.leftPct}%`;
        slotBtn.style.top = `${slot.topPct}%`;
        slotBtn.style.width = `${slot.widthPct}%`;
        slotBtn.style.height = `${slot.heightPct}%`;
      });
    }
  }

  function openLiveStripStudio() {
    for (let i = 0; i < 3; i++) {
      const img = document.getElementById(`studio-slot-img-${i}`);
      if (img && capturedShots[i]) {
        img.src = capturedShots[i].url;
        img.style.filter = activeStyleFilter || '';
      }
    }
    applyActiveFrameLayout();
    showStage('studio');
  }

  // Click any of the 3 slots on the live photostrip -> Retake just that 1 pose in Fullscreen!
  document.querySelectorAll('.strip-slot-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const slotIdx = Number(btn.dataset.retakeSlot);
      if (Number.isInteger(slotIdx)) {
        startFullscreenCapture(slotIdx);
      }
    });
  });

  // Live Frame Swapper
  document.querySelectorAll('#studio-frame-grid .studio-frame-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('#studio-frame-grid .studio-frame-btn').forEach((b) => b.classList.remove('selected'));
      btn.classList.add('selected');
      activeFrameId = btn.dataset.frameId || '';
      activeFrameUrl = btn.dataset.frameUrl || '';
      applyActiveFrameLayout();
    });
  });

  document.getElementById('btn-studio-retake-all')?.addEventListener('click', () => {
    showStage('mirror');
  });

  // ---------------------------------------------------------------------------
  // Submit Final Strip -> Pixora AI / Filter -> Pixora Google Drive QR
  // ---------------------------------------------------------------------------
  function setProcessingProgress(pct, phaseText) {
    const bar = document.getElementById('progress-bar');
    const pctEl = document.getElementById('processing-pct');
    const phaseEl = document.getElementById('processing-phase');
    if (bar) bar.style.width = `${Math.min(100, Math.max(0, pct))}%`;
    if (pctEl) pctEl.textContent = `${Math.round(pct)}%`;
    if (phaseEl && phaseText) phaseEl.textContent = phaseText;
  }

  const JOB_POLL_TIMEOUT_MS = 120000;
  const JOB_POLL_MAX_NET_ERRORS = 8;

  function getAdaptivePollInterval(status, attempt, queuePosition) {
    if (status === 'queued') {
      if (Number(queuePosition) > 3 || attempt >= 15) return 1000;
      if (Number(queuePosition) > 1 || attempt >= 6) return 850;
      return 700;
    }
    if (attempt >= 25) return 1000;
    if (attempt >= 10) return 800;
    return 650;
  }

  document.getElementById('btn-generate-final')?.addEventListener('click', async () => {
    if (isGenerating) return;
    if (!capturedShots.every(Boolean)) {
      notify('Pastikan ketiga pose sudah terisi.');
      return;
    }

    isGenerating = true;
    clearTimeout(jobPollTimer);
    clearTimeout(bgDrivePollTimer);
    setProcessingProgress(10, 'Menyiapkan foto Natalmu...');
    processingModal.hidden = false;

    try {
      const form = new FormData();
      capturedShots.forEach((shot, idx) => {
        form.append('photos', shot.blob, shot.name || `pose_${idx + 1}.jpg`);
      });
      if (activeFrameId) form.append('frame', activeFrameId);
      if (loggedInName) form.append('guest_name', loggedInName);
      if (loggedInEmail) form.append('guest_email', loggedInEmail);
      form.append('client_mode', isMobile ? 'mobile' : 'desktop');

      const res = await fetch('/api/captures', { method: 'POST', body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Gagal memproses foto.');

      currentJobId = data.job_id;
      if (data.status === 'done') {
        isGenerating = false;
        showCompletedResult(data.job_id, data);
      } else {
        if (data.status === 'queued' && Number(data.queue_position) > 1) {
          setProcessingProgress(12, `Antrean #${data.queue_position} — sebentar ya...`);
        }
        pollJob(data.job_id);
      }
    } catch (err) {
      isGenerating = false;
      processingModal.hidden = true;
      notify(err.message || 'Gagal memproses Photostrip Natal.');
    }
  });

  async function pollJob(jobId, pollState = null) {
    const state = pollState || { startedAt: Date.now(), attempt: 0, netErrors: 0 };
    if (!jobId || jobId !== currentJobId) {
      isGenerating = false;
      return;
    }

    if ((Date.now() - state.startedAt) >= JOB_POLL_TIMEOUT_MS) {
      isGenerating = false;
      processingModal.hidden = true;
      notify('Waktu tunggu pemrosesan habis. Silakan coba lagi.');
      return;
    }

    try {
      const res = await fetch(`/api/jobs/${jobId}`, { cache: 'no-store' });
      if (res.status === 429 || res.status === 502 || res.status === 503 || res.status === 504) {
        const transientErr = new Error(`HTTP ${res.status}`);
        transientErr.transient = true;
        throw transientErr;
      }
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Sesi tidak ditemukan.');
      if (jobId !== currentJobId) {
        isGenerating = false;
        return;
      }

      state.netErrors = 0;
      state.attempt += 1;

      if (data.status === 'queued') {
        const qPos = Number(data.queue_position || 0);
        if (qPos > 1) {
          setProcessingProgress(12, `Antrean #${qPos} — sebentar ya...`);
        } else {
          setProcessingProgress(15, 'Menyiapkan foto Natalmu...');
        }
        const delay = getAdaptivePollInterval('queued', state.attempt, qPos);
        jobPollTimer = setTimeout(() => pollJob(jobId, state), delay);
        return;
      }

      if (data.status === 'processing') {
        const phaseText = (data.phase && !String(data.phase).includes('%'))
          ? data.phase
          : 'Menyusun foto Natal...';
        setProcessingProgress(data.progress || 25, phaseText);
        const delay = getAdaptivePollInterval('processing', state.attempt, 0);
        jobPollTimer = setTimeout(() => pollJob(jobId, state), delay);
        return;
      }

      if (data.status === 'error') {
        throw new Error(data.error || 'Pemrosesan foto gagal.');
      }

      if (data.status === 'done') {
        isGenerating = false;
        setProcessingProgress(100, 'Selesai! Selamat Natal!');
        jobPollTimer = setTimeout(() => showCompletedResult(jobId, data), 240);
        return;
      }

      const delay = getAdaptivePollInterval(data.status, state.attempt, 0);
      jobPollTimer = setTimeout(() => pollJob(jobId, state), delay);
    } catch (err) {
      if (jobId !== currentJobId) {
        isGenerating = false;
        return;
      }
      const isTransient = Boolean(err && (err.transient || err instanceof TypeError));
      if (isTransient && state.netErrors < JOB_POLL_MAX_NET_ERRORS && (Date.now() - state.startedAt) < JOB_POLL_TIMEOUT_MS) {
        state.netErrors += 1;
        jobPollTimer = setTimeout(() => pollJob(jobId, state), 1000);
        return;
      }
      isGenerating = false;
      processingModal.hidden = true;
      notify((err && err.message) || 'Terjadi kesalahan saat memeriksa hasil.');
    }
  }

  // ---------------------------------------------------------------------------
  // Stage 3: Celebration Result & Instant Hero QR Code
  // ---------------------------------------------------------------------------
  function switchResultTab(tab) {
    if (!currentResultData) return;
    activeResultTab = tab;
    document.querySelectorAll('#showcase-tabs .tab-btn').forEach((b) => {
      b.classList.toggle('active', b.dataset.tab === tab);
    });
    const img = document.getElementById('result-active-img');
    const dlBtn = document.getElementById('btn-download-active');
    const dlLabel = document.getElementById('btn-download-label');
    if (tab === 'gif') {
      if (img && currentResultData.gif_url) img.src = currentResultData.gif_url;
      if (dlBtn && currentResultData.gif_url) {
        dlBtn.href = currentResultData.gif_url;
        dlBtn.download = 'christmas-loop.gif';
      }
      if (dlLabel) dlLabel.textContent = 'UNDUH GIF';
    } else {
      if (img && currentResultData.frame_url) img.src = currentResultData.frame_url;
      if (dlBtn && currentResultData.frame_url) {
        dlBtn.href = currentResultData.frame_url;
        dlBtn.download = 'christmas-frame.jpg';
      }
      if (dlLabel) dlLabel.textContent = 'UNDUH FOTO';
    }
  }

  document.querySelectorAll('#showcase-tabs .tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => switchResultTab(btn.dataset.tab));
  });

  // Direct Share to Instagram (Web Share API Level 2 on iOS/Android + clean download fallback)
  async function shareActiveToInstagram() {
    if (!currentResultData) return;
    const shareBtn = document.getElementById('btn-share-ig');
    const origHtml = shareBtn ? shareBtn.innerHTML : '';
    if (shareBtn) shareBtn.disabled = true;

    try {
      // Photostrip/Frame otomatis menggunakan versi 1080x1920 dengan background blur agar pas untuk IG Story!
      const isGif = activeResultTab === 'gif';
      const targetUrl = isGif
        ? currentResultData.gif_url
        : (currentResultData.story_url || currentResultData.frame_url);
      if (!targetUrl) return;
      const filename = isGif ? 'christmas-loop.gif' : 'christmas-story.jpg';
      const mimeType = isGif ? 'image/gif' : 'image/jpeg';

      const resp = await fetch(targetUrl);
      if (!resp.ok) throw new Error('Gagal memuat hasil foto.');
      const blob = await resp.blob();
      const file = new File([blob], filename, { type: mimeType });

      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({
          files: [file],
          title: 'Christmas Photobooth 2026',
          text: 'Merry Christmas 2026!',
        });
        notify('Pilih Instagram Stories atau Feed untuk membagikan fotomu!');
        return;
      }

      // Fallback for browsers without Web Share file support (e.g., Desktop or some WebViews)
      const dlLink = document.createElement('a');
      dlLink.href = URL.createObjectURL(blob);
      dlLink.download = filename;
      document.body.appendChild(dlLink);
      dlLink.click();
      dlLink.remove();
      setTimeout(() => URL.revokeObjectURL(dlLink.href), 5000);

      const isMobileUA = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '');
      if (isMobileUA) {
        notify('Foto tersimpan! Membuka Instagram...');
        setTimeout(() => { window.location.href = 'instagram://story-camera'; }, 450);
      } else {
        notify('Foto tersimpan ke perangkat! Siap diunggah ke Instagram.');
      }
    } catch (err) {
      if (err && err.name === 'AbortError') return; // user cancelled share sheet
      notify('Ketuk tombol UNDUH untuk simpan foto lalu bagikan ke Instagram.');
    } finally {
      if (shareBtn) {
        shareBtn.disabled = false;
        if (origHtml) shareBtn.innerHTML = origHtml;
      }
    }
  }

  document.getElementById('btn-share-ig')?.addEventListener('click', shareActiveToInstagram);

  // Mobile 1-Frame QR Overlay Drawer Toggle
  document.getElementById('btn-mobile-open-qr')?.addEventListener('click', () => {
    document.getElementById('result-qr-card')?.classList.add('is-mobile-open');
  });
  document.getElementById('btn-mobile-close-qr')?.addEventListener('click', () => {
    document.getElementById('result-qr-card')?.classList.remove('is-mobile-open');
  });

  function isDriveUploadPending(state) {
    return ['queued', 'queued_background', 'uploading', 'uploading_background'].includes(state);
  }

  function renderHeroQr(uploadState = '') {
    const loading = document.getElementById('qr-hero-loading');
    const img = document.getElementById('qr-hero-img');
    const badge = document.getElementById('qr-hero-badge');
    const sub = document.getElementById('qr-hero-sub');
    const link = document.getElementById('qr-hero-link');
    const alertBox = document.getElementById('qr-hero-alert');
    const retryBtn = document.getElementById('btn-retry-drive');
    const pendingDrive = isDriveUploadPending(uploadState);

    if (currentDriveQr) {
      if (loading) loading.hidden = true;
      if (img) {
        img.src = currentDriveQr;
        img.hidden = false;
      }
      if (badge) badge.textContent = 'GOOGLE DRIVE · SCAN QR';
      if (sub) sub.textContent = 'Arahkan kamera HP untuk langsung membuka folder Google Drive berisi semua hasil foto Natalmu.';
      if (link && currentDriveUrl) {
        link.href = currentDriveUrl;
        link.textContent = 'Buka Folder Google Drive ↗';
        link.hidden = false;
      }
      if (alertBox) alertBox.hidden = true;
      if (retryBtn) retryBtn.hidden = true;
    } else if (currentLocalQr) {
      if (loading) loading.hidden = true;
      if (img) {
        img.src = currentLocalQr;
        img.hidden = false;
      }
      if (badge) badge.textContent = pendingDrive ? 'QR LOKAL · DRIVE DI ANTREAN' : 'QR UNDUH WI-FI LOKAL';
      if (sub) {
        sub.textContent = pendingDrive
          ? 'Foto siap diunduh langsung! Upload Google Drive sedang berjalan di latar belakang.'
          : 'Scan QR di jaringan Wi-Fi yang sama untuk unduh ke HP, atau klik coba unggah Drive lagi.';
      }
      if (link && currentLocalUrl) {
        link.href = currentLocalUrl;
        link.textContent = 'Buka Halaman Unduh Lokal ↗';
        link.hidden = false;
      }
      if (retryBtn) retryBtn.hidden = pendingDrive;
    } else {
      if (loading) loading.hidden = false;
      if (img) img.hidden = true;
      if (retryBtn) retryBtn.hidden = true;
    }
  }

  function updateBgDriveStatus(state, note) {
    const box = document.getElementById('qr-bg-status');
    const txt = document.getElementById('qr-bg-text');
    if (!box || !txt) return;
    if (!note || state === 'idle') {
      box.hidden = true;
      return;
    }
    txt.textContent = note;
    box.classList.toggle('is-complete', state === 'complete');
    box.hidden = false;
  }

  function pollBackgroundDriveUpload(jobId, startedAt = Date.now()) {
    clearTimeout(bgDrivePollTimer);
    if (!jobId || jobId !== currentJobId) return;
    if ((Date.now() - startedAt) >= 180000) return;
    bgDrivePollTimer = setTimeout(async () => {
      if (jobId !== currentJobId) return;
      try {
        const res = await fetch(`/api/jobs/${jobId}`, { cache: 'no-store' });
        if (!res.ok) return;
        const data = await res.json();
        if (jobId !== currentJobId) return;

        if (data.drive_url && data.drive_url !== currentDriveUrl) {
          currentDriveUrl = data.drive_url;
          if (currentResultData) currentResultData.drive_url = data.drive_url;
        }
        if (data.qr_base64 && !currentDriveQr) {
          currentDriveUrl = data.drive_url || currentDriveUrl;
          currentDriveQr = data.qr_base64;
          if (currentResultData) {
            currentResultData.drive_url = currentDriveUrl;
            currentResultData.qr_base64 = currentDriveQr;
          }
          renderHeroQr(data.drive_upload_state);
        } else if (!currentDriveQr && !isDriveUploadPending(data.drive_upload_state)) {
          renderHeroQr(data.drive_upload_state);
        }
        updateBgDriveStatus(data.drive_upload_state, data.drive_upload_note);

        if (data.drive_error && !currentDriveQr && !isDriveUploadPending(data.drive_upload_state)) {
          const alertBox = document.getElementById('qr-hero-alert');
          if (alertBox) {
            alertBox.textContent = data.drive_error;
            alertBox.hidden = false;
          }
        }

        if (isDriveUploadPending(data.drive_upload_state)) {
          pollBackgroundDriveUpload(jobId, startedAt);
        }
      } catch (_) {
        if (jobId === currentJobId && (Date.now() - startedAt) < 180000) {
          pollBackgroundDriveUpload(jobId, startedAt);
        }
      }
    }, 1500);
  }

  function showCompletedResult(jobId, data) {
    isGenerating = false;
    processingModal.hidden = true;
    clearTimeout(jobPollTimer);
    clearTimeout(bgDrivePollTimer);
    currentJobId = jobId;
    currentResultData = data;
    currentDriveUrl = data.drive_url || '';
    currentDriveQr = data.qr_base64 || '';
    currentLocalUrl = data.local_url || '';
    currentLocalQr = data.local_qr_base64 || '';

    const zipBtn = document.getElementById('btn-download-zip');
    if (zipBtn) {
      if (data.zip_url) {
        zipBtn.href = data.zip_url;
        zipBtn.hidden = false;
      } else {
        zipBtn.hidden = true;
      }
    }

    const noteEl = document.getElementById('result-engine-note');
    if (noteEl) noteEl.hidden = true;

    const alertBox = document.getElementById('qr-hero-alert');
    if (alertBox) {
      if (data.drive_error && !currentDriveQr && !isDriveUploadPending(data.drive_upload_state)) {
        alertBox.textContent = data.drive_error;
        alertBox.hidden = false;
      } else {
        alertBox.hidden = true;
      }
    }

    switchResultTab('frame');
    renderHeroQr(data.drive_upload_state);
    updateBgDriveStatus(data.drive_upload_state, data.drive_upload_note);
    showStage('result');
    playChristmasJingle();

    if (isDriveUploadPending(data.drive_upload_state)) {
      pollBackgroundDriveUpload(jobId);
    }
  }

  document.getElementById('btn-retry-drive')?.addEventListener('click', async () => {
    if (!currentJobId) return;
    const loading = document.getElementById('qr-hero-loading');
    const img = document.getElementById('qr-hero-img');
    const alertBox = document.getElementById('qr-hero-alert');
    loading.hidden = false;
    img.hidden = true;
    alertBox.hidden = true;
    try {
      const res = await fetch(`/api/jobs/${currentJobId}/upload-drive`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ drive_url: currentDriveUrl }),
      });
      const data = await res.json();
      if (data.success && data.qr_base64) {
        currentDriveUrl = data.drive_url || '';
        currentDriveQr = data.qr_base64;
        renderHeroQr();
        notify('Berhasil diunggah ke Google Drive!');
      } else {
        if (data.local_qr_base64) {
          currentLocalQr = data.local_qr_base64;
          currentLocalUrl = data.local_url || '';
        }
        renderHeroQr();
        alertBox.textContent = data.message || data.error || 'Upload Google Drive gagal.';
        alertBox.hidden = false;
      }
    } catch (err) {
      renderHeroQr();
      alertBox.textContent = err.message || 'Gagal menghubungi server upload Drive.';
      alertBox.hidden = false;
    }
  });

  document.getElementById('btn-send-email')?.addEventListener('click', async () => {
    const inp = document.getElementById('result-late-email');
    const statusEl = document.getElementById('email-sent-status');
    const email = (inp?.value || '').trim();
    if (!email || !email.includes('@')) {
      notify('Masukkan alamat email yang valid.');
      return;
    }
    const btn = document.getElementById('btn-send-email');
    btn.disabled = true;
    btn.textContent = '...';
    try {
      const res = await fetch(`/api/jobs/${currentJobId}/send-email`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email,
          guest_name: currentResultData?.guest_name || 'Sobat Natal',
          drive_url: currentDriveUrl,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.success) throw new Error(data.error || 'Gagal mengirim email.');
      if (data.drive_url) currentDriveUrl = data.drive_url;
      if (data.qr_base64) {
        currentDriveQr = data.qr_base64;
        renderHeroQr();
      }
      statusEl.textContent = `Berhasil terkirim ke ${email}!`;
      statusEl.hidden = false;
      notify(`Link Google Drive terkirim ke ${email}!`);
    } catch (err) {
      notify(err.message || 'Gagal mengirim email.');
    } finally {
      btn.disabled = false;
      btn.textContent = 'KIRIM';
    }
  });

  // Start New Session -> Directly back to Live Camera Mirror!
  document.getElementById('btn-new-session')?.addEventListener('click', () => {
    isGenerating = false;
    clearTimeout(jobPollTimer);
    clearTimeout(bgDrivePollTimer);
    document.getElementById('result-qr-card')?.classList.remove('is-mobile-open');
    capturedShots.forEach((s) => { if (s) URL.revokeObjectURL(s.url); });
    capturedShots = [null, null, null];
    currentJobId = null;
    currentResultData = null;
    currentDriveUrl = '';
    currentDriveQr = '';
    currentLocalUrl = '';
    currentLocalQr = '';
    const nInp = document.getElementById('studio-guest-name');
    const eInp = document.getElementById('studio-guest-email');
    if (nInp) nInp.value = '';
    if (eInp) eInp.value = '';
    showStage('mirror');
    notify('Siap untuk sesi foto Natal berikutnya!');
  });

  // ---------------------------------------------------------------------------
  // Desktop-Only MediaPipe Hand Tracking (Virtual Cursor + Pinch-to-Click)
  // ---------------------------------------------------------------------------
  let mediaPipeStarted = false;
  let isPinching = false;
  let pinchCooldown = false;
  let cursorX = window.innerWidth / 2;
  let cursorY = window.innerHeight / 2;

  function loadMediaPipeScripts() {
    if (isMobile || document.getElementById('mp-hands-script')) return;
    const s = document.createElement('script');
    s.id = 'mp-hands-script';
    s.src = 'https://cdn.jsdelivr.net/npm/@mediapipe/hands/hands.js';
    s.crossOrigin = 'anonymous';
    document.head.appendChild(s);
  }

  function triggerPinchClick(x, y) {
    if (pinchCooldown) return;
    pinchCooldown = true;
    setTimeout(() => { pinchCooldown = false; }, 380);

    const el = document.elementFromPoint(x, y);
    if (!el) return;
    const clickable = el.closest('button, a, input, [role="button"]');
    const target = clickable || el;

    const evtInit = { bubbles: true, cancelable: true, view: window, clientX: x, clientY: y };
    target.dispatchEvent(new MouseEvent('mousedown', evtInit));
    target.dispatchEvent(new MouseEvent('mouseup', evtInit));
    if (clickable) {
      clickable.click();
      clickable.style.transform = 'scale(0.95)';
      setTimeout(() => { clickable.style.transform = ''; }, 160);
    } else {
      target.dispatchEvent(new MouseEvent('click', evtInit));
    }
  }

  function onHandResults(results) {
    if (isCapturing || (processingModal && !processingModal.hidden)) {
      if (handCursor) handCursor.style.display = 'none';
      document.body.classList.remove('hand-control-active');
      return;
    }

    if (!results.multiHandLandmarks || results.multiHandLandmarks.length === 0) {
      isPinching = false;
      if (handCursor) {
        handCursor.style.display = 'none';
        handCursor.classList.remove('pinching');
      }
      document.body.classList.remove('hand-control-active');
      return;
    }

    document.body.classList.add('hand-control-active');
    const lm = results.multiHandLandmarks[0];
    const thumbTip = lm[4];
    const indexTip = lm[8];
    const dist = Math.hypot(thumbTip.x - indexTip.x, thumbTip.y - indexTip.y);
    const pinchNow = dist < 0.072;

    if (pinchNow && !isPinching) {
      isPinching = true;
      if (handCursor) handCursor.classList.add('pinching');
      triggerPinchClick(cursorX, cursorY);
    } else if (!pinchNow && isPinching) {
      isPinching = false;
      if (handCursor) handCursor.classList.remove('pinching');
    }

    if (!pinchNow) {
      const clamp01 = (v) => Math.max(0, Math.min(1, v));
      const normX = clamp01((indexTip.x - 0.06) / 0.88);
      const normY = clamp01((indexTip.y - 0.06) / 0.88);
      const rawX = (1 - normX) * window.innerWidth; // mirrored webcam
      const rawY = normY * window.innerHeight;
      cursorX += (rawX - cursorX) * 0.24;
      cursorY += (rawY - cursorY) * 0.24;
    }

    if (handCursor) {
      handCursor.style.display = 'block';
      handCursor.style.left = `${cursorX}px`;
      handCursor.style.top = `${cursorY}px`;
    }
  }

  function startDesktopHandTracking() {
    if (isMobile || mediaPipeStarted) return;
    mediaPipeStarted = true;
    loadMediaPipeScripts();

    function tryInit() {
      if (typeof window.Hands === 'undefined') {
        setTimeout(tryInit, 400);
        return;
      }
      try {
        const hands = new window.Hands({
          locateFile: (file) => `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${file}`,
        });
        hands.setOptions({
          maxNumHands: 1,
          modelComplexity: 0,
          minDetectionConfidence: 0.55,
          minTrackingConfidence: 0.5,
        });
        hands.onResults(onHandResults);

        let lastSentAt = 0;
        let isBusy = false;
        const minIntervalMs = /Mac|Macintosh/i.test(navigator.platform || '') ? 80 : 66;

        async function pump(now) {
          const paused =
            document.hidden ||
            isCapturing ||
            (processingModal && !processingModal.hidden);
          if (!paused && !isBusy && (now - lastSentAt) >= minIntervalMs) {
            const src = (trackingVideo && trackingVideo.readyState >= 2 && !trackingVideo.paused)
              ? trackingVideo
              : (video && video.readyState >= 2 && !video.paused ? video : null);
            if (src) {
              isBusy = true;
              lastSentAt = now;
              try {
                await hands.send({ image: src });
              } catch (_) {} finally {
                isBusy = false;
              }
            }
          }
          requestAnimationFrame(pump);
        }
        requestAnimationFrame(pump);
      } catch (_) {}
    }

    tryInit();
  }

  // ---------------------------------------------------------------------------
  // Admin Modal (Pixora API & Google Drive Override)
  // ---------------------------------------------------------------------------
  const adminModal = document.getElementById('admin-modal');
  const adminPinGate = document.getElementById('admin-pin-gate');
  const adminForm = document.getElementById('admin-config-form');
  const adminPinInput = document.getElementById('admin-pin-input');
  const adminPinError = document.getElementById('admin-pin-error');

  function openAdminModal() {
    adminModal.hidden = false;
    adminPinError.hidden = true;
    if (adminPinCache) {
      loadAdminConfig(adminPinCache);
    } else {
      adminPinGate.hidden = false;
      adminForm.hidden = true;
      adminPinInput.value = '';
      adminPinInput.focus();
    }
  }

  document.getElementById('admin-open-btn')?.addEventListener('click', openAdminModal);

  document.getElementById('admin-close-btn')?.addEventListener('click', () => {
    adminModal.hidden = true;
  });

  async function loadAdminConfig(pin) {
    try {
      const res = await fetch('/api/admin/config', { headers: { 'x-admin-pin': pin } });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        adminPinCache = '';
        adminPinError.textContent = data.error || 'PIN Admin salah.';
        adminPinError.hidden = false;
        adminPinGate.hidden = false;
        adminForm.hidden = true;
        return;
      }
      adminPinCache = pin;
      adminPinGate.hidden = true;
      adminForm.hidden = false;
      document.getElementById('admin-drive-status-text').textContent = data.drive_status?.label || '—';
      document.getElementById('admin-ai-status-text').textContent = data.ai_status?.configured ? 'Siap' : 'Offline / Belum Ada Key';
      document.getElementById('admin-gas-url').value = data.config?.GAS_WEBHOOK_URL || '';
      document.getElementById('admin-folder-id').value = data.config?.GDRIVE_FOLDER_ID || '';
      document.getElementById('admin-bifrost-url').value = data.config?.BIFROST_API_URL || '';
      document.getElementById('admin-colab-url').value = data.config?.IMAGE_API_URL || '';
    } catch (_) {
      adminPinError.textContent = 'Gagal memuat konfigurasi.';
      adminPinError.hidden = false;
    }
  }

  document.getElementById('admin-pin-submit')?.addEventListener('click', () => {
    loadAdminConfig((adminPinInput?.value || '').trim());
  });
  adminPinInput?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') loadAdminConfig((adminPinInput?.value || '').trim());
  });

  adminForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {
      GAS_WEBHOOK_URL: document.getElementById('admin-gas-url').value.trim(),
      GDRIVE_FOLDER_ID: document.getElementById('admin-folder-id').value.trim(),
      BIFROST_API_URL: document.getElementById('admin-bifrost-url').value.trim(),
      IMAGE_API_URL: document.getElementById('admin-colab-url').value.trim(),
    };
    try {
      const res = await fetch('/api/admin/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-admin-pin': adminPinCache },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.error || 'Gagal menyimpan pengaturan.');
      const pill = document.getElementById('drive-status-pill');
      if (pill && data.drive_status) {
        pill.innerHTML = `<i class="dot ${data.drive_status.configured ? 'is-on' : ''}"></i><span>${
          data.drive_status.configured ? 'DRIVE AKTIF' : 'QR LOKAL'
        }</span>`;
      }
      notify('Pengaturan Pixora & Google Drive tersimpan!');
      adminModal.hidden = true;
    } catch (err) {
      notify(err.message || 'Gagal menyimpan pengaturan.');
    }
  });
})();

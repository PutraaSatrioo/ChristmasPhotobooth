(() => {
  // ---------------------------------------------------------------------------
  // DOM References
  // ---------------------------------------------------------------------------
  const snowCanvas = document.getElementById('snow-canvas');
  const video = document.getElementById('camera');
  const welcomeCameraFrame = document.getElementById('welcome-camera-frame');
  const welcomeCameraPlaceholder = document.getElementById('welcome-camera-placeholder');
  const cameraFrame = document.getElementById('camera-frame');
  const cameraPlaceholder = document.getElementById('camera-placeholder');
  const uploadPreview = document.getElementById('upload-preview');
  const cameraFlash = document.getElementById('camera-flash');
  const countdown = document.getElementById('countdown');
  const shotCounter = document.getElementById('shot-counter');
  const guestGreeting = document.getElementById('guest-greeting');
  const viewportStyleBadge = document.getElementById('viewport-style-badge');
  const fileInput = document.getElementById('photo-upload');
  const processingModal = document.getElementById('processing');
  const toastEl = document.getElementById('toast');

  // ---------------------------------------------------------------------------
  // State
  // ---------------------------------------------------------------------------
  const maxPhotos = 5;
  const framePhotoCount = 3;
  let cameraStream = null;
  let capturedPhotos = [];
  let selectedOrder = []; // preserves 1-2-3 order for top-to-bottom strip
  let captureSequenceActive = false;
  let activeStyleId = 'classic_noel';
  let activeStyleName = 'Classic Noel';
  let activeStyleFilter = 'contrast(1.06) saturate(1.18) sepia(0.08)';
  let selectedFrameId = (window.CHRISTMAS_FRAMES && window.CHRISTMAS_FRAMES[0]) ? window.CHRISTMAS_FRAMES[0].id : '';
  let guestName = 'Sobat Natal';
  let guestEmail = '';
  let currentJobId = null;
  let currentDriveUrl = '';
  let currentDriveQr = '';
  let currentLocalUrl = '';
  let currentLocalQr = '';
  let snowEnabled = true;
  let sfxEnabled = true;
  let toastTimer = null;
  let activeInputEl = document.getElementById('guest-name');
  let adminPinCache = '';

  // ---------------------------------------------------------------------------
  // Toast Utility
  // ---------------------------------------------------------------------------
  function notify(message, durationMs = 3200) {
    if (!toastEl) return;
    toastEl.textContent = message;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toastEl.hidden = true;
    }, durationMs);
  }

  // ---------------------------------------------------------------------------
  // Festive Web Audio Sound Effects (No external MP3 files needed)
  // ---------------------------------------------------------------------------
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

  function playTone(freq, duration = 0.14, type = 'sine', volume = 0.12, delay = 0) {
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
    playTone(660, 0.08, 'triangle', 0.10, 0.04);
  }

  function playChristmasJingle() {
    // Festive Jingle Bells motif (E-E-E, E-E-E, E-G-C-D-E)
    const notes = [
      [659.25, 0.00], [659.25, 0.14], [659.25, 0.28],
      [783.99, 0.46], [523.25, 0.60], [587.33, 0.74], [659.25, 0.88],
    ];
    notes.forEach(([freq, t]) => playTone(freq, 0.18, 'triangle', 0.11, t));
  }

  // ---------------------------------------------------------------------------
  // Animated Falling Snow Canvas
  // ---------------------------------------------------------------------------
  const snowCtx = snowCanvas ? snowCanvas.getContext('2d') : null;
  const flakes = [];
  const FLAKE_COUNT = 88;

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

  function drawCrystalFlake(ctx, x, y, r, angle, alpha) {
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
            drawCrystalFlake(snowCtx, f.x, f.y, f.r, f.angle, f.alpha);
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

  function syncSnowButtons() {
    const label = snowEnabled ? 'SALJU: ON' : 'SALJU: OFF';
    const b1 = document.getElementById('welcome-snow-toggle');
    const b2 = document.getElementById('snow-toggle-btn');
    if (b1) b1.textContent = label;
    if (b2) b2.textContent = label;
  }

  document.getElementById('welcome-snow-toggle')?.addEventListener('click', () => {
    snowEnabled = !snowEnabled;
    syncSnowButtons();
  });
  document.getElementById('snow-toggle-btn')?.addEventListener('click', () => {
    snowEnabled = !snowEnabled;
    syncSnowButtons();
  });

  document.getElementById('sfx-toggle-btn')?.addEventListener('click', (e) => {
    sfxEnabled = !sfxEnabled;
    e.currentTarget.textContent = sfxEnabled ? 'SFX: ON' : 'SFX: OFF';
    if (sfxEnabled) playCountdownBeep(false);
  });

  // ---------------------------------------------------------------------------
  // Virtual Touch Keyboard (Welcome Screen)
  // ---------------------------------------------------------------------------
  const guestNameInput = document.getElementById('guest-name');
  const guestEmailInput = document.getElementById('guest-email');
  let nameWasDefault = true;

  [guestNameInput, guestEmailInput].forEach((inp) => {
    if (!inp) return;
    inp.addEventListener('focus', () => {
      activeInputEl = inp;
      if (inp === guestNameInput && nameWasDefault && inp.value === 'Sobat Natal') {
        inp.select();
      }
    });
    inp.addEventListener('input', () => {
      if (inp === guestNameInput) nameWasDefault = false;
    });
  });

  function buildVirtualKeyboard() {
    const kb = document.getElementById('virtual-keyboard');
    if (!kb) return;
    const rows = [
      ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'],
      ['Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P'],
      ['A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L', '@'],
      ['Z', 'X', 'C', 'V', 'B', 'N', 'M', '.', '⌫'],
      ['CLEAR', 'SPACE', '@gmail.com'],
    ];
    kb.replaceChildren();
    rows.forEach((row) => {
      const rowEl = document.createElement('div');
      rowEl.className = 'kb-row';
      row.forEach((key) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'kb-key';
        if (key === 'SPACE') btn.classList.add('kb-space');
        if (key === 'CLEAR' || key === '⌫' || key === '@gmail.com') btn.classList.add('kb-wide');
        btn.textContent = key === 'SPACE' ? 'SPASI' : key;
        btn.addEventListener('click', () => handleVirtualKey(key));
        rowEl.appendChild(btn);
      });
      kb.appendChild(rowEl);
    });
  }

  function handleVirtualKey(key) {
    const target = activeInputEl || guestNameInput;
    if (!target) return;
    if (target === guestNameInput && nameWasDefault && target.value === 'Sobat Natal' && key !== '⌫' && key !== 'CLEAR') {
      target.value = '';
      nameWasDefault = false;
    }
    const maxLen = Number(target.getAttribute('maxlength') || 64);
    if (key === 'CLEAR') {
      target.value = '';
      if (target === guestNameInput) nameWasDefault = false;
    } else if (key === '⌫') {
      target.value = target.value.slice(0, -1);
      if (target === guestNameInput) nameWasDefault = false;
    } else if (key === 'SPACE') {
      if (target.value.length < maxLen) target.value += ' ';
    } else {
      const text = target === guestEmailInput ? key.toLowerCase() : key;
      if (target.value.length + text.length <= maxLen) {
        target.value += text;
      }
    }
    target.focus();
  }

  buildVirtualKeyboard();

  // ---------------------------------------------------------------------------
  // Camera Setup & Mounting
  // ---------------------------------------------------------------------------
  async function startCamera() {
    const retryBtn = document.getElementById('camera-retry');
    const title = document.getElementById('camera-status-title');
    const msg = document.getElementById('camera-status-message');
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      if (title) title.textContent = 'Kamera Tidak Tersedia di Browser Ini';
      if (msg) msg.textContent = 'Kamu tetap bisa masuk studio dan menggunakan tombol Unggah 5 Foto.';
      return;
    }
    try {
      cameraStream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: 'user' },
        audio: false,
      });
      video.srcObject = cameraStream;
      await video.play().catch(() => {});
      video.hidden = false;
      if (welcomeCameraPlaceholder) welcomeCameraPlaceholder.hidden = true;
      if (cameraPlaceholder) cameraPlaceholder.hidden = true;
      if (retryBtn) retryBtn.hidden = true;
    } catch (err) {
      cameraStream = null;
      if (title) title.textContent = 'Izin Kamera Belum Aktif';
      if (msg) msg.textContent = 'Aktifkan izin kamera atau lanjutkan ke studio untuk mengunggah 5 foto.';
      if (retryBtn) retryBtn.hidden = false;
    }
  }

  function mountVideoTo(container) {
    if (!container || !video) return;
    if (video.parentElement !== container) {
      container.prepend(video);
    }
    video.hidden = !cameraStream;
    if (cameraStream && video.paused) {
      video.play().catch(() => {});
    }
  }

  document.getElementById('camera-retry')?.addEventListener('click', startCamera);
  startCamera();

  // ---------------------------------------------------------------------------
  // Screen Navigation (Welcome <-> Studio)
  // ---------------------------------------------------------------------------
  function enterStudio() {
    const rawName = (guestNameInput?.value || '').trim();
    guestName = rawName || 'Sobat Natal';
    guestEmail = (guestEmailInput?.value || '').trim();
    if (guestGreeting) guestGreeting.textContent = `Selamat Natal, ${guestName}!`;

    document.getElementById('welcome-screen').hidden = true;
    document.getElementById('photobooth-app').hidden = false;
    document.getElementById('booth-grid').hidden = false;
    document.getElementById('capture-picker').hidden = true;
    document.getElementById('result-section').hidden = true;

    mountVideoTo(cameraFrame);
    applyLiveCameraFilter();
    if (cameraPlaceholder) cameraPlaceholder.hidden = !!cameraStream;
    playCountdownBeep(false);
  }

  document.getElementById('name-done')?.addEventListener('click', enterStudio);
  guestNameInput?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') enterStudio();
  });
  guestEmailInput?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') enterStudio();
  });

  document.getElementById('btn-back-welcome')?.addEventListener('click', () => {
    if (captureSequenceActive) return;
    document.getElementById('photobooth-app').hidden = true;
    document.getElementById('welcome-screen').hidden = false;
    video.style.filter = '';
    mountVideoTo(welcomeCameraFrame);
  });

  // ---------------------------------------------------------------------------
  // Christmas Style Selector + Live Camera Filter Preview
  // ---------------------------------------------------------------------------
  function applyLiveCameraFilter() {
    if (video) video.style.filter = activeStyleFilter || '';
    if (viewportStyleBadge) viewportStyleBadge.textContent = `GAYA: ${activeStyleName.toUpperCase()}`;
  }

  document.querySelectorAll('.style-card').forEach((card) => {
    card.addEventListener('click', () => {
      if (captureSequenceActive) return;
      document.querySelectorAll('.style-card').forEach((c) => {
        c.classList.remove('selected');
        c.setAttribute('aria-pressed', 'false');
      });
      card.classList.add('selected');
      card.setAttribute('aria-pressed', 'true');
      activeStyleId = card.dataset.style || 'classic_noel';
      activeStyleName = card.dataset.name || 'Classic Noel';
      activeStyleFilter = card.dataset.filter || '';
      applyLiveCameraFilter();
      notify(`Gaya "${activeStyleName}" dipilih! Klik Mulai Ambil 5 Foto.`);
    });
  });

  // ---------------------------------------------------------------------------
  // 5-Shot Auto Burst Capture & Manual Upload Fallback
  // ---------------------------------------------------------------------------
  async function startAutoBurstCapture() {
    if (captureSequenceActive) return;
    if (!cameraStream) {
      notify('Kamera belum aktif. Silakan izinkan kamera atau klik "Unggah 5 Foto".');
      startCamera();
      return;
    }

    captureSequenceActive = true;
    capturedPhotos.forEach((p) => URL.revokeObjectURL(p.url));
    capturedPhotos = [];
    selectedOrder = [];
    shotCounter.textContent = `0 / ${maxPhotos}`;
    uploadPreview.hidden = true;
    video.hidden = false;

    const isDesktop = window.innerWidth > 1080;
    if (isDesktop) {
      document.body.classList.add('desktop-capture-fullscreen');
      await new Promise((r) => setTimeout(r, 420));
    }

    try {
      const canvas = document.getElementById('capture-canvas');
      for (let shot = 1; shot <= maxPhotos; shot++) {
        for (const num of ['3', '2', '1']) {
          countdown.textContent = num;
          countdown.hidden = false;
          countdown.style.animation = 'none';
          void countdown.offsetWidth;
          countdown.style.animation = '';
          playCountdownBeep(num === '1');
          await new Promise((r) => setTimeout(r, 920));
        }
        countdown.hidden = true;

        const srcW = video.videoWidth || 1280;
        const srcH = video.videoHeight || 720;
        const maxW = 1440;
        const scale = srcW > maxW ? maxW / srcW : 1;
        canvas.width = Math.round(srcW * scale);
        canvas.height = Math.round(srcH * scale);
        const ctx = canvas.getContext('2d');
        ctx.setTransform(-1, 0, 0, 1, canvas.width, 0);
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

        const blob = await new Promise((res) => canvas.toBlob(res, 'image/jpeg', 0.93));
        if (!blob) throw new Error('Gagal menangkap frame kamera.');

        capturedPhotos.push({
          blob,
          url: URL.createObjectURL(blob),
          name: `capture_${shot}.jpg`,
        });

        shotCounter.textContent = `${shot} / ${maxPhotos}`;
        playShutterSound();

        cameraFlash.classList.remove('active');
        void cameraFlash.offsetWidth;
        cameraFlash.classList.add('active');

        await new Promise((r) => setTimeout(r, 550));
        cameraFlash.classList.remove('active');
      }

      openPhotoPicker();
    } catch (err) {
      notify(err.message || 'Gagal mengambil 5 foto.');
    } finally {
      captureSequenceActive = false;
      countdown.hidden = true;
      document.body.classList.remove('desktop-capture-fullscreen');
    }
  }

  document.getElementById('btn-start-capture')?.addEventListener('click', startAutoBurstCapture);

  document.getElementById('btn-upload-photos')?.addEventListener('click', () => {
    if (captureSequenceActive) return;
    fileInput.value = '';
    fileInput.click();
  });

  fileInput?.addEventListener('change', () => {
    const files = Array.from(fileInput.files || []).slice(0, maxPhotos);
    if (files.length !== maxPhotos) {
      notify(`Silakan pilih tepat ${maxPhotos} foto sekaligus (terpilih: ${files.length}).`);
      return;
    }
    capturedPhotos.forEach((p) => URL.revokeObjectURL(p.url));
    capturedPhotos = files.map((file, idx) => ({
      blob: file,
      url: URL.createObjectURL(file),
      name: file.name || `upload_${idx + 1}.jpg`,
    }));
    selectedOrder = [];
    shotCounter.textContent = `${maxPhotos} / ${maxPhotos}`;
    openPhotoPicker();
  });

  // ---------------------------------------------------------------------------
  // Photo Picker (Pick 3 of 5) & Christmas Frame Selector
  // ---------------------------------------------------------------------------
  function openPhotoPicker() {
    document.getElementById('booth-grid').hidden = true;
    document.getElementById('result-section').hidden = true;
    const picker = document.getElementById('capture-picker');
    picker.hidden = false;
    renderCapturePicker();
    renderFramePicker();
    notify('Pilih 3 foto terbaikmu & pilih template frame Natal!');
  }

  function renderCapturePicker() {
    const grid = document.getElementById('capture-grid');
    grid.replaceChildren();

    capturedPhotos.forEach((photo, idx) => {
      const orderPos = selectedOrder.indexOf(idx);
      const isSelected = orderPos !== -1;

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'capture-choice' + (isSelected ? ' selected' : '');
      btn.innerHTML = `
        <img alt="Foto ${idx + 1}" src="${photo.url}">
        <span class="capture-number">0${idx + 1}</span>
        <span class="capture-check">${isSelected ? orderPos + 1 : '✓'}</span>
      `;
      btn.addEventListener('click', () => {
        const pos = selectedOrder.indexOf(idx);
        if (pos !== -1) {
          selectedOrder.splice(pos, 1);
        } else if (selectedOrder.length < framePhotoCount) {
          selectedOrder.push(idx);
        } else {
          notify('Sudah memilih 3 foto! Klik salah satu foto terpilih untuk mengganti.');
          return;
        }
        renderCapturePicker();
      });
      grid.appendChild(btn);
    });

    updatePickerStatus();
  }

  function renderFramePicker() {
    const grid = document.getElementById('frame-picker-grid');
    if (!grid) return;
    const frames = window.CHRISTMAS_FRAMES || [];
    if (!frames.length) {
      document.getElementById('frame-picker-section').hidden = true;
      return;
    }
    if (!frames.some((f) => f.id === selectedFrameId)) {
      selectedFrameId = frames[0].id;
    }
    grid.replaceChildren();
    frames.forEach((frame) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'frame-choice' + (frame.id === selectedFrameId ? ' selected' : '');
      btn.innerHTML = `
        <img src="${frame.url}" alt="${frame.label}" loading="lazy">
        <span class="frame-choice-label">${frame.label}</span>
        <span class="frame-choice-check">&#10003;</span>
      `;
      btn.addEventListener('click', () => {
        selectedFrameId = frame.id;
        grid.querySelectorAll('.frame-choice').forEach((el) => el.classList.remove('selected'));
        btn.classList.add('selected');
      });
      grid.appendChild(btn);
    });
  }

  function updatePickerStatus() {
    const count = selectedOrder.length;
    const badge = document.getElementById('selection-count');
    const confirmBtn = document.getElementById('confirm-selection');
    if (badge) badge.textContent = `${count} / ${framePhotoCount} DIPILIH`;
    if (confirmBtn) {
      if (count === framePhotoCount) {
        confirmBtn.disabled = false;
        confirmBtn.innerHTML = `<span>BUAT PHOTOSTRIP NATAL (${activeStyleName.toUpperCase()})</span> <span class="btn-arrow">&rarr;</span>`;
      } else {
        confirmBtn.disabled = true;
        confirmBtn.innerHTML = `<span>PILIH TEPAT 3 FOTO (${count}/3)</span> <span class="btn-arrow">&rarr;</span>`;
      }
    }
  }

  document.getElementById('btn-retake')?.addEventListener('click', () => {
    document.getElementById('capture-picker').hidden = true;
    document.getElementById('booth-grid').hidden = false;
    shotCounter.textContent = `0 / ${maxPhotos}`;
    mountVideoTo(cameraFrame);
  });

  document.getElementById('confirm-selection')?.addEventListener('click', () => {
    if (selectedOrder.length !== framePhotoCount) {
      notify('Pilih tepat 3 foto terlebih dahulu.');
      return;
    }
    submitCaptureJob();
  });

  // ---------------------------------------------------------------------------
  // Submit Capture Job & Poll Progress
  // ---------------------------------------------------------------------------
  function setProcessingProgress(pct, phaseText) {
    const bar = document.getElementById('progress-bar');
    const pctEl = document.getElementById('processing-pct');
    const phaseEl = document.getElementById('processing-phase');
    if (bar) bar.style.width = `${Math.min(100, Math.max(0, pct))}%`;
    if (pctEl) pctEl.textContent = `${Math.round(pct)}%`;
    if (phaseEl && phaseText) phaseEl.textContent = phaseText;
  }

  async function submitCaptureJob() {
    document.getElementById('capture-picker').hidden = true;
    document.getElementById('result-section').hidden = true;
    setProcessingProgress(8, `Memproses 5 foto dengan gaya ${activeStyleName}...`);
    processingModal.hidden = false;

    try {
      const form = new FormData();
      capturedPhotos.forEach((photo, idx) => {
        form.append('photos', photo.blob, photo.name || `capture_${idx + 1}.jpg`);
      });
      form.append('style', activeStyleId);
      if (selectedFrameId) form.append('frame', selectedFrameId);
      form.append('selected', selectedOrder.join(','));
      form.append('guest_name', guestName);
      form.append('guest_email', guestEmail);

      const res = await fetch('/api/captures', { method: 'POST', body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Gagal memulai pemrosesan foto.');

      currentJobId = data.job_id;
      if (data.status === 'done') {
        renderCompletedJob(data.job_id, data);
      } else {
        pollJob(data.job_id);
      }
    } catch (err) {
      processingModal.hidden = true;
      document.getElementById('capture-picker').hidden = false;
      notify(err.message || 'Terjadi kesalahan saat memproses foto.');
    }
  }

  async function pollJob(jobId) {
    try {
      const res = await fetch(`/api/jobs/${jobId}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Sesi tidak ditemukan.');

      if (data.status === 'processing') {
        setProcessingProgress(data.progress || 25, data.phase || 'Meracik foto Natal...');
        setTimeout(() => pollJob(jobId), 450);
        return;
      }
      if (data.status === 'error') {
        throw new Error(data.error || 'Pemrosesan foto gagal.');
      }
      setProcessingProgress(100, 'Selesai! Selamat Natal!');
      setTimeout(() => renderCompletedJob(jobId, data), 260);
    } catch (err) {
      processingModal.hidden = true;
      document.getElementById('capture-picker').hidden = false;
      notify(err.message || 'Gagal memeriksa status foto.');
    }
  }

  // ---------------------------------------------------------------------------
  // Result Screen & Google Drive QR Code Flow
  // ---------------------------------------------------------------------------
  function renderCompletedJob(jobId, data) {
    processingModal.hidden = true;
    currentJobId = jobId;
    currentDriveUrl = data.drive_url || '';
    currentDriveQr = data.qr_base64 || '';
    currentLocalUrl = data.local_url || '';
    currentLocalQr = data.local_qr_base64 || '';

    document.getElementById('result-guest-name').textContent = `${guestName}!`;
    document.getElementById('result-style-name').textContent = data.style || activeStyleName;

    const frameImg = document.getElementById('frame-image');
    const gifImg = document.getElementById('gif-image');
    const storyImg = document.getElementById('story-image');
    const frameBtn = document.getElementById('frame-download-btn');
    const gifBtn = document.getElementById('gif-download-btn');
    const storyBtn = document.getElementById('story-download-btn');
    const zipBtn = document.getElementById('zip-download-btn');

    frameImg.src = data.frame_url;
    gifImg.src = data.gif_url;
    storyImg.src = data.story_url;
    frameBtn.href = data.frame_url;
    gifBtn.href = data.gif_url;
    storyBtn.href = data.story_url;
    if (data.zip_url) {
      zipBtn.href = data.zip_url;
      zipBtn.hidden = false;
    } else {
      zipBtn.hidden = true;
    }

    const emailBanner = document.getElementById('result-email-banner');
    if (data.email_sent && data.email_sent_to) {
      emailBanner.textContent = `Tautan Google Drive sudah terkirim ke ${data.email_sent_to}`;
      emailBanner.hidden = false;
    } else {
      emailBanner.hidden = true;
    }

    const lateEmailInput = document.getElementById('result-guest-email');
    if (lateEmailInput && guestEmail) lateEmailInput.value = guestEmail;

    updateInlineQrCard();

    document.getElementById('result-section').hidden = false;
    playChristmasJingle();

    // If Drive wasn't uploaded automatically yet, trigger background check/upload
    if (!currentDriveQr && window.CHRISTMAS_DRIVE_STATUS?.configured) {
      triggerDriveUpload(false);
    }
  }

  function updateInlineQrCard() {
    const loadingEl = document.getElementById('inline-qr-loading');
    const imgEl = document.getElementById('inline-qr-img');
    const captionEl = document.getElementById('inline-qr-caption');
    const labelEl = document.getElementById('inline-qr-label');
    const driveLinkEl = document.getElementById('result-drive-link');

    if (currentDriveQr) {
      loadingEl.hidden = true;
      imgEl.src = currentDriveQr;
      imgEl.hidden = false;
      captionEl.textContent = 'Scan untuk buka Google Drive';
      captionEl.hidden = false;
      labelEl.textContent = 'SCAN QR · GOOGLE DRIVE';
      if (driveLinkEl && currentDriveUrl) {
        driveLinkEl.href = currentDriveUrl;
        driveLinkEl.hidden = false;
      }
    } else if (currentLocalQr) {
      loadingEl.hidden = true;
      imgEl.src = currentLocalQr;
      imgEl.hidden = false;
      captionEl.textContent = 'Scan via Wi-Fi Lokal (atau hubungkan Drive di Admin)';
      captionEl.hidden = false;
      labelEl.textContent = 'SCAN QR · UNDUH KE HP';
      if (driveLinkEl) driveLinkEl.hidden = true;
    } else {
      loadingEl.hidden = false;
      imgEl.hidden = true;
      captionEl.hidden = true;
    }
  }

  async function triggerDriveUpload(openModal = true) {
    if (!currentJobId) return;
    const modal = document.getElementById('qr-modal');
    const loadingEl = document.getElementById('qr-drive-loading');
    const imgWrap = document.getElementById('qr-drive-image-wrap');
    const qrImg = document.getElementById('qr-drive-img');
    const hintEl = document.getElementById('qr-scan-hint');
    const directLink = document.getElementById('qr-direct-link');
    const setupNotice = document.getElementById('qr-setup-notice');
    const setupText = document.getElementById('qr-setup-text');
    const errEl = document.getElementById('qr-drive-error');
    const badgeEl = document.getElementById('qr-mode-badge');
    const retryBtn = document.getElementById('qr-retry-drive');

    if (openModal) {
      modal.hidden = false;
      setupNotice.hidden = true;
      errEl.hidden = true;
      retryBtn.hidden = true;
    }

    if (currentDriveQr) {
      loadingEl.hidden = true;
      qrImg.src = currentDriveQr;
      imgWrap.hidden = false;
      badgeEl.textContent = 'GOOGLE DRIVE · SCAN QR';
      hintEl.textContent = 'Arahkan kamera HP untuk membuka folder Google Drive';
      if (currentDriveUrl) {
        directLink.href = currentDriveUrl;
        directLink.hidden = false;
      }
      updateInlineQrCard();
      return;
    }

    if (openModal) {
      loadingEl.hidden = false;
      imgWrap.hidden = true;
    }

    try {
      const res = await fetch(`/api/jobs/${currentJobId}/upload-drive`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ drive_url: currentDriveUrl }),
      });
      const data = await res.json();
      loadingEl.hidden = true;

      if (data.success && data.qr_base64) {
        currentDriveUrl = data.drive_url || '';
        currentDriveQr = data.qr_base64;
        qrImg.src = currentDriveQr;
        imgWrap.hidden = false;
        badgeEl.textContent = 'GOOGLE DRIVE · SCAN QR';
        hintEl.textContent = 'Arahkan kamera HP untuk mengunduh semua foto dari Google Drive';
        directLink.href = currentDriveUrl;
        directLink.hidden = !currentDriveUrl;
        setupNotice.hidden = true;
        errEl.hidden = true;
        updateInlineQrCard();
        notify('Berhasil diunggah ke Google Drive!');
        return;
      }

      // Fallback to local Wi-Fi QR when Drive is not configured yet
      if (data.local_qr_base64) {
        currentLocalQr = data.local_qr_base64;
        currentLocalUrl = data.local_url || '';
        qrImg.src = currentLocalQr;
        imgWrap.hidden = false;
        badgeEl.textContent = 'QR UNDUH LOKAL (WI-FI)';
        hintEl.textContent = 'Scan QR (di jaringan Wi-Fi yang sama) untuk simpan foto ke HP';
        directLink.href = currentLocalUrl;
        directLink.hidden = !currentLocalUrl;
        updateInlineQrCard();
      }

      if (data.needs_setup) {
        if (setupText && data.message) setupText.textContent = data.message;
        setupNotice.hidden = false;
        retryBtn.hidden = false;
      } else {
        errEl.textContent = data.message || data.error || 'Upload Google Drive gagal.';
        errEl.hidden = false;
        retryBtn.hidden = false;
      }
    } catch (err) {
      loadingEl.hidden = true;
      errEl.textContent = err.message || 'Gagal menghubungi server upload Google Drive.';
      errEl.hidden = false;
      retryBtn.hidden = false;
    }
  }

  document.getElementById('btn-upload-drive')?.addEventListener('click', () => triggerDriveUpload(true));
  document.getElementById('inline-qr-zoom-btn')?.addEventListener('click', () => triggerDriveUpload(true));
  document.getElementById('qr-retry-drive')?.addEventListener('click', () => {
    currentDriveQr = '';
    triggerDriveUpload(true);
  });
  document.getElementById('qr-close')?.addEventListener('click', () => {
    document.getElementById('qr-modal').hidden = true;
  });

  // Late Email Send
  document.getElementById('btn-send-result-email')?.addEventListener('click', async () => {
    const inp = document.getElementById('result-guest-email');
    const email = (inp?.value || '').trim();
    if (!email || !email.includes('@')) {
      notify('Masukkan alamat email yang valid (contoh: nama@gmail.com).');
      return;
    }
    const btn = document.getElementById('btn-send-result-email');
    btn.disabled = true;
    btn.textContent = '...';
    try {
      const res = await fetch(`/api/jobs/${currentJobId}/send-email`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, guest_name: guestName, drive_url: currentDriveUrl }),
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        throw new Error(data.error || 'Gagal mengirim email.');
      }
      if (data.drive_url) currentDriveUrl = data.drive_url;
      if (data.qr_base64) {
        currentDriveQr = data.qr_base64;
        updateInlineQrCard();
      }
      const banner = document.getElementById('result-email-banner');
      banner.textContent = `Tautan Google Drive berhasil dikirim ke ${email}!`;
      banner.hidden = false;
      notify(`Email terkirim ke ${email}!`);
    } catch (err) {
      notify(err.message || 'Gagal mengirim email.');
    } finally {
      btn.disabled = false;
      btn.textContent = 'KIRIM';
    }
  });

  // Start Over (Reset for Next Guest)
  function startOver() {
    document.getElementById('qr-modal').hidden = true;
    document.getElementById('result-section').hidden = true;
    document.getElementById('capture-picker').hidden = true;
    document.getElementById('booth-grid').hidden = false;
    capturedPhotos.forEach((p) => URL.revokeObjectURL(p.url));
    capturedPhotos = [];
    selectedOrder = [];
    currentJobId = null;
    currentDriveUrl = '';
    currentDriveQr = '';
    currentLocalUrl = '';
    currentLocalQr = '';
    shotCounter.textContent = `0 / ${maxPhotos}`;
    mountVideoTo(cameraFrame);
    notify('Siap untuk sesi foto Natal berikutnya!');
  }

  document.getElementById('start-over')?.addEventListener('click', startOver);
  document.getElementById('qr-take-again')?.addEventListener('click', startOver);

  // ---------------------------------------------------------------------------
  // Admin Modal (Configure Google Drive GAS Webhook / Folder ID live)
  // ---------------------------------------------------------------------------
  const adminModal = document.getElementById('admin-modal');
  const adminPinGate = document.getElementById('admin-pin-gate');
  const adminForm = document.getElementById('admin-config-form');
  const adminPinInput = document.getElementById('admin-pin-input');
  const adminPinError = document.getElementById('admin-pin-error');

  document.getElementById('admin-open-btn')?.addEventListener('click', () => {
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
  });

  document.getElementById('admin-close-btn')?.addEventListener('click', () => {
    adminModal.hidden = true;
  });

  async function loadAdminConfig(pin) {
    try {
      const res = await fetch('/api/admin/config', {
        headers: { 'x-admin-pin': pin },
      });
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
      document.getElementById('admin-gas-url').value = data.config?.GAS_WEBHOOK_URL || '';
      document.getElementById('admin-folder-id').value = data.config?.GDRIVE_FOLDER_ID || '';
      document.getElementById('admin-frame-folder-id').value = data.config?.FRAME_GDRIVE_FOLDER_ID || '';
      document.getElementById('admin-smtp-user').value = data.config?.SMTP_USER || '';
      document.getElementById('admin-smtp-pass').value = '';
    } catch (err) {
      adminPinError.textContent = 'Gagal memuat konfigurasi admin.';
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
      FRAME_GDRIVE_FOLDER_ID: document.getElementById('admin-frame-folder-id').value.trim(),
      SMTP_USER: document.getElementById('admin-smtp-user').value.trim(),
      SMTP_PASSWORD: document.getElementById('admin-smtp-pass').value.trim(),
    };
    try {
      const res = await fetch('/api/admin/config', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'x-admin-pin': adminPinCache,
        },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.error || 'Gagal menyimpan pengaturan.');
      window.CHRISTMAS_DRIVE_STATUS = data.drive_status;
      document.getElementById('admin-drive-status-text').textContent = data.drive_status?.label || 'Tersimpan';
      const statusPill = document.getElementById('drive-status-pill');
      if (statusPill && data.drive_status) {
        statusPill.innerHTML = `<i class="status-dot ${data.drive_status.configured ? 'is-on' : ''}"></i> ${
          data.drive_status.configured ? 'GOOGLE DRIVE AKTIF' : 'DRIVE SIAP DIATUR'
        }`;
      }
      notify('Pengaturan Google Drive berhasil disimpan!');
      adminModal.hidden = true;
    } catch (err) {
      notify(err.message || 'Gagal menyimpan pengaturan.');
    }
  });
})();

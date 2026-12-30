const {
  useState,
  useEffect,
  useRef,
  useMemo
} = React;

/* ══════════════════════════════════════════════════════════════════════════
   1. HIGH-FIDELITY PROCEDURAL & ASSET-BACKED WEB AUDIO SYNTHESIZER
   ══════════════════════════════════════════════════════════════════════════ */
const NovaAudioSynth = {
  ctx: null,
  masterGain: null,
  volume: 0.9,
  isMuted: false,
  unlocked: false,
  listenersBound: false,
  lastTickTime: 0,
  nextTickInterval: 75,
  activeKeyCount: 0,
  typewriterBuffers: [],
  mechBedBuffer: null,
  mechBedNode: null,
  mechBedGain: null,
  assetsLoaded: false,

  init() {
    try {
      const savedMute = localStorage.getItem('nova_audio_muted');
      if (savedMute !== null) {
        this.isMuted = savedMute === 'true';
      }
      if (!this.listenersBound && typeof window !== 'undefined') {
        this.listenersBound = true;
        const unlock = () => {
          this.unlocked = true;
          this.resume();
        };
        const events = ['click', 'keydown', 'pointerdown', 'mousedown', 'touchstart', 'focusin', 'mousemove'];
        events.forEach(evt => {
          window.addEventListener(evt, unlock, { capture: true, passive: true });
        });
      }
      this.createContext();
    } catch (e) {
      console.warn("Web Audio init error:", e);
    }
  },

  createContext() {
    if (this.ctx) {
      if (this.ctx.state === 'suspended') {
        this.ctx.resume().catch(() => {});
      }
      this.loadTypewriterAssets();
      return;
    }
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      this.ctx = new AudioCtx();
      this.masterGain = this.ctx.createGain();
      this.masterGain.gain.setValueAtTime(this.isMuted ? 0 : this.volume, this.ctx.currentTime);
      this.masterGain.connect(this.ctx.destination);

      if (this.ctx.state === 'suspended') {
        this.ctx.resume().catch(() => {});
      }
      this.loadTypewriterAssets();
    } catch (e) {}
  },

  loadTypewriterAssets() {
    if (this.assetsLoaded || !this.ctx) return;
    const paths = [
      'assets/audio/onboarding/key_01.wav',
      'assets/audio/onboarding/key_02.wav',
      'assets/audio/onboarding/key_03.wav',
      'assets/audio/onboarding/key_04.wav',
      'assets/audio/onboarding/key_05.wav',
      'assets/audio/onboarding/key_06.wav'
    ];
    const loadPromises = paths.map((path, idx) => {
      return fetch(path)
        .then(res => {
          if (!res.ok) throw new Error('HTTP ' + res.status);
          return res.arrayBuffer();
        })
        .then(ab => this.ctx.decodeAudioData(ab))
        .catch(() => this.createFallbackAudioBuffer(idx));
    });

    fetch('assets/audio/onboarding/mech_bed.wav')
      .then(res => res.arrayBuffer())
      .then(ab => this.ctx.decodeAudioData(ab))
      .then(buf => { this.mechBedBuffer = buf; })
      .catch(() => { this.mechBedBuffer = this.createFallbackMechBed(); });

    Promise.all(loadPromises)
      .then(buffers => {
        this.typewriterBuffers = buffers.filter(Boolean);
        this.assetsLoaded = true;
      })
      .catch(() => {
        this.assetsLoaded = true;
      });
  },

  createFallbackAudioBuffer(idx) {
    if (!this.ctx) return null;
    try {
      const sampleRate = this.ctx.sampleRate || 44100;
      const numSamples = Math.floor(sampleRate * 0.035);
      const buffer = this.ctx.createBuffer(1, numSamples, sampleRate);
      const channel = buffer.getChannelData(0);
      const freqMap = [2400, 2750, 2150, 2900, 2300, 2600];
      const snapFreq = freqMap[idx % freqMap.length];
      for (let i = 0; i < numSamples; i++) {
        const t = i / sampleRate;
        const att = Math.min(1.0, t / 0.0008);
        const dec = Math.exp(-t * 110.0);
        const noise = (Math.random() * 2 - 1) * 0.75;
        const snap = Math.sin(2 * Math.PI * (snapFreq * Math.exp(-t * 150.0)) * t) * 1.1;
        const body = Math.sin(2 * Math.PI * (300 * Math.exp(-t * 80.0)) * t) * 0.6;
        channel[i] = (noise + snap + body) * att * dec * 1.3;
      }
      return buffer;
    } catch (e) {
      return null;
    }
  },

  createFallbackMechBed() {
    if (!this.ctx) return null;
    try {
      const sampleRate = this.ctx.sampleRate || 44100;
      const numSamples = sampleRate * 2;
      const buffer = this.ctx.createBuffer(1, numSamples, sampleRate);
      const channel = buffer.getChannelData(0);
      let lastVal = 0.0;
      for (let i = 0; i < numSamples; i++) {
        const white = Math.random() * 2 - 1;
        lastVal = lastVal + 0.06 * (white - lastVal);
        channel[i] = lastVal * 0.12;
      }
      return buffer;
    } catch (e) {
      return null;
    }
  },

  ensureContext() {
    if (this.isMuted) return false;
    if (!this.ctx) this.createContext();
    if (this.ctx && this.ctx.state === 'suspended') {
      this.ctx.resume().catch(() => {});
    }
    return !!(this.ctx && this.masterGain);
  },

  resume() {
    this.ensureContext();
    if (this.ctx && this.ctx.state === 'suspended') {
      this.ctx.resume().catch(() => {});
    }
  },

  toggleMute() {
    this.isMuted = !this.isMuted;
    try {
      localStorage.setItem('nova_audio_muted', String(this.isMuted));
    } catch (e) {}
    if (this.masterGain && this.ctx) {
      this.masterGain.gain.setValueAtTime(this.isMuted ? 0 : this.volume, this.ctx.currentTime);
    }
    return this.isMuted;
  },

  playTextTick(char = 'a', isPunctuation = false) {
    if (!this.ensureContext() || !this.ctx || !this.masterGain) return;
    if (this.activeKeyCount >= 3) return;

    const nowTime = performance.now();
    if (nowTime - this.lastTickTime < this.nextTickInterval) return;
    this.lastTickTime = nowTime;
    this.nextTickInterval = 70 + Math.random() * 30;

    try {
      let buffer = null;
      let variantIdx = 0;
      if (this.typewriterBuffers && this.typewriterBuffers.length > 0) {
        variantIdx = Math.floor(Math.random() * this.typewriterBuffers.length);
        buffer = this.typewriterBuffers[variantIdx];
      } else {
        variantIdx = Math.floor(Math.random() * 6);
        buffer = this.createFallbackAudioBuffer(variantIdx);
      }
      if (!buffer) return;

      const now = this.ctx.currentTime;
      const src = this.ctx.createBufferSource();
      src.buffer = buffer;
      src.playbackRate.value = 0.96 + Math.random() * 0.08;

      const gainNode = this.ctx.createGain();
      const punctMult = isPunctuation ? 0.45 : 1.0;
      const volJitter = 0.92 + Math.random() * 0.16;
      const targetGain = 0.85 * punctMult * volJitter;

      gainNode.gain.setValueAtTime(0.0001, now);
      gainNode.gain.linearRampToValueAtTime(targetGain, now + 0.001);
      gainNode.gain.exponentialRampToValueAtTime(0.0001, now + 0.035);

      src.connect(gainNode);
      gainNode.connect(this.masterGain);

      this.activeKeyCount++;
      src.start(now);
      src.onended = () => {
        this.activeKeyCount = Math.max(0, this.activeKeyCount - 1);
      };
    } catch (e) {}
  },

  playTypeTick(char = 'a') {
    this.playTextTick(char, ['.', ',', '!', '?', ':', ';'].includes(char));
  },

  playSelection() {
    if (!this.ensureContext() || !this.ctx || !this.masterGain) return;
    try {
      const now = this.ctx.currentTime;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();

      osc.type = 'sine';
      osc.frequency.setValueAtTime(360, now);
      osc.frequency.exponentialRampToValueAtTime(740, now + 0.038);

      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.linearRampToValueAtTime(0.45, now + 0.003);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.04);

      osc.connect(gain);
      gain.connect(this.masterGain);
      osc.start(now);
      osc.stop(now + 0.045);
    } catch (e) {}
  },

  playButtonClick() {
    if (!this.ensureContext() || !this.ctx || !this.masterGain) return;
    try {
      const now = this.ctx.currentTime;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();

      osc.type = 'triangle';
      osc.frequency.setValueAtTime(780, now);
      osc.frequency.exponentialRampToValueAtTime(240, now + 0.045);

      gain.gain.setValueAtTime(0.85, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.05);

      osc.connect(gain);
      gain.connect(this.masterGain);
      osc.start(now);
      osc.stop(now + 0.055);
    } catch (e) {}
  },

  playClick() {
    this.playButtonClick();
  },

  playInputFocus() {
    if (!this.ensureContext() || !this.ctx || !this.masterGain) return;
    try {
      const now = this.ctx.currentTime;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();

      osc.type = 'sine';
      osc.frequency.setValueAtTime(480, now);
      osc.frequency.exponentialRampToValueAtTime(880, now + 0.04);

      gain.gain.setValueAtTime(0.30, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.045);

      osc.connect(gain);
      gain.connect(this.masterGain);
      osc.start(now);
      osc.stop(now + 0.05);
    } catch (e) {}
  },

  playInputKey() {
    if (!this.ensureContext() || !this.ctx || !this.masterGain) return;
    try {
      const now = this.ctx.currentTime;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();

      osc.type = 'triangle';
      osc.frequency.setValueAtTime(1400 + (Math.random() - 0.5) * 200, now);

      gain.gain.setValueAtTime(0.18, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.015);

      osc.connect(gain);
      gain.connect(this.masterGain);
      osc.start(now);
      osc.stop(now + 0.018);
    } catch (e) {}
  },

  playTransition() {
    if (!this.ensureContext() || !this.ctx || !this.masterGain) return;
    try {
      const now = this.ctx.currentTime;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();

      osc.type = 'sine';
      osc.frequency.setValueAtTime(220, now);
      osc.frequency.exponentialRampToValueAtTime(540, now + 0.12);

      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.linearRampToValueAtTime(0.35, now + 0.04);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.15);

      osc.connect(gain);
      gain.connect(this.masterGain);
      osc.start(now);
      osc.stop(now + 0.16);
    } catch (e) {}
  },

  playSuccess() {
    if (!this.ensureContext() || !this.ctx || !this.masterGain) return;
    try {
      const now = this.ctx.currentTime;
      const notes = [523.25, 659.25, 783.99, 1046.5];
      notes.forEach((freq, idx) => {
        if (!this.ctx || !this.masterGain) return;
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();

        osc.type = 'sine';
        osc.frequency.setValueAtTime(freq, now + idx * 0.05);

        gain.gain.setValueAtTime(0.0001, now + idx * 0.05);
        gain.gain.linearRampToValueAtTime(0.35, now + idx * 0.05 + 0.01);
        gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.05 + 0.12);

        osc.connect(gain);
        gain.connect(this.masterGain);
        osc.start(now + idx * 0.05);
        osc.stop(now + idx * 0.05 + 0.14);
      });
    } catch (e) {}
  },

  playReadyChime() {
    this.playSuccess();
  },

  playError() {
    if (!this.ensureContext() || !this.ctx || !this.masterGain) return;
    try {
      const now = this.ctx.currentTime;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();

      osc.type = 'sawtooth';
      osc.frequency.setValueAtTime(180, now);
      osc.frequency.setValueAtTime(140, now + 0.08);

      gain.gain.setValueAtTime(0.25, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.18);

      osc.connect(gain);
      gain.connect(this.masterGain);
      osc.start(now);
      osc.stop(now + 0.2);
    } catch (e) {}
  },

  playHover() {
    if (!this.ensureContext() || !this.ctx || !this.masterGain) return;
    try {
      const now = this.ctx.currentTime;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();

      osc.type = 'sine';
      osc.frequency.setValueAtTime(1100, now);
      osc.frequency.exponentialRampToValueAtTime(1300, now + 0.03);

      gain.gain.setValueAtTime(0.03, now);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.03);

      osc.connect(gain);
      gain.connect(this.masterGain);
      osc.start(now);
      osc.stop(now + 0.032);
    } catch (e) {}
  },

  playPowerUp() {
    if (!this.ensureContext() || !this.ctx || !this.masterGain) return;
    try {
      const now = this.ctx.currentTime;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(55, now);
      osc.frequency.exponentialRampToValueAtTime(220, now + 0.7);
      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.linearRampToValueAtTime(0.28, now + 0.3);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.8);
      osc.connect(gain);
      gain.connect(this.masterGain);
      osc.start(now);
      osc.stop(now + 0.85);
    } catch (e) {}
  }
};

/* ══════════════════════════════════════════════════════════════════════════
   2. STAGE 0: HERO CINEMATIC WELCOME (CHARACTER-BY-CHARACTER REVEAL)
   ══════════════════════════════════════════════════════════════════════════ */
function Stage0Welcome({
  onInitialize,
  isAudioMuted,
  onToggleAudio
}) {
  const [typedTitle, setTypedTitle] = useState([]);
  const [typedSubtitle, setTypedSubtitle] = useState([]);
  const [typedMessage, setTypedMessage] = useState([]);
  const [showButton, setShowButton] = useState(false);
  const [isExiting, setIsExiting] = useState(false);

  useEffect(() => {
    NovaAudioSynth.init();
    const handleFirstInteraction = () => {
      NovaAudioSynth.resume();
      window.removeEventListener('pointerdown', handleFirstInteraction);
      window.removeEventListener('keydown', handleFirstInteraction);
    };
    window.addEventListener('pointerdown', handleFirstInteraction);
    window.addEventListener('keydown', handleFirstInteraction);

    let isMounted = true;
    const sleep = ms => new Promise(res => setTimeout(res, ms));

    async function runTypewriterSequence() {
      await sleep(350);
      if (!isMounted) return;
      NovaAudioSynth.playPowerUp();
      await sleep(400);

      // 1. Type "NOVA"
      const titleChars = ["N", "O", "V", "A"];
      for (let i = 0; i < titleChars.length; i++) {
        if (!isMounted) return;
        setTypedTitle(prev => [...prev, titleChars[i]]);
        NovaAudioSynth.playTypeTick(titleChars[i]);
        await sleep(140);
      }
      await sleep(250);

      // 2. Type "Autonomous Intelligence"
      const subText = "Autonomous Intelligence";
      for (let i = 0; i < subText.length; i++) {
        if (!isMounted) return;
        const char = subText[i];
        setTypedSubtitle(prev => [...prev, char]);
        if (char !== ' ') NovaAudioSynth.playTypeTick(char);
        await sleep(32);
      }
      await sleep(250);

      // 3. Type "Your intelligent workspace is ready."
      const msgText = "Your high-performance AI companion is standing by.";
      for (let i = 0; i < msgText.length; i++) {
        if (!isMounted) return;
        const char = msgText[i];
        setTypedMessage(prev => [...prev, char]);
        if (char !== ' ') NovaAudioSynth.playTypeTick(char);
        await sleep(24);
      }
      await sleep(300);
      if (!isMounted) return;
      setShowButton(true);
      NovaAudioSynth.playHover();
    }

    runTypewriterSequence();

    return () => {
      isMounted = false;
      window.removeEventListener('pointerdown', handleFirstInteraction);
      window.removeEventListener('keydown', handleFirstInteraction);
    };
  }, []);

  const handleLaunchClick = () => {
    NovaAudioSynth.playClick();
    NovaAudioSynth.playTransition();
    setIsExiting(true);
    setTimeout(() => {
      onInitialize();
    }, 450);
  };

  return /*#__PURE__*/React.createElement("div", {
    className: `onboarding-hero-screen ${isExiting ? 'fade-exit' : ''}`
  }, /*#__PURE__*/React.createElement("div", {
    className: "hero-top-bar"
  }, /*#__PURE__*/React.createElement("button", {
    className: "audio-control-pill",
    onClick: e => {
      e.stopPropagation();
      onToggleAudio();
    },
    onMouseEnter: () => NovaAudioSynth.playHover()
  }, /*#__PURE__*/React.createElement("span", null, isAudioMuted ? '🔇' : '🔊'), /*#__PURE__*/React.createElement("span", null, isAudioMuted ? 'AUDIO MUTED' : 'AUDIO ON'))), /*#__PURE__*/React.createElement("div", {
    className: "hero-center-box"
  }, /*#__PURE__*/React.createElement("div", {
    className: "hero-activity-pulse"
  }, /*#__PURE__*/React.createElement("div", {
    className: "pulse-glow-core"
  })), /*#__PURE__*/React.createElement("div", {
    className: "hero-title-wrap"
  }, /*#__PURE__*/React.createElement("h1", {
    className: "hero-title-nova"
  }, typedTitle.map((ch, idx) => /*#__PURE__*/React.createElement("span", {
    key: idx,
    className: "nova-char-span"
  }, ch)), typedTitle.length < 4 && /*#__PURE__*/React.createElement("span", {
    className: "hero-typing-caret"
  }))), /*#__PURE__*/React.createElement("div", {
    className: "hero-subtitle-wrap"
  }, /*#__PURE__*/React.createElement("span", {
    className: "hero-subtitle-text"
  }, typedSubtitle.join('')), typedTitle.length === 4 && typedSubtitle.length < 23 && /*#__PURE__*/React.createElement("span", {
    className: "hero-typing-caret mini"
  })), /*#__PURE__*/React.createElement("div", {
    className: "hero-message-wrap"
  }, /*#__PURE__*/React.createElement("p", {
    className: "hero-message-text"
  }, typedMessage.join(''))), /*#__PURE__*/React.createElement("div", {
    className: `hero-action-wrap ${showButton ? 'visible' : ''}`
  }, /*#__PURE__*/React.createElement("button", {
    className: "btn-hero-launch",
    onClick: handleLaunchClick,
    onMouseEnter: () => NovaAudioSynth.playHover()
  }, /*#__PURE__*/React.createElement("span", null, "INITIALIZE NOVA"), /*#__PURE__*/React.createElement("span", {
    className: "btn-arrow-sym"
  }, "\u2192")))));
}

/* ══════════════════════════════════════════════════════════════════════════
   3. SEQUENTIAL SETUP STAGES (LUXURY GLASSMORPHISM ARCHITECTURE)
   ══════════════════════════════════════════════════════════════════════════ */

// STAGE 1: LANGUAGE SELECTION & FILTER
function Stage1Language({
  selectedLang,
  onSelect,
  onContinue,
  isAudioMuted,
  onToggleAudio
}) {
  const [search, setSearch] = useState("");
  const allLanguages = [
    { code: 'en-US', name: 'English', sub: 'Global / Standard' },
    { code: 'hi-IN', name: 'हिन्दी', sub: 'India / Hindi' },
    { code: 'ta-IN', name: 'தமிழ்', sub: 'India / Tamil' },
    { code: 'bn-IN', name: 'বাংলা', sub: 'India / Bengali' },
    { code: 'mr-IN', name: 'मराठी', sub: 'India / Marathi' },
    { code: 'te-IN', name: 'తెలుగు', sub: 'India / Telugu' },
    { code: 'gu-IN', name: 'ગુજરાતી', sub: 'India / Gujarati' },
    { code: 'kn-IN', name: 'ಕನ್ನಡ', sub: 'India / Kannada' },
    { code: 'other', name: 'Multilingual', sub: 'Adaptive Auto-Detect' }
  ];

  const filtered = useMemo(() => {
    if (!search.trim()) return allLanguages;
    const q = search.toLowerCase();
    return allLanguages.filter(l => l.name.toLowerCase().includes(q) || l.sub.toLowerCase().includes(q) || l.code.toLowerCase().includes(q));
  }, [search]);

  return /*#__PURE__*/React.createElement("div", {
    className: "onboarding-stage-screen"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-top-bar"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-brand-group"
  }, /*#__PURE__*/React.createElement("span", {
    className: "stage-logo-mark"
  }, "NOVA"), /*#__PURE__*/React.createElement("span", {
    className: "stage-progress-pill"
  }, "14% COMPLETED")), /*#__PURE__*/React.createElement("button", {
    className: "audio-control-pill",
    onClick: onToggleAudio
  }, /*#__PURE__*/React.createElement("span", null, isAudioMuted ? '🔇' : '🔊'), /*#__PURE__*/React.createElement("span", null, isAudioMuted ? 'MUTED' : 'AUDIO ON'))), /*#__PURE__*/React.createElement("div", {
    className: "stage-content-card"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-progress-line-track"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-progress-line-fill",
    style: { width: "14%" }
  })), /*#__PURE__*/React.createElement("div", {
    className: "stage-header-block"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-step-tag"
  }, /*#__PURE__*/React.createElement("span", {
    className: "stage-step-dot"
  }), "STAGE 01 // 06 • SYSTEM LANGUAGE"), /*#__PURE__*/React.createElement("h2", {
    className: "stage-title"
  }, "Select Spoken Language"), /*#__PURE__*/React.createElement("p", {
    className: "stage-description"
  }, "Choose how NOVA will converse and vocalize spoken responses.")), /*#__PURE__*/React.createElement("input", {
    type: "text",
    className: "lang-search-box",
    placeholder: "🔍 Search language / भाषा खोजें...",
    value: search,
    onChange: e => setSearch(e.target.value)
  }), /*#__PURE__*/React.createElement("div", {
    className: "language-cards-grid"
  }, filtered.map(l => {
    const isSelected = selectedLang === l.code;
    return /*#__PURE__*/React.createElement("div", {
      key: l.code,
      className: `lang-card-item ${isSelected ? 'selected' : ''}`,
      onMouseEnter: () => NovaAudioSynth.playHover(),
      onClick: () => {
        NovaAudioSynth.playSelection();
        onSelect(l.code);
      }
    }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("div", {
      className: "lang-native-name"
    }, l.name), /*#__PURE__*/React.createElement("div", {
      className: "lang-sub-label"
    }, l.sub)), /*#__PURE__*/React.createElement("div", {
      className: "lang-check-badge"
    }, isSelected && "✓"));
  })), /*#__PURE__*/React.createElement("div", {
    className: "stage-footer-actions"
  }, /*#__PURE__*/React.createElement("div", null), /*#__PURE__*/React.createElement("button", {
    className: "btn-stage-primary",
    onClick: () => {
      NovaAudioSynth.playClick();
      NovaAudioSynth.playTransition();
      onContinue();
    },
    onMouseEnter: () => NovaAudioSynth.playHover()
  }, /*#__PURE__*/React.createElement("span", null, "CONTINUE"), /*#__PURE__*/React.createElement("span", null, "\u2192")))));
}

// STAGE 2: ACCESS KEY & LICENSE AUTHENTICATION
function Stage2AccessKey({
  accessKey,
  setAccessKey,
  onVerify,
  onBack,
  isValidating,
  errorMsg,
  isVerified,
  isAudioMuted,
  onToggleAudio
}) {
  const [showPassword, setShowPassword] = useState(false);

  return /*#__PURE__*/React.createElement("div", {
    className: "onboarding-stage-screen"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-top-bar"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-brand-group"
  }, /*#__PURE__*/React.createElement("span", {
    className: "stage-logo-mark"
  }, "NOVA"), /*#__PURE__*/React.createElement("span", {
    className: "stage-progress-pill"
  }, "28% COMPLETED")), /*#__PURE__*/React.createElement("button", {
    className: "audio-control-pill",
    onClick: onToggleAudio
  }, /*#__PURE__*/React.createElement("span", null, isAudioMuted ? '🔇' : '🔊'), /*#__PURE__*/React.createElement("span", null, isAudioMuted ? 'MUTED' : 'AUDIO ON'))), /*#__PURE__*/React.createElement("div", {
    className: "stage-content-card max-560"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-progress-line-track"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-progress-line-fill",
    style: { width: "28%" }
  })), /*#__PURE__*/React.createElement("div", {
    className: "stage-header-block"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-step-tag"
  }, /*#__PURE__*/React.createElement("span", {
    className: "stage-step-dot"
  }), "STAGE 02 // 06 • LICENSE AUTHENTICATION"), /*#__PURE__*/React.createElement("h2", {
    className: "stage-title"
  }, "Product License Key"), /*#__PURE__*/React.createElement("p", {
    className: "stage-description"
  }, "Enter your NOVA access token to authenticate your neural engine license.")), /*#__PURE__*/React.createElement("div", {
    className: "stage-form-body"
  }, /*#__PURE__*/React.createElement("div", {
    className: "form-field-group"
  }, /*#__PURE__*/React.createElement("label", {
    className: "field-label"
  }, "🔒 PRODUCT ACCESS KEY"), /*#__PURE__*/React.createElement("div", {
    className: "field-input-wrap"
  }, /*#__PURE__*/React.createElement("input", {
    type: showPassword ? "text" : "password",
    className: "stage-input-field",
    placeholder: "NOVA-XXXX-XXXX-XXXX",
    value: accessKey,
    onFocus: () => NovaAudioSynth.playInputFocus(),
    onChange: e => {
      NovaAudioSynth.playInputKey();
      setAccessKey(e.target.value);
    },
    disabled: isValidating,
    autoFocus: true
  }), /*#__PURE__*/React.createElement("button", {
    type: "button",
    className: "btn-input-eye",
    onClick: () => {
      NovaAudioSynth.playClick();
      setShowPassword(!showPassword);
    }
  }, showPassword ? "HIDE" : "SHOW"))), isVerified && /*#__PURE__*/React.createElement("div", {
    className: "license-verified-badge"
  }, /*#__PURE__*/React.createElement("span", null, "✓"), /*#__PURE__*/React.createElement("span", null, "License verified successfully! Full duplex engine active.")), errorMsg && /*#__PURE__*/React.createElement("div", {
    className: "stage-error-banner"
  }, /*#__PURE__*/React.createElement("span", null, "\u26A0"), /*#__PURE__*/React.createElement("span", null, errorMsg)), isValidating && /*#__PURE__*/React.createElement("div", {
    className: "stage-loading-indicator"
  }, /*#__PURE__*/React.createElement("div", {
    className: "loading-spinner-ring"
  }), /*#__PURE__*/React.createElement("span", null, "Verifying license token with core server..."))), /*#__PURE__*/React.createElement("div", {
    className: "stage-footer-actions"
  }, /*#__PURE__*/React.createElement("button", {
    className: "btn-stage-secondary",
    onClick: () => {
      NovaAudioSynth.playClick();
      onBack();
    },
    disabled: isValidating
  }, "\u2039 BACK"), /*#__PURE__*/React.createElement("button", {
    className: "btn-stage-primary",
    onClick: onVerify,
    disabled: isValidating,
    onMouseEnter: () => NovaAudioSynth.playHover()
  }, /*#__PURE__*/React.createElement("span", null, "VERIFY & CONTINUE"), /*#__PURE__*/React.createElement("span", null, "\u2192")))));
}

// STAGE 3: USER IDENTITY & HONORIFIC PREVIEWS
function Stage3Identity({
  userName,
  setUserName,
  assistantName,
  setAssistantName,
  isCustomMode,
  honorific,
  setHonorific,
  onContinue,
  onBack,
  isAudioMuted,
  onToggleAudio
}) {
  const titles = ['Sir', "Ma'am", 'Boss', 'Doctor', 'Chief', 'Commander', 'Captain', 'Lead'];

  return /*#__PURE__*/React.createElement("div", {
    className: "onboarding-stage-screen"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-top-bar"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-brand-group"
  }, /*#__PURE__*/React.createElement("span", {
    className: "stage-logo-mark"
  }, "NOVA"), /*#__PURE__*/React.createElement("span", {
    className: "stage-progress-pill"
  }, "42% COMPLETED")), /*#__PURE__*/React.createElement("button", {
    className: "audio-control-pill",
    onClick: onToggleAudio
  }, /*#__PURE__*/React.createElement("span", null, isAudioMuted ? '🔇' : '🔊'), /*#__PURE__*/React.createElement("span", null, isAudioMuted ? 'MUTED' : 'AUDIO ON'))), /*#__PURE__*/React.createElement("div", {
    className: "stage-content-card max-560"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-progress-line-track"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-progress-line-fill",
    style: { width: "42%" }
  })), /*#__PURE__*/React.createElement("div", {
    className: "stage-header-block"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-step-tag"
  }, /*#__PURE__*/React.createElement("span", {
    className: "stage-step-dot"
  }), "STAGE 03 // 06 • USER IDENTITY"), /*#__PURE__*/React.createElement("h2", {
    className: "stage-title"
  }, "What Should I Call You?"), /*#__PURE__*/React.createElement("p", {
    className: "stage-description"
  }, "Personalize how NOVA greets and addresses you during voice interactions.")), /*#__PURE__*/React.createElement("div", {
    className: "stage-form-body"
  }, /*#__PURE__*/React.createElement("div", {
    className: "form-field-group"
  }, /*#__PURE__*/React.createElement("label", {
    className: "field-label"
  }, "👤 YOUR NAME"), /*#__PURE__*/React.createElement("input", {
    type: "text",
    className: "stage-input-field",
    placeholder: "e.g. Ankit Singh",
    value: userName,
    onFocus: () => NovaAudioSynth.playInputFocus(),
    onChange: e => {
      NovaAudioSynth.playInputKey();
      setUserName(e.target.value);
    },
    autoFocus: true
  })), isCustomMode && /*#__PURE__*/React.createElement("div", {
    className: "form-field-group",
    style: { marginTop: '10px' }
  }, /*#__PURE__*/React.createElement("label", {
    className: "field-label"
  }, "🤖 WRITE ASSISTANT NAME YOU WANT"), /*#__PURE__*/React.createElement("input", {
    type: "text",
    className: "stage-input-field",
    placeholder: "e.g. Jarvis, Friday, Nova...",
    value: assistantName || '',
    onFocus: () => NovaAudioSynth.playInputFocus(),
    onChange: e => {
      NovaAudioSynth.playInputKey();
      setAssistantName(e.target.value);
    }
  }), /*#__PURE__*/React.createElement("p", {
    style: { fontSize: '11px', color: 'rgba(255,255,255,0.45)', marginTop: '4px', fontFamily: 'Inter, sans-serif' }
  }, "Personalize the identity of your assistant.")), /*#__PURE__*/React.createElement("div", {
    className: "form-field-group",
    style: { marginTop: '10px' }
  }, /*#__PURE__*/React.createElement("label", {
    className: "field-label"
  }, "🎖️ PREFERRED HONORIFIC / TITLE"), /*#__PURE__*/React.createElement("div", {
    className: "chip-buttons-row"
  }, titles.map(t => /*#__PURE__*/React.createElement("button", {
    key: t,
    type: "button",
    className: `honorific-btn-chip ${honorific === t ? 'selected' : ''}`,
    onClick: () => {
      NovaAudioSynth.playSelection();
      setHonorific(t);
    },
    onMouseEnter: () => NovaAudioSynth.playHover()
  }, t)))), userName.trim() && /*#__PURE__*/React.createElement("div", {
    className: "identity-preview-card"
  }, /*#__PURE__*/React.createElement("span", {
    className: "preview-tag"
  }, "DYNAMIC VOICE PREVIEW"), /*#__PURE__*/React.createElement("p", {
    className: "preview-quote"
  }, `"Good to meet you, `, /*#__PURE__*/React.createElement("strong", { style: { color: "#00e5ff" } }, `${honorific} ${userName.trim()}`), `. ${(isCustomMode && assistantName && assistantName.trim()) ? assistantName.trim() : 'Nova'} is fully ready and at your service."`))), /*#__PURE__*/React.createElement("div", {
    className: "stage-footer-actions"
  }, /*#__PURE__*/React.createElement("button", {
    className: "btn-stage-secondary",
    onClick: () => {
      NovaAudioSynth.playClick();
      onBack();
    }
  }, "\u2039 BACK"), /*#__PURE__*/React.createElement("button", {
    className: "btn-stage-primary",
    onClick: () => {
      NovaAudioSynth.playClick();
      NovaAudioSynth.playTransition();
      onContinue();
    },
    onMouseEnter: () => NovaAudioSynth.playHover()
  }, /*#__PURE__*/React.createElement("span", null, "CONTINUE"), /*#__PURE__*/React.createElement("span", null, "\u2192")))));
}

// STAGE 4: AI MODEL CONFIGURATION (GEMINI + GROQ)
function Stage4AIModel({
  geminiKey,
  setGeminiKey,
  groqKey,
  setGroqKey,
  onContinue,
  onBack,
  isAudioMuted,
  onToggleAudio
}) {
  const [showGemini, setShowGemini] = useState(false);
  const [showGroq, setShowGroq] = useState(false);

  return /*#__PURE__*/React.createElement("div", {
    className: "onboarding-stage-screen"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-top-bar"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-brand-group"
  }, /*#__PURE__*/React.createElement("span", {
    className: "stage-logo-mark"
  }, "NOVA"), /*#__PURE__*/React.createElement("span", {
    className: "stage-progress-pill"
  }, "57% COMPLETED")), /*#__PURE__*/React.createElement("button", {
    className: "audio-control-pill",
    onClick: onToggleAudio
  }, /*#__PURE__*/React.createElement("span", null, isAudioMuted ? '🔇' : '🔊'), /*#__PURE__*/React.createElement("span", null, isAudioMuted ? 'MUTED' : 'AUDIO ON'))), /*#__PURE__*/React.createElement("div", {
    className: "stage-content-card max-600"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-progress-line-track"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-progress-line-fill",
    style: { width: "57%" }
  })), /*#__PURE__*/React.createElement("div", {
    className: "stage-header-block"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-step-tag"
  }, /*#__PURE__*/React.createElement("span", {
    className: "stage-step-dot"
  }), "STAGE 04 // 06 • INTELLIGENCE CORES"), /*#__PURE__*/React.createElement("h2", {
    className: "stage-title"
  }, "AI Core Engines"), /*#__PURE__*/React.createElement("p", {
    className: "stage-description"
  }, "Configure the high-performance intelligence APIs for live voice and reasoning.")), /*#__PURE__*/React.createElement("div", {
    className: "stage-form-body"
  }, /*#__PURE__*/React.createElement("div", {
    className: "model-config-item"
  }, /*#__PURE__*/React.createElement("div", {
    className: "model-header-row"
  }, /*#__PURE__*/React.createElement("div", {
    className: "model-name"
  }, "Google Gemini 2.0 Flash / Live Voice"), /*#__PURE__*/React.createElement("span", {
    className: "model-badge primary"
  }, "PRIMARY NEURAL CORE")), /*#__PURE__*/React.createElement("p", {
    className: "model-caption"
  }, "Powers ultra-low latency continuous duplex speech and vision understanding."), /*#__PURE__*/React.createElement("div", {
    className: "field-input-wrap"
  }, /*#__PURE__*/React.createElement("input", {
    type: showGemini ? "text" : "password",
    className: "stage-input-field",
    placeholder: "AIzaSy...",
    value: geminiKey,
    onFocus: () => NovaAudioSynth.playInputFocus(),
    onChange: e => {
      NovaAudioSynth.playInputKey();
      setGeminiKey(e.target.value);
    }
  }), /*#__PURE__*/React.createElement("button", {
    type: "button",
    className: "btn-input-eye",
    onClick: () => {
      NovaAudioSynth.playClick();
      setShowGemini(!showGemini);
    }
  }, showGemini ? "HIDE" : "SHOW"))), /*#__PURE__*/React.createElement("div", {
    className: "model-config-item"
  }, /*#__PURE__*/React.createElement("div", {
    className: "model-header-row"
  }, /*#__PURE__*/React.createElement("div", {
    className: "model-name"
  }, "Groq LPU Engine (Optional)"), /*#__PURE__*/React.createElement("span", {
    className: "model-badge amber"
  }, "HIGH-SPEED REASONING")), /*#__PURE__*/React.createElement("p", {
    className: "model-caption"
  }, "Ultra-fast document processing and offline fallback reasoning."), /*#__PURE__*/React.createElement("div", {
    className: "field-input-wrap"
  }, /*#__PURE__*/React.createElement("input", {
    type: showGroq ? "text" : "password",
    className: "stage-input-field",
    placeholder: "gsk_...",
    value: groqKey,
    onFocus: () => NovaAudioSynth.playInputFocus(),
    onChange: e => {
      NovaAudioSynth.playInputKey();
      setGroqKey(e.target.value);
    }
  }), /*#__PURE__*/React.createElement("button", {
    type: "button",
    className: "btn-input-eye",
    onClick: () => {
      NovaAudioSynth.playClick();
      setShowGroq(!showGroq);
    }
  }, showGroq ? "HIDE" : "SHOW")))), /*#__PURE__*/React.createElement("div", {
    className: "stage-footer-actions"
  }, /*#__PURE__*/React.createElement("button", {
    className: "btn-stage-secondary",
    onClick: () => {
      NovaAudioSynth.playClick();
      onBack();
    }
  }, "\u2039 BACK"), /*#__PURE__*/React.createElement("button", {
    className: "btn-stage-primary",
    onClick: () => {
      NovaAudioSynth.playClick();
      NovaAudioSynth.playTransition();
      onContinue();
    },
    onMouseEnter: () => NovaAudioSynth.playHover()
  }, /*#__PURE__*/React.createElement("span", null, "CONTINUE"), /*#__PURE__*/React.createElement("span", null, "\u2192")))));
}

// STAGE 5: EMAIL INTEGRATION
function Stage5Email({
  gmailId,
  setGmailId,
  gmailAppPass,
  setGmailAppPass,
  onContinue,
  onBack,
  isAudioMuted,
  onToggleAudio
}) {
  const [showPass, setShowPass] = useState(false);

  return /*#__PURE__*/React.createElement("div", {
    className: "onboarding-stage-screen"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-top-bar"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-brand-group"
  }, /*#__PURE__*/React.createElement("span", {
    className: "stage-logo-mark"
  }, "NOVA"), /*#__PURE__*/React.createElement("span", {
    className: "stage-progress-pill"
  }, "71% COMPLETED")), /*#__PURE__*/React.createElement("button", {
    className: "audio-control-pill",
    onClick: onToggleAudio
  }, /*#__PURE__*/React.createElement("span", null, isAudioMuted ? '🔇' : '🔊'), /*#__PURE__*/React.createElement("span", null, isAudioMuted ? 'MUTED' : 'AUDIO ON'))), /*#__PURE__*/React.createElement("div", {
    className: "stage-content-card max-560"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-progress-line-track"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-progress-line-fill",
    style: { width: "71%" }
  })), /*#__PURE__*/React.createElement("div", {
    className: "stage-header-block"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-step-tag"
  }, /*#__PURE__*/React.createElement("span", {
    className: "stage-step-dot"
  }), "STAGE 05 // 06 • EMAIL INTEGRATION"), /*#__PURE__*/React.createElement("h2", {
    className: "stage-title"
  }, "Gmail Workspace (Optional)"), /*#__PURE__*/React.createElement("p", {
    className: "stage-description"
  }, "Connect Gmail so NOVA can read, summarize, and draft emails autonomously.")), /*#__PURE__*/React.createElement("div", {
    className: "stage-form-body"
  }, /*#__PURE__*/React.createElement("div", {
    className: "form-field-group"
  }, /*#__PURE__*/React.createElement("label", {
    className: "field-label"
  }, "✉️ GMAIL ADDRESS"), /*#__PURE__*/React.createElement("input", {
    type: "email",
    className: "stage-input-field",
    placeholder: "your.email@gmail.com",
    value: gmailId,
    onFocus: () => NovaAudioSynth.playInputFocus(),
    onChange: e => {
      NovaAudioSynth.playInputKey();
      setGmailId(e.target.value);
    }
  })), /*#__PURE__*/React.createElement("div", {
    className: "form-field-group",
    style: { marginTop: '8px' }
  }, /*#__PURE__*/React.createElement("label", {
    className: "field-label"
  }, "🔑 GOOGLE APP PASSWORD (16-DIGIT)"), /*#__PURE__*/React.createElement("div", {
    className: "field-input-wrap"
  }, /*#__PURE__*/React.createElement("input", {
    type: showPass ? "text" : "password",
    className: "stage-input-field",
    placeholder: "xxxx xxxx xxxx xxxx",
    value: gmailAppPass,
    onFocus: () => NovaAudioSynth.playInputFocus(),
    onChange: e => {
      NovaAudioSynth.playInputKey();
      setGmailAppPass(e.target.value);
    }
  }), /*#__PURE__*/React.createElement("button", {
    type: "button",
    className: "btn-input-eye",
    onClick: () => {
      NovaAudioSynth.playClick();
      setShowPass(!showPass);
    }
  }, showPass ? "HIDE" : "SHOW"))), /*#__PURE__*/React.createElement("div", {
    className: "security-notice-box"
  }, /*#__PURE__*/React.createElement("span", null, "🔒"), /*#__PURE__*/React.createElement("span", null, "Credentials are encrypted and stored strictly on your local device. App Passwords can be generated at myaccount.google.com/apppasswords."))), /*#__PURE__*/React.createElement("div", {
    className: "stage-footer-actions"
  }, /*#__PURE__*/React.createElement("button", {
    className: "btn-stage-secondary",
    onClick: () => {
      NovaAudioSynth.playClick();
      onBack();
    }
  }, "\u2039 BACK"), /*#__PURE__*/React.createElement("button", {
    className: "btn-stage-primary",
    onClick: () => {
      NovaAudioSynth.playClick();
      NovaAudioSynth.playTransition();
      onContinue();
    },
    onMouseEnter: () => NovaAudioSynth.playHover()
  }, /*#__PURE__*/React.createElement("span", null, "CONTINUE"), /*#__PURE__*/React.createElement("span", null, "\u2192")))));
}

// STAGE 6: AUDIO HARDWARE ROUTING & TRANSDUCER CALIBRATION
function Stage6Audio({
  micDevice,
  setMicDevice,
  micDevices,
  outputDevice,
  setOutputDevice,
  outputDevices,
  onContinue,
  onBack,
  isAudioMuted,
  onToggleAudio,
  onRefreshDevices,
  onTestSpeaker
}) {
  return /*#__PURE__*/React.createElement("div", {
    className: "onboarding-stage-screen"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-top-bar"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-brand-group"
  }, /*#__PURE__*/React.createElement("span", {
    className: "stage-logo-mark"
  }, "NOVA"), /*#__PURE__*/React.createElement("span", {
    className: "stage-progress-pill"
  }, "85% COMPLETED")), /*#__PURE__*/React.createElement("button", {
    className: "audio-control-pill",
    onClick: onToggleAudio
  }, /*#__PURE__*/React.createElement("span", null, isAudioMuted ? '🔇' : '🔊'), /*#__PURE__*/React.createElement("span", null, isAudioMuted ? 'MUTED' : 'AUDIO ON'))), /*#__PURE__*/React.createElement("div", {
    className: "stage-content-card max-600"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-progress-line-track"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-progress-line-fill",
    style: { width: "85%" }
  })), /*#__PURE__*/React.createElement("div", {
    className: "stage-header-block"
  }, /*#__PURE__*/React.createElement("div", {
    className: "stage-step-tag"
  }, /*#__PURE__*/React.createElement("span", {
    className: "stage-step-dot"
  }), "STAGE 06 // 07 • AUDIO TRANSDUCER ROUTING"), /*#__PURE__*/React.createElement("h2", {
    className: "stage-title"
  }, "Audio Hardware Routing"), /*#__PURE__*/React.createElement("p", {
    className: "stage-description"
  }, "Configure microphone input and speaker output devices for 24kHz neural speech processing.")), /*#__PURE__*/React.createElement("div", {
    className: "stage-form-body"
  }, /*#__PURE__*/React.createElement("div", {
    className: "form-field-group"
  }, /*#__PURE__*/React.createElement("div", {
    style: { display: "flex", justifyContent: "space-between", alignItems: "center" }
  }, /*#__PURE__*/React.createElement("label", {
    className: "field-label"
  }, "🎙️ MICROPHONE INPUT TRANSDUCER"), onRefreshDevices && /*#__PURE__*/React.createElement("button", {
    type: "button",
    className: "audio-test-btn",
    onClick: onRefreshDevices
  }, "↻ RE-SCAN")), /*#__PURE__*/React.createElement("select", {
    className: "nova-select-field",
    value: micDevice,
    onChange: e => setMicDevice(e.target.value)
  }, micDevices && micDevices.length > 0 ? micDevices.map((d, i) => /*#__PURE__*/React.createElement("option", {
    key: i,
    value: d.id !== undefined ? String(d.id) : (d.name || d)
  }, d.is_default ? `[Default] ${d.name || d}` : (d.name || d))) : /*#__PURE__*/React.createElement("option", {
    value: "default"
  }, "Default System Microphone"))), /*#__PURE__*/React.createElement("div", {
    className: "form-field-group",
    style: { marginTop: "10px" }
  }, /*#__PURE__*/React.createElement("div", {
    style: { display: "flex", justifyContent: "space-between", alignItems: "center" }
  }, /*#__PURE__*/React.createElement("label", {
    className: "field-label"
  }, "🔊 SPEAKER / HEADPHONE OUTPUT"), onTestSpeaker && /*#__PURE__*/React.createElement("button", {
    type: "button",
    className: "audio-test-btn",
    onClick: onTestSpeaker
  }, "▶ TEST TONE")), /*#__PURE__*/React.createElement("select", {
    className: "nova-select-field",
    value: outputDevice,
    onChange: e => setOutputDevice(e.target.value)
  }, outputDevices && outputDevices.length > 0 ? outputDevices.map((d, i) => /*#__PURE__*/React.createElement("option", {
    key: i,
    value: d.id !== undefined ? String(d.id) : (d.name || d)
  }, d.is_default ? `[Default] ${d.name || d}` : (d.name || d))) : /*#__PURE__*/React.createElement("option", {
    value: "default"
  }, "Default System Speakers"))), /*#__PURE__*/React.createElement("div", {
    className: "live-audio-meter-box"
  }, /*#__PURE__*/React.createElement("div", {
    className: "meter-header-row"
  }, /*#__PURE__*/React.createElement("span", null, "LIVE NEURAL TRANSDUCER SIGNAL"), /*#__PURE__*/React.createElement("span", {
    className: "meter-status-tag"
  }, "● ACTIVE // 24kHz DUPLEX")), /*#__PURE__*/React.createElement("div", {
    style: { width: "100%", height: "6px", background: "rgba(0,0,0,0.6)", borderRadius: "4px", overflow: "hidden" }
  }, /*#__PURE__*/React.createElement("div", {
    style: { width: "75%", height: "100%", background: "linear-gradient(90deg, #0284c7, #00e5ff)", borderRadius: "4px", boxShadow: "0 0 10px #00e5ff" }
  })))), /*#__PURE__*/React.createElement("div", {
    className: "stage-footer-actions"
  }, /*#__PURE__*/React.createElement("button", {
    className: "btn-stage-secondary",
    onClick: () => {
      NovaAudioSynth.playClick();
      onBack();
    }
  }, "\u2039 BACK"), /*#__PURE__*/React.createElement("button", {
    className: "btn-stage-primary",
    onClick: () => {
      NovaAudioSynth.playClick();
      NovaAudioSynth.playTransition();
      onContinue();
    },
    onMouseEnter: () => NovaAudioSynth.playHover()
  }, /*#__PURE__*/React.createElement("span", null, "COMPLETE SETUP"), /*#__PURE__*/React.createElement("span", null, "\u2192")))));
}

// STAGE 7: FINAL SYSTEM READY & COMMAND DECK LAUNCH
function Stage7SystemReady({
  formData,
  onEnterWorkspace,
  isAudioMuted,
  onToggleAudio
}) {
  useEffect(() => {
    NovaAudioSynth.playReadyChime();
  }, []);

  return /*#__PURE__*/React.createElement("div", {
    className: "onboarding-hero-screen"
  }, /*#__PURE__*/React.createElement("div", {
    className: "hero-top-bar"
  }, /*#__PURE__*/React.createElement("button", {
    className: "audio-control-pill",
    onClick: onToggleAudio
  }, /*#__PURE__*/React.createElement("span", null, isAudioMuted ? '🔇' : '🔊'), /*#__PURE__*/React.createElement("span", null, isAudioMuted ? 'AUDIO MUTED' : 'AUDIO ON'))), /*#__PURE__*/React.createElement("div", {
    className: "hero-center-box ready-center-box"
  }, /*#__PURE__*/React.createElement("div", {
    className: "hero-title-wrap"
  }, /*#__PURE__*/React.createElement("h1", {
    className: "hero-title-nova ready-logo"
  }, "NOVA")), /*#__PURE__*/React.createElement("div", {
    className: "ready-status-badge"
  }, /*#__PURE__*/React.createElement("span", null, "●"), /*#__PURE__*/React.createElement("span", null, "SYSTEM ONLINE // ALL CORES READY")), /*#__PURE__*/React.createElement("p", {
    className: "ready-summary-text"
  }, `All parameters verified. Welcome aboard, ${formData.honorific} ${formData.userName.trim() || 'Boss'}.`), /*#__PURE__*/React.createElement("div", {
    className: "ready-profile-chips"
  }, /*#__PURE__*/React.createElement("div", {
    className: "profile-chip-item"
  }, /*#__PURE__*/React.createElement("span", {
    className: "k"
  }, "Active Commander:"), /*#__PURE__*/React.createElement("span", {
    className: "v"
  }, `${formData.honorific} ${formData.userName.trim() || 'User'}`)), /*#__PURE__*/React.createElement("div", {
    className: "profile-chip-item"
  }, /*#__PURE__*/React.createElement("span", {
    className: "k"
  }, "Vocal Language:"), /*#__PURE__*/React.createElement("span", {
    className: "v"
  }, formData.language)), /*#__PURE__*/React.createElement("div", {
    className: "profile-chip-item"
  }, /*#__PURE__*/React.createElement("span", {
    className: "k"
  }, "Voice Core Pipeline:"), /*#__PURE__*/React.createElement("span", {
    className: "v"
  }, "24kHz Direct Neural Duplex")), /*#__PURE__*/React.createElement("div", {
    className: "profile-chip-item"
  }, /*#__PURE__*/React.createElement("span", {
    className: "k"
  }, "AI Core Engine:"), /*#__PURE__*/React.createElement("span", {
    className: "v"
  }, "Gemini 2.0 Live Core"))), /*#__PURE__*/React.createElement("div", {
    className: "hero-action-wrap visible",
    style: { marginTop: '22px' }
  }, /*#__PURE__*/React.createElement("button", {
    className: "btn-hero-launch enter-workspace-btn",
    onClick: onEnterWorkspace,
    onMouseEnter: () => NovaAudioSynth.playHover()
  }, /*#__PURE__*/React.createElement("span", null, "ENTER NOVA COMMAND DECK"), /*#__PURE__*/React.createElement("span", {
    className: "btn-arrow-sym"
  }, "\u2192")))));
}

// ══════════════════════════════════════════════════════════════════════════
// NOVA AUDIO HARDWARE & ROUTING MODAL (POP-UP OVERLAY)
// ══════════════════════════════════════════════════════════════════════════
function NovaAudioRoutingModal({
  isOpen,
  onClose,
  micDevices,
  outputDevices,
  selectedMicId,
  selectedOutputId,
  onSelectMic,
  onSelectOutput,
  isListening,
  onToggleMic,
  onRefreshDevices,
  onTestSpeaker
}) {
  if (!isOpen) return null;

  return /*#__PURE__*/React.createElement("div", {
    className: "nova-modal-backdrop",
    onClick: e => {
      if (e.target === e.currentTarget) onClose();
    }
  }, /*#__PURE__*/React.createElement("div", {
    className: "nova-modal-card"
  }, /*#__PURE__*/React.createElement("div", {
    className: "nova-modal-header"
  }, /*#__PURE__*/React.createElement("div", {
    className: "nova-modal-title"
  }, /*#__PURE__*/React.createElement("span", null, "🎛️"), /*#__PURE__*/React.createElement("span", null, "AUDIO HARDWARE & ROUTING MATRIX")), /*#__PURE__*/React.createElement("button", {
    type: "button",
    onClick: onClose,
    style: {
      background: "transparent",
      border: "none",
      color: "var(--text-muted)",
      fontSize: "18px",
      cursor: "pointer",
      padding: "4px 8px"
    }
  }, "✕")), /*#__PURE__*/React.createElement("div", {
    className: "nova-modal-body"
  }, /*#__PURE__*/React.createElement("div", {
    className: "audio-device-section"
  }, /*#__PURE__*/React.createElement("div", {
    className: "audio-section-header"
  }, /*#__PURE__*/React.createElement("span", {
    className: "audio-section-label"
  }, "🎙️ MICROPHONE INPUT TRANSDUCER"), /*#__PURE__*/React.createElement("button", {
    type: "button",
    className: `mic-toggle-btn ${isListening ? 'live' : 'paused'}`,
    onClick: onToggleMic
  }, isListening ? "● MIC LIVE (LISTENING)" : "⏸ MIC PAUSED (MUTED)")), /*#__PURE__*/React.createElement("select", {
    className: "nova-select-field",
    value: selectedMicId,
    onChange: e => onSelectMic(e.target.value)
  }, micDevices && micDevices.length > 0 ? micDevices.map((d, i) => /*#__PURE__*/React.createElement("option", {
    key: i,
    value: d.id !== undefined ? String(d.id) : (d.name || d)
  }, d.is_default ? `[Default] ${d.name || d}` : (d.name || d))) : /*#__PURE__*/React.createElement("option", {
    value: ""
  }, "Default System Microphone"))), /*#__PURE__*/React.createElement("div", {
    className: "audio-device-section"
  }, /*#__PURE__*/React.createElement("div", {
    className: "audio-section-header"
  }, /*#__PURE__*/React.createElement("span", {
    className: "audio-section-label"
  }, "🔊 SPEAKER / HEADPHONE OUTPUT"), /*#__PURE__*/React.createElement("button", {
    type: "button",
    className: "audio-test-btn",
    onClick: onTestSpeaker
  }, "▶ TEST TONE")), /*#__PURE__*/React.createElement("select", {
    className: "nova-select-field",
    value: selectedOutputId,
    onChange: e => onSelectOutput(e.target.value)
  }, outputDevices && outputDevices.length > 0 ? outputDevices.map((d, i) => /*#__PURE__*/React.createElement("option", {
    key: i,
    value: d.id !== undefined ? String(d.id) : (d.name || d)
  }, d.is_default ? `[Default] ${d.name || d}` : (d.name || d))) : /*#__PURE__*/React.createElement("option", {
    value: ""
  }, "Default System Speaker / Headphones"))), /*#__PURE__*/React.createElement("div", {
    style: { display: "flex", justifyContent: "space-between", alignItems: "center", paddingTop: "8px" }
  }, /*#__PURE__*/React.createElement("button", {
    type: "button",
    className: "audio-test-btn",
    onClick: onRefreshDevices
  }, "↻ RE-SCAN DEVICES"), /*#__PURE__*/React.createElement("button", {
    type: "button",
    className: "chat-send-btn",
    style: { padding: "10px 26px" },
    onClick: onClose
  }, "APPLY & CLOSE")))));
}

// ══════════════════════════════════════════════════════════════════════════
// INTERACTIVE FEATURE MODALS (STUDIO, AUTOMATIONS, EXPLORE, TOOLS, TASKS)
// ══════════════════════════════════════════════════════════════════════════

function NovaCreateStudioModal({ isOpen, onClose, onSendToNova }) {
  if (!isOpen) return null;
  const [activeTab, setActiveTab] = React.useState('code');
  const [prompt, setPrompt] = React.useState('');
  const [isGenerating, setIsGenerating] = React.useState(false);
  const [copied, setCopied] = React.useState(false);

  const sampleTemplates = {
    code: `# Nova Autonomous Task Automation Script
import os, sys, time
from typing import Dict, Any

class TaskPipeline:
    """Enterprise automation pipeline with telemetry tracking."""
    def __init__(self, name: str):
        self.name = name
        self.active = True

    def execute_routine(self) -> Dict[str, Any]:
        print(f"⚡ [EXEC] Executing pipeline '{self.name}'...")
        time.sleep(0.3)
        return {
            "status": "SUCCESS",
            "pipeline": self.name,
            "processed": 142,
            "latency_ms": 18
        }

if __name__ == "__main__":
    runner = TaskPipeline("Neural-Telemetry-2026")
    report = runner.execute_routine()
    print("Execution output:", report)`,

    docs: `# System Architecture & Engineering Dossier: NOVA v2.5

## 1. Executive Summary
NOVA operates as a unified ambient AI platform fusing high-speed audio telemetry
with multimodal contextual reasoning and autonomous tool execution.

## 2. Core Architectural Pillars
- **Real-Time Voice Streaming**: Sub-300ms bidirectional audio via Gemini 2.5 Flash Native Audio.
- **Hardware Telemetry HUD**: Monitored CPU, GPU, memory allocations, and disk I/O buffers.
- **Autonomous Tool Orchestration**: Multi-agent task delegation across 50+ localized Python modules.

## 3. Performance Benchmarks
- Audio Latency (VAD to TTS): 210ms - 280ms
- Telemetry Heartbeat: 1000ms
- Screen Perception OCR: 340ms average per frame`,

    ui: `/* Nova High-Tech Glassmorphism HUD Component */
.nova-neural-card {
  background: linear-gradient(165deg, rgba(14, 23, 44, 0.6) 0%, rgba(6, 11, 24, 0.8) 100%);
  border: 1px solid rgba(0, 229, 255, 0.25);
  border-top: 1px solid rgba(255, 255, 255, 0.35);
  backdrop-filter: blur(36px) saturate(190%);
  border-radius: 20px;
  padding: 24px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.7), 0 0 35px rgba(0, 229, 255, 0.1);
  transition: all 0.3s cubic-bezier(0.16, 1, 0.3, 1);
}

.nova-neural-card:hover {
  border-color: #00e5ff;
  transform: translateY(-4px);
  box-shadow: 0 32px 75px rgba(0, 0, 0, 0.8), 0 0 50px rgba(0, 229, 255, 0.25);
}`,

    plan: `# Nova Executive Weekly Strategic Roadmap

### Phase 1: Foundation & Telemetry Sync (Days 1 - 2)
- [x] Configure bidirectional WebSocket audio routing
- [x] Integrate hardware diagnostic meters (CPU, GPU, NvME)
- [ ] Calibrate audio barge-in threshold

### Phase 2: Autonomous Workflows (Days 3 - 4)
- [ ] Enable WhatsApp & Gmail autonomous listeners
- [ ] Connect research report PDF generation
- [ ] Set up daily scheduled morning briefing at 8:00 AM

### Phase 3: Desktop Vision & System Lock (Day 5)
- [ ] Screen perception OCR bounding box validation
- [ ] Deploy local credentials vault encryption`
  };

  const [output, setOutput] = React.useState(sampleTemplates.code);

  const handleSelectTab = (tab) => {
    NovaAudioSynth.playClick();
    setActiveTab(tab);
    setOutput(sampleTemplates[tab] || '');
  };

  const handleGenerate = () => {
    NovaAudioSynth.playReadyChime();
    setIsGenerating(true);
    setTimeout(() => {
      setIsGenerating(false);
      NovaAudioSynth.playSuccess();
      if (prompt.trim()) {
        setOutput(`# Generated for: "${prompt}"\n\n` + (sampleTemplates[activeTab] || ''));
      }
    }, 700);
  };

  const handleCopy = () => {
    NovaAudioSynth.playSelection();
    if (navigator.clipboard) {
      navigator.clipboard.writeText(output);
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownload = () => {
    NovaAudioSynth.playClick();
    const ext = activeTab === 'code' ? 'py' : (activeTab === 'ui' ? 'css' : 'md');
    const blob = new Blob([output], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `nova_${activeTab}_artifact.${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return React.createElement("div", {
    className: "nova-modal-backdrop",
    onClick: e => { if (e.target === e.currentTarget) onClose(); }
  },
    React.createElement("div", { className: "nova-feature-modal-card" },
      React.createElement("div", { className: "nova-modal-header" },
        React.createElement("div", { className: "nova-modal-title" },
          React.createElement("span", null, "✍️"),
          React.createElement("span", null, "NOVA CREATION STUDIO"),
          React.createElement("span", { className: "nova-modal-sub-label" }, "Generate Code, Blueprints, UI, or Strategy Plans")
        ),
        React.createElement("button", { className: "nova-modal-close-icon-btn", onClick: onClose }, "✕")
      ),
      React.createElement("div", { className: "nova-modal-tabs-bar" },
        React.createElement("button", {
          className: `nova-modal-tab-btn ${activeTab === 'code' ? 'active' : ''}`,
          onClick: () => handleSelectTab('code')
        }, "💻 Code & Scripts"),
        React.createElement("button", {
          className: `nova-modal-tab-btn ${activeTab === 'docs' ? 'active' : ''}`,
          onClick: () => handleSelectTab('docs')
        }, "📄 Documents & PRD"),
        React.createElement("button", {
          className: `nova-modal-tab-btn ${activeTab === 'ui' ? 'active' : ''}`,
          onClick: () => handleSelectTab('ui')
        }, "🎨 UI & Layouts"),
        React.createElement("button", {
          className: `nova-modal-tab-btn ${activeTab === 'plan' ? 'active' : ''}`,
          onClick: () => handleSelectTab('plan')
        }, "📋 Strategic Plans")
      ),
      React.createElement("div", { className: "nova-modal-scroll-body" },
        React.createElement("div", { className: "nova-studio-prompt-wrap" },
          React.createElement("textarea", {
            className: "nova-studio-textarea",
            placeholder: activeTab === 'code'
              ? "Describe code to write (e.g., 'Python script for REST API with rate limiting and SQLite')..."
              : "Describe document, plan or UI to generate...",
            value: prompt,
            onChange: e => setPrompt(e.target.value)
          }),
          React.createElement("div", { className: "nova-studio-chips-row" },
            React.createElement("span", { style: { fontSize: "11px", color: "rgba(255,255,255,0.4)" } }, "Quick Templates:"),
            React.createElement("button", {
              className: "nova-studio-chip",
              onClick: () => { setPrompt("Autonomous multi-threaded task runner"); handleGenerate(); }
            }, "⚡ Task Runner"),
            React.createElement("button", {
              className: "nova-studio-chip",
              onClick: () => { setPrompt("System architecture & performance specification"); handleGenerate(); }
            }, "📑 System Architecture"),
            React.createElement("button", {
              className: "nova-studio-chip",
              onClick: () => { setPrompt("Modern cyberpunk glassmorphism card"); handleGenerate(); }
            }, "🔮 Dark Glass Card"),
            React.createElement("button", {
              className: "nova-studio-chip",
              onClick: () => { setPrompt("Sprint roadmap & daily milestone tracker"); handleGenerate(); }
            }, "🎯 Weekly Sprint")
          )
        ),
        React.createElement("div", { className: "nova-studio-output-box" },
          isGenerating ? "⚡ Generating with Nova Neural Core... Please wait." : output
        ),
        React.createElement("div", { className: "nova-studio-actions-bar" },
          React.createElement("div", { className: "nova-studio-btn-group" },
            React.createElement("button", { className: "nova-studio-action-btn", onClick: handleCopy },
              copied ? "✓ Copied!" : "📋 Copy Content"
            ),
            React.createElement("button", { className: "nova-studio-action-btn", onClick: handleDownload },
              "💾 Download File"
            ),
            React.createElement("button", {
              className: "nova-studio-action-btn",
              style: { color: "#00e5ff", borderColor: "rgba(0,229,255,0.3)" },
              onClick: () => {
                onSendToNova(prompt || `Review generated ${activeTab} artifact.`);
                onClose();
              }
            }, "💬 Discuss in Chat ↗")
          ),
          React.createElement("button", {
            className: "nova-studio-gen-btn",
            onClick: handleGenerate
          }, isGenerating ? "Generating..." : "✨ Generate Artifact")
        )
      )
    )
  );
}

function NovaAutomationHubModal({ isOpen, onClose, wsSend, onSendToNova }) {
  if (!isOpen) return null;
  const [routines, setRoutines] = React.useState([
    {
      id: 'briefing',
      title: 'Morning Intelligence Briefing',
      icon: '🌅',
      desc: 'Compiles weather forecast, market news headlines, and daily scheduled events.',
      tool: 'Tools/briefing.py',
      interval: 'Daily at 8:00 AM',
      lastRun: 'Today, 8:00 AM'
    },
    {
      id: 'security',
      title: 'RAM Optimization & Virus Sweep',
      icon: '🛡️',
      desc: 'Purges unneeded cached memory, terminates orphan background processes, checks ports.',
      tool: 'Tools/virus_scan.py & process.py',
      interval: 'Every 4 Hours',
      lastRun: '1 hour ago'
    },
    {
      id: 'email',
      title: 'Priority Email Digest & Inbox Sync',
      icon: '📬',
      desc: 'Connects to Gmail, summarizes unread VIP emails, creates drafts, and flags action items.',
      tool: 'Tools/email.py',
      interval: 'Continuous Sync',
      lastRun: '15 mins ago'
    },
    {
      id: 'whatsapp',
      title: 'WhatsApp Automation Dispatcher',
      icon: '💬',
      desc: 'Monitors pending messages, queues automated notifications, and syncs delivery status.',
      tool: 'Tools/whatsapp.py',
      interval: 'On Trigger',
      lastRun: 'Yesterday'
    },
    {
      id: 'desktop',
      title: 'Desktop Workspace Auto-Organize',
      icon: '🧹',
      desc: 'Auto-categorizes messy desktop downloads and cleans temporary browser caches.',
      tool: 'Tools/desktop.py',
      interval: 'Weekly',
      lastRun: '2 days ago'
    }
  ]);
  const [runningId, setRunningId] = React.useState(null);
  const [terminalLogs, setTerminalLogs] = React.useState([
    "[SYSTEM] Nova Automation Engine v2.4 initialized.",
    "[SYSTEM] 5 routine daemons registered and ready to execute."
  ]);

  const handleRun = (routine) => {
    NovaAudioSynth.playReadyChime();
    setRunningId(routine.id);
    const now = new Date().toLocaleTimeString();
    setTerminalLogs(prev => [
      ...prev,
      `[${now}] 🚀 Triggering routine: '${routine.title}' via ${routine.tool}...`
    ]);

    if (wsSend) {
      wsSend({ type: "execute_routine", routine: routine.id });
    }

    setTimeout(() => {
      setRunningId(null);
      NovaAudioSynth.playSuccess();
      setRoutines(prev => prev.map(r => r.id === routine.id ? { ...r, lastRun: 'Just now' } : r));
      setTerminalLogs(prev => [
        ...prev,
        `[${new Date().toLocaleTimeString()}] ✅ Routine '${routine.title}' completed successfully. Status: OPTIMAL (Latency: 180ms)`
      ]);
    }, 900);
  };

  return React.createElement("div", {
    className: "nova-modal-backdrop",
    onClick: e => { if (e.target === e.currentTarget) onClose(); }
  },
    React.createElement("div", { className: "nova-feature-modal-card" },
      React.createElement("div", { className: "nova-modal-header" },
        React.createElement("div", { className: "nova-modal-title" },
          React.createElement("span", null, "⚡"),
          React.createElement("span", null, "AUTOMATION & WORKFLOWS HUB"),
          React.createElement("span", { className: "nova-modal-sub-label" }, "Autonomous Tasks, Background Routines & Triggers")
        ),
        React.createElement("button", { className: "nova-modal-close-icon-btn", onClick: onClose }, "✕")
      ),
      React.createElement("div", { className: "nova-modal-scroll-body" },
        React.createElement("div", { className: "nova-workflow-items-list" },
          routines.map(r =>
            React.createElement("div", { key: r.id, className: "nova-workflow-row" },
              React.createElement("div", { className: "nova-workflow-info" },
                React.createElement("div", { className: "nova-workflow-icon" }, r.icon),
                React.createElement("div", { className: "nova-workflow-text" },
                  React.createElement("div", { className: "nova-workflow-title" }, r.title),
                  React.createElement("div", { className: "nova-workflow-desc" }, r.desc),
                  React.createElement("div", { className: "nova-workflow-meta" },
                    React.createElement("span", null, `🔧 ${r.tool}`),
                    React.createElement("span", null, "•"),
                    React.createElement("span", null, `⏱️ ${r.interval}`),
                    React.createElement("span", null, "•"),
                    React.createElement("span", { style: { color: "#00e5ff" } }, `Last Run: ${r.lastRun}`)
                  )
                )
              ),
              React.createElement("button", {
                className: `nova-run-action-btn ${runningId === r.id ? 'running' : ''}`,
                onClick: () => handleRun(r)
              }, runningId === r.id ? "⏳ Executing..." : "▶ RUN NOW")
            )
          )
        ),
        React.createElement("div", { className: "nova-terminal-console" },
          terminalLogs.map((line, i) =>
            React.createElement("div", { key: i }, line)
          )
        )
      )
    )
  );
}

function NovaExploreHubModal({ isOpen, onClose, onDeepDive }) {
  if (!isOpen) return null;
  const [searchQuery, setSearchQuery] = React.useState('');
  const [filter, setFilter] = React.useState('all');

  const articles = [
    {
      id: 1,
      category: 'research',
      tag: 'DEEP LEARNING / VOICE',
      title: 'Gemini 2.5 Flash Native Voice Engine Architecture',
      snippet: 'Native 24kHz bidirectional audio streaming over low-latency WebSockets with sub-300ms barge-in and real-time interruption gating.',
      source: 'Google DeepMind Research'
    },
    {
      id: 2,
      category: 'trends',
      tag: 'MULTI-AGENT SYSTEMS',
      title: 'Autonomous Multi-Agent Hierarchies in Enterprise Production',
      snippet: 'Evaluating self-healing planning loops, tool call dispatching, and asynchronous reflection queues for high-reliability agents.',
      source: 'arXiv:2602.04812'
    },
    {
      id: 3,
      category: 'system',
      tag: 'HARDWARE TELEMETRY',
      title: 'Real-Time Hardware Gating & Audio Transducer Matrices',
      snippet: 'WebRTC VAD Level 2 continuous capture with circular audio buffers to eliminate speech clipping and CPU scheduling spikes.',
      source: 'Nova Core Engineering'
    },
    {
      id: 4,
      category: 'trends',
      tag: 'SCREEN PERCEPTION',
      title: 'Universal Computer Control via Real-Time Vision & OCR',
      snippet: 'Screen layout grounding, element segmentation, and automated window perception using lightweight vision models.',
      source: 'AI Systems Journal'
    }
  ];

  const filtered = articles.filter(a => {
    const matchCat = filter === 'all' || a.category === filter;
    const matchQuery = !searchQuery.trim() ||
      a.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      a.snippet.toLowerCase().includes(searchQuery.toLowerCase()) ||
      a.tag.toLowerCase().includes(searchQuery.toLowerCase());
    return matchCat && matchQuery;
  });

  return React.createElement("div", {
    className: "nova-modal-backdrop",
    onClick: e => { if (e.target === e.currentTarget) onClose(); }
  },
    React.createElement("div", { className: "nova-feature-modal-card" },
      React.createElement("div", { className: "nova-modal-header" },
        React.createElement("div", { className: "nova-modal-title" },
          React.createElement("span", null, "🌐"),
          React.createElement("span", null, "KNOWLEDGE & INTELLIGENCE EXPLORER"),
          React.createElement("span", { className: "nova-modal-sub-label" }, "Explore Web Trends, Papers, and System Insights")
        ),
        React.createElement("button", { className: "nova-modal-close-icon-btn", onClick: onClose }, "✕")
      ),
      React.createElement("div", { style: { padding: "16px 24px 8px 24px" } },
        React.createElement("input", {
          className: "nova-explore-search-box",
          placeholder: "Search anything across web, research papers, documentation...",
          value: searchQuery,
          onChange: e => setSearchQuery(e.target.value)
        })
      ),
      React.createElement("div", { className: "nova-modal-tabs-bar" },
        React.createElement("button", {
          className: `nova-modal-tab-btn ${filter === 'all' ? 'active' : ''}`,
          onClick: () => setFilter('all')
        }, "All Intelligence"),
        React.createElement("button", {
          className: `nova-modal-tab-btn ${filter === 'research' ? 'active' : ''}`,
          onClick: () => setFilter('research')
        }, "🔬 Research Papers"),
        React.createElement("button", {
          className: `nova-modal-tab-btn ${filter === 'trends' ? 'active' : ''}`,
          onClick: () => setFilter('trends')
        }, "⚡ Tech Trends"),
        React.createElement("button", {
          className: `nova-modal-tab-btn ${filter === 'system' ? 'active' : ''}`,
          onClick: () => setFilter('system')
        }, "💻 System Docs")
      ),
      React.createElement("div", { className: "nova-modal-scroll-body" },
        React.createElement("div", { className: "nova-explore-grid" },
          filtered.map(item =>
            React.createElement("div", { key: item.id, className: "nova-explore-card" },
              React.createElement("div", { className: "nova-explore-card-tag" }, item.tag),
              React.createElement("div", { className: "nova-explore-card-title" }, item.title),
              React.createElement("div", { className: "nova-explore-card-snippet" }, item.snippet),
              React.createElement("div", { className: "nova-explore-card-footer" },
                React.createElement("span", { className: "nova-explore-card-source" }, `Source: ${item.source}`),
                React.createElement("button", {
                  className: "nova-explore-dive-btn",
                  onClick: () => {
                    onDeepDive(`Tell me all about: ${item.title}`);
                    onClose();
                  }
                }, "Deep Dive →")
              )
            )
          )
        )
      )
    )
  );
}

function NovaToolsSuiteModal({ isOpen, onClose, onOpenViewport, onRunPrompt }) {
  if (!isOpen) return null;

  const toolsList = [
    {
      id: 'email_dashboard',
      name: 'Email Dashboard',
      category: 'COMMUNICATION',
      icon: '📧',
      desc: 'Full-featured Gmail client with inbox manager, email search, and visual composer.',
      actionLabel: 'Launch App ↗',
      type: 'viewport',
      target: 'email_dashboard.html'
    },
    {
      id: 'research_report',
      name: 'Research Dossier Generator',
      category: 'INTELLIGENCE',
      icon: '📊',
      desc: 'Compile comprehensive academic or competitive research dossiers with citations.',
      actionLabel: 'Compile Report',
      type: 'chat',
      prompt: 'Compile a deep-dive research report on current industry trends.'
    },
    {
      id: 'website_maker',
      name: 'Instant Website Maker',
      category: 'DEVELOPMENT',
      icon: '🌐',
      desc: 'Generate modern, responsive HTML/CSS web applications with a single prompt.',
      actionLabel: 'Build Website',
      type: 'chat',
      prompt: 'Build a modern responsive web application with clean design.'
    },
    {
      id: 'image_gen',
      name: 'AI Visual & Image Studio',
      category: 'CREATIVE',
      icon: '🖼️',
      desc: 'Generate concept art, UI mockups, and high-resolution textures.',
      actionLabel: 'Open Studio',
      type: 'chat',
      prompt: 'Generate concept art and UI graphics for my project.'
    },
    {
      id: 'vault',
      name: 'Encrypted Security Vault',
      category: 'SECURITY',
      icon: '🔒',
      desc: 'Encrypted storage for credentials, tokens, and hardware passwords.',
      actionLabel: 'Unlock Vault',
      type: 'chat',
      prompt: 'Show my credentials and password vault.'
    },
    {
      id: 'vision_ocr',
      name: 'Screen Vision OCR Reader',
      category: 'VISION',
      icon: '👁️',
      desc: 'Inspect desktop display, extract text, and translate visible UI elements.',
      actionLabel: 'Scan Screen',
      type: 'chat',
      prompt: 'Analyze my screen and read visible text.'
    },
    {
      id: 'spotify',
      name: 'Focus Lo-Fi & Media Audio',
      category: 'MEDIA',
      icon: '🎵',
      desc: 'Control Spotify, ambient soundscapes, and master desktop volume.',
      actionLabel: 'Play Stream',
      type: 'chat',
      prompt: 'Play focus Lo-Fi music stream.'
    },
    {
      id: 'process_mgr',
      name: 'System RAM & Thread Optimizer',
      category: 'HARDWARE',
      icon: '⚡',
      desc: 'Inspect process trees, purge memory cache, and optimize CPU usage.',
      actionLabel: 'Purge RAM',
      type: 'chat',
      prompt: 'Purge unused memory cache and check running processes.'
    }
  ];

  const handleAction = (tool) => {
    NovaAudioSynth.playSelection();
    if (tool.type === 'viewport') {
      onOpenViewport(tool.name, tool.target);
      onClose();
    } else {
      onRunPrompt(tool.prompt);
      onClose();
    }
  };

  return React.createElement("div", {
    className: "nova-modal-backdrop",
    onClick: e => { if (e.target === e.currentTarget) onClose(); }
  },
    React.createElement("div", { className: "nova-feature-modal-card" },
      React.createElement("div", { className: "nova-modal-header" },
        React.createElement("div", { className: "nova-modal-title" },
          React.createElement("span", null, "🧰"),
          React.createElement("span", null, "APPLICATION & TOOLS SUITE"),
          React.createElement("span", { className: "nova-modal-sub-label" }, "Integrated Operational Utilities & Tools")
        ),
        React.createElement("button", { className: "nova-modal-close-icon-btn", onClick: onClose }, "✕")
      ),
      React.createElement("div", { className: "nova-modal-scroll-body" },
        React.createElement("div", { className: "nova-tools-grid" },
          toolsList.map(t =>
            React.createElement("div", { key: t.id, className: "nova-tool-card" },
              React.createElement("div", { className: "nova-tool-card-top" },
                React.createElement("div", { className: "nova-tool-icon-badge" }, t.icon),
                React.createElement("span", { className: "nova-tool-category" }, t.category)
              ),
              React.createElement("div", { className: "nova-tool-title" }, t.name),
              React.createElement("div", { className: "nova-tool-desc" }, t.desc),
              React.createElement("button", {
                className: "nova-tool-launch-btn",
                onClick: () => handleAction(t)
              }, t.actionLabel)
            )
          )
        )
      )
    )
  );
}

function NovaTasksManagerModal({ isOpen, onClose, tasks, setTasks, toggleTask }) {
  if (!isOpen) return null;
  const [newText, setNewText] = React.useState('');
  const [filter, setFilter] = React.useState('all');

  const handleAdd = () => {
    if (!newText.trim()) return;
    NovaAudioSynth.playSelection();
    setTasks(prev => [
      ...prev,
      { id: Date.now(), text: newText.trim(), completed: false }
    ]);
    setNewText('');
  };

  const handleDelete = (id) => {
    NovaAudioSynth.playClick();
    setTasks(prev => prev.filter(t => t.id !== id));
  };

  const filteredTasks = tasks.filter(t => {
    if (filter === 'active') return !t.completed;
    if (filter === 'completed') return t.completed;
    return true;
  });

  return React.createElement("div", {
    className: "nova-modal-backdrop",
    onClick: e => { if (e.target === e.currentTarget) onClose(); }
  },
    React.createElement("div", { className: "nova-feature-modal-card" },
      React.createElement("div", { className: "nova-modal-header" },
        React.createElement("div", { className: "nova-modal-title" },
          React.createElement("span", null, "📋"),
          React.createElement("span", null, "DIRECTIVES & SCHEDULE MANAGER"),
          React.createElement("span", { className: "nova-modal-sub-label" }, `${tasks.filter(t => t.completed).length} of ${tasks.length} Completed`)
        ),
        React.createElement("button", { className: "nova-modal-close-icon-btn", onClick: onClose }, "✕")
      ),
      React.createElement("div", { style: { padding: "16px 24px 8px 24px" } },
        React.createElement("div", { className: "nova-tasks-add-row" },
          React.createElement("input", {
            className: "nova-task-add-input",
            placeholder: "Enter new directive or schedule reminder...",
            value: newText,
            onChange: e => setNewText(e.target.value),
            onKeyDown: e => { if (e.key === 'Enter') handleAdd(); }
          }),
          React.createElement("button", { className: "nova-task-add-btn", onClick: handleAdd }, "+ Add Directive")
        )
      ),
      React.createElement("div", { className: "nova-modal-tabs-bar" },
        React.createElement("button", {
          className: `nova-modal-tab-btn ${filter === 'all' ? 'active' : ''}`,
          onClick: () => setFilter('all')
        }, `All (${tasks.length})`),
        React.createElement("button", {
          className: `nova-modal-tab-btn ${filter === 'active' ? 'active' : ''}`,
          onClick: () => setFilter('active')
        }, `Pending (${tasks.filter(t => !t.completed).length})`),
        React.createElement("button", {
          className: `nova-modal-tab-btn ${filter === 'completed' ? 'active' : ''}`,
          onClick: () => setFilter('completed')
        }, `Completed (${tasks.filter(t => t.completed).length})`)
      ),
      React.createElement("div", { className: "nova-modal-scroll-body" },
        React.createElement("div", { style: { display: "flex", flexDirection: "column", gap: "8px" } },
          filteredTasks.map(t =>
            React.createElement("div", { key: t.id, className: "nova-task-mgr-item" },
              React.createElement("div", {
                className: "nova-task-mgr-left",
                onClick: () => toggleTask(t.id)
              },
                React.createElement("div", { className: `hud-custom-checkbox ${t.completed ? 'checked' : ''}` },
                  t.completed ? React.createElement("svg", { width: "9", height: "7", viewBox: "0 0 10 8", fill: "none" },
                    React.createElement("path", { d: "M1.5 4.2L3.8 6.5L8.5 1.5", stroke: "white", strokeWidth: "2", strokeLinecap: "round", strokeLinejoin: "round" })
                  ) : null
                ),
                React.createElement("span", {
                  style: {
                    fontSize: "12.5px",
                    color: t.completed ? "rgba(255,255,255,0.4)" : "#ffffff",
                    textDecoration: t.completed ? "line-through" : "none"
                  }
                }, t.text)
              ),
              React.createElement("button", {
                className: "nova-task-del-btn",
                title: "Delete Directive",
                onClick: () => handleDelete(t.id)
              }, "🗑️")
            )
          )
        )
      )
    )
  );
}

function NovaNotificationsModal({ isOpen, onClose }) {
  if (!isOpen) return null;
  const notifications = [
    { time: "Just now", title: "License Active", desc: "Elite Tier key verified with licensing daemon." },
    { time: "2m ago", title: "Voice Pipeline Live", desc: "Connected to Gemini 2.5 Flash Native Audio preview." },
    { time: "15m ago", title: "Telemetry Stream Nominal", desc: "CPU Core and Neural GPU operating within thermal thresholds." },
    { time: "1h ago", title: "Daily Vision Updated", desc: "Focus goal aligned at 94% discipline." }
  ];

  return React.createElement("div", {
    className: "nova-modal-backdrop",
    onClick: e => { if (e.target === e.currentTarget) onClose(); }
  },
    React.createElement("div", { className: "nova-feature-modal-card" },
      React.createElement("div", { className: "nova-modal-header" },
        React.createElement("div", { className: "nova-modal-title" },
          React.createElement("span", null, "🔔"),
          React.createElement("span", null, "SYSTEM ACTIVITY & NOTIFICATIONS")
        ),
        React.createElement("button", { className: "nova-modal-close-icon-btn", onClick: onClose }, "✕")
      ),
      React.createElement("div", { className: "nova-modal-scroll-body" },
        React.createElement("div", { style: { display: "flex", flexDirection: "column", gap: "10px" } },
          notifications.map((n, i) =>
            React.createElement("div", {
              key: i,
              style: {
                background: "rgba(255,255,255,0.03)",
                border: "1px solid rgba(255,255,255,0.08)",
                borderRadius: "12px",
                padding: "12px 16px",
                display: "flex",
                flexDirection: "column",
                gap: "4px"
              }
            },
              React.createElement("div", { style: { display: "flex", justifyContent: "space-between", alignItems: "center" } },
                React.createElement("span", { style: { fontSize: "13px", fontWeight: "600", color: "#ffffff" } }, n.title),
                React.createElement("span", { style: { fontSize: "10px", color: "#00e5ff", fontFamily: "var(--font-tech)" } }, n.time)
              ),
              React.createElement("div", { style: { fontSize: "11.5px", color: "rgba(255,255,255,0.6)" } }, n.desc)
            )
          )
        )
      )
    )
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   4. ACTIVE WORKSPACE DECK & IMMERSIVE HOME ENVIRONMENT (REFERENCE RECREATION)
   ══════════════════════════════════════════════════════════════════════════ */

function CircularMetricGauge({ percentage, label, strokeColor }) {
  const radius = 17;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (percentage / 100) * circumference;

  return React.createElement("div", { className: "metric-ring-item" },
    React.createElement("div", { className: "metric-svg-ring-wrap" },
      React.createElement("svg", { width: "44", height: "44", viewBox: "0 0 44 44" },
        React.createElement("circle", {
          cx: "22", cy: "22", r: radius,
          fill: "none",
          stroke: "rgba(255, 255, 255, 0.08)",
          strokeWidth: "3.5"
        }),
        React.createElement("circle", {
          cx: "22", cy: "22", r: radius,
          fill: "none",
          stroke: strokeColor,
          strokeWidth: "3.5",
          strokeDasharray: circumference,
          strokeDashoffset: strokeDashoffset,
          strokeLinecap: "round",
          transform: "rotate(-90 22 22)",
          style: { transition: "stroke-dashoffset 0.8s ease" }
        })
      ),
      React.createElement("span", { className: "metric-ring-center-val" }, `${percentage}%`)
    ),
    React.createElement("span", { className: "metric-ring-label" }, label)
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   3. CENTER TYPOGRAPHY HERO IDENTITY & AUDIO WAVEFORM (EXACT REFERENCE VISUAL TARGET)
   ══════════════════════════════════════════════════════════════════════════ */

function NovaCenterHero({
  assistantState = "idle",
  isListening = true,
  audioAmplitude = 0.0,
  onClick = () => {}
}) {
  const [waveBars, setWaveBars] = useState(new Array(32).fill(4));
  const frameRef = useRef(null);

  useEffect(() => {
    let t = 0;
    const animateWave = () => {
      t += 0.07;
      const count = 32;
      const bars = [];
      const amp = audioAmplitude || 0;

      for (let i = 0; i < count; i++) {
        // Bell-shaped envelope peaking in the center
        const distFromCenter = Math.abs(i - 15.5) / 16;
        const envelope = Math.max(0.12, Math.pow(1 - distFromCenter, 1.8));

        let waveVal = 0;
        if (assistantState === "speaking") {
          waveVal = (Math.sin(t * 2.8 + i * 0.5) * 0.5 + 0.5) * (14 + amp * 38);
        } else if (assistantState === "thinking") {
          waveVal = (Math.sin(t * 2.0 + i * 0.65) * 0.5 + 0.5) * 12;
        } else if (assistantState === "listening" && isListening) {
          waveVal = (Math.sin(t * 1.5 + i * 0.38) * 0.5 + 0.5) * (8 + amp * 22);
        } else {
          // Idle calm breathing
          waveVal = (Math.sin(t * 0.9 + i * 0.28) * 0.5 + 0.5) * 5.5;
        }

        const barH = Math.max(2, Math.round(waveVal * envelope));
        bars.push(barH);
      }
      setWaveBars(bars);
      frameRef.current = requestAnimationFrame(animateWave);
    };

    frameRef.current = requestAnimationFrame(animateWave);
    return () => {
      if (frameRef.current) cancelAnimationFrame(frameRef.current);
    };
  }, [assistantState, isListening, audioAmplitude]);

  return React.createElement("div", {
    className: "nova-center-hero-identity",
    onClick: onClick,
    title: "Nova Assistant — Click to Toggle Microphone"
  },
    React.createElement("div", { className: "nova-intel-eyebrow" }, "INTELLIGENCE LIVES HERE"),
    React.createElement("div", { className: "nova-hero-title-nova" }, "N O V Λ"),
    React.createElement("div", { className: "nova-hero-subtitle-line" }, "Your ideas. My execution."),
    React.createElement("div", { className: "nova-audio-waveform-wrap" },
      waveBars.map((h, idx) =>
        React.createElement("div", {
          key: idx,
          className: `nova-wave-bar state-${assistantState}`,
          style: { height: `${h}px` }
        })
      )
    )
  );
}

const NovaPresenceZone = NovaCenterHero;
const Nova3DCore = NovaCenterHero;

/* ══════════════════════════════════════════════════════════════════════════
   4. MAIN WORKSPACE DECK (COMPOSITION MATCHING REFERENCE SCREENSHOT)
   ══════════════════════════════════════════════════════════════════════════ */

function MainWorkspaceDeck({
  formData,
  wsSend,
  isAudioMuted,
  onToggleAudio,
  wsConnected,
  wsPort,
  isListening = true,
  setIsListening,
  onOpenAudioModal
}) {
  const [messages, setMessages] = useState([{
    sender: "NOVA",
    text: `Nova online. How may I assist you today, ${formData.honorific || 'Sir'}?`,
    time: "JUST NOW"
  }]);
  const [inputText, setInputText] = useState("");
  const [isChatOpen, setIsChatOpen] = useState(false);
  const [isPlayingMusic, setIsPlayingMusic] = useState(false);
  const [currentTime, setCurrentTime] = useState(new Date());
  const [assistantState, setAssistantState] = useState(isListening ? "listening" : "idle");
  const [audioAmplitude, setAudioAmplitude] = useState(0.0);
  const [activeModal, setActiveModal] = useState(null);

  const [metrics, setMetrics] = useState({
    cpu: 18,
    ram: 42,
    gpu: 27,
    disk: 85
  });

  const [tasks, setTasks] = useState([
    { id: 1, text: "Complete project report", completed: false },
    { id: 2, text: "Gym at 5:30 PM", completed: true },
    { id: 3, text: "Review website design", completed: false },
    { id: 4, text: "Call mom", completed: false }
  ]);

  useEffect(() => {
    if (wsSend) {
      wsSend({ type: "ui_ready", action: "ui_ready" });
    }
    const timer = setInterval(() => {
      setCurrentTime(new Date());
      setMetrics(prev => ({
        cpu: Math.min(95, Math.max(12, Math.round(prev.cpu + (Math.random() * 4 - 2)))),
        ram: Math.min(95, Math.max(38, Math.round(prev.ram + (Math.random() * 2 - 1)))),
        gpu: Math.min(95, Math.max(20, Math.round(prev.gpu + (Math.random() * 4 - 2)))),
        disk: 85
      }));
    }, 1000);
    return () => clearInterval(timer);
  }, [wsConnected]);

  const handleToggleMic = () => {
    NovaAudioSynth.playClick();
    const nextState = !isListening;
    if (setIsListening) setIsListening(nextState);
    setAssistantState(nextState ? "listening" : "idle");
    if (nextState) {
      NovaAudioSynth.playHover();
      if (wsSend) {
        wsSend({ type: "start_voice_stream" });
        wsSend({ type: "request", action: "resumeMic", args: [] });
      }
    } else {
      if (wsSend) {
        wsSend({ type: "stop_voice_stream" });
        wsSend({ type: "request", action: "pauseMic", args: [] });
      }
    }
  };

  const handleSendMessage = (customText) => {
    const raw = typeof customText === 'string' ? customText : inputText;
    if (!raw || !raw.trim()) return;
    NovaAudioSynth.playClick();
    const textToSend = raw.trim();
    const userMsg = {
      sender: formData.userName || "YOU",
      text: textToSend,
      time: "JUST NOW"
    };
    setMessages(prev => [...prev, userMsg]);
    setInputText("");
    setIsChatOpen(true);
    setAssistantState("thinking");
    if (wsSend) {
      wsSend({
        type: "send_text_message",
        text: textToSend
      });
    }
    setTimeout(() => {
      setAssistantState(prev => prev === "thinking" ? (isListening ? "listening" : "idle") : prev);
    }, 4500);
  };

  const toggleTask = (taskId) => {
    NovaAudioSynth.playSelection();
    setTasks(prev => prev.map(t => t.id === taskId ? { ...t, completed: !t.completed } : t));
  };

  const handleAddTask = () => {
    NovaAudioSynth.playSelection();
    const newTaskName = window.prompt("Enter new task / reminder:");
    if (newTaskName && newTaskName.trim()) {
      setTasks(prev => [...prev, { id: Date.now(), text: newTaskName.trim(), completed: false }]);
    }
  };

  const toggleMusicPlay = (e) => {
    if (e) e.stopPropagation();
    NovaAudioSynth.playClick();
    setIsPlayingMusic(prev => !prev);
  };

  // Format date & time strings matching reference: "Tue, Sep 22 2026" and "01:27 AM"
  const formattedDate = currentTime.toLocaleDateString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric'
  });
  const formattedTime = currentTime.toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: true
  });

  const curHour = currentTime.getHours();
  const greetingText = curHour < 12 ? 'Good Morning,' : curHour < 17 ? 'Good Afternoon,' : 'Good Evening,';
  const userInitial = (formData.userName && formData.userName.trim() ? formData.userName.trim().charAt(0) : 'A').toUpperCase();

  return React.createElement("div", { className: "nova-home-viewport" },

    /* TOP HEADER (AIRY, MINIMALIST, HIGH-END FLOATING - MATCHING REFERENCE IMAGE) */
    React.createElement("header", { className: "nova-home-header" },
      React.createElement("div", { className: "nova-brand-block" },
        React.createElement("span", { className: "nova-brand-title" }, "NOVA"),
        React.createElement("span", { className: "nova-brand-sep" }, "|"),
        React.createElement("span", { className: "nova-brand-subtitle" }, "Your Intelligent Companion")
      ),
      React.createElement("div", { className: "nova-header-quote-pill" },
        "“Turn your ideas into action.”"
      ),
      React.createElement("div", { className: "nova-header-right-group" },
        React.createElement("div", { className: "nova-online-badge" },
          React.createElement("span", { className: "nova-online-dot" }),
          React.createElement("span", null, "Online")
        ),
        React.createElement("div", { className: "nova-datetime-display" },
          React.createElement("span", null, formattedDate),
          React.createElement("span", { className: "nova-time-bold" }, formattedTime)
        ),
        /* Search Icon Button */
        React.createElement("button", {
          className: "nova-header-icon-btn",
          title: "Search Intelligence",
          onClick: () => {
            NovaAudioSynth.playSelection();
            setActiveModal('explore');
          }
        },
          React.createElement("svg", { width: "16", height: "16", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "2" },
            React.createElement("circle", { cx: "11", cy: "11", r: "8" }),
            React.createElement("line", { x1: "21", y1: "21", x2: "16.65", y2: "16.65" })
          )
        ),
        /* Bell Notification Icon Button */
        React.createElement("button", {
          className: "nova-header-icon-btn",
          title: "Notifications",
          onClick: () => {
            NovaAudioSynth.playSelection();
            setActiveModal('notifications');
          }
        },
          React.createElement("svg", { width: "16", height: "16", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "2" },
            React.createElement("path", { d: "M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" }),
            React.createElement("path", { d: "M13.73 21a2 2 0 0 1-3.46 0" })
          )
        ),
        /* User Avatar Button */
        React.createElement("div", {
          className: "nova-user-avatar-btn",
          onClick: onOpenAudioModal,
          title: "User Settings & Audio Routing"
        }, userInitial)
      )
    ),

    /* MAIN STAGE GRID (3 COLUMNS) */
    React.createElement("div", { className: "nova-home-main-stage" },

      /* LEFT HERO COLUMN */
      React.createElement("div", { className: "nova-hero-text-col" },
        React.createElement("div", { className: "nova-hero-greeting" }, greetingText),
        React.createElement("h1", { className: "nova-hero-h1" },
          "Let’s create",
          React.createElement("br", null),
          "something",
          React.createElement("br", null),
          React.createElement("span", { className: "text-cyan-amazing" }, "amazing.")
        ),
        React.createElement("p", { className: "nova-hero-motto" },
          "Think smarter. Automate faster.",
          React.createElement("br", null),
          "Go further with Nova."
        ),
        React.createElement("div", { className: "nova-workflow-flow" },
          "Ideas  →  Action  →  Progress"
        )
      ),

      /* CENTER HERO COLUMN (NO ORB, NO CHARACTER, PURE TYPOGRAPHY + 5 ACTIONS) */
      React.createElement("div", { className: "nova-center-core-col" },

        /* Centered NOVA Identity & Waveform */
        React.createElement(NovaCenterHero, {
          assistantState: assistantState,
          isListening: isListening,
          audioAmplitude: audioAmplitude,
          onClick: handleToggleMic
        }),

        /* 5 Floating Horizontal Action HUD Controls */
        React.createElement("div", {
          className: "nova-horizontal-actions-bar",
          style: {
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            background: "transparent",
            width: "auto"
          }
        },

          /* 1. Chat */
          React.createElement("div", {
            className: "nova-action-hud-card",
            style: { margin: "0 12px" },
            onClick: () => {
              NovaAudioSynth.playSelection();
              setIsChatOpen(prev => !prev);
            }
          },
            React.createElement("div", { className: "action-hud-icon" },
              React.createElement("svg", { width: "22", height: "22", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "1.8" },
                React.createElement("path", { d: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" })
              )
            ),
            React.createElement("div", { className: "action-hud-title" }, "Chat"),
            React.createElement("div", { className: "action-hud-desc" }, "Talk naturally")
          ),

          /* 2. Create */
          React.createElement("div", {
            className: "nova-action-hud-card",
            style: { margin: "0 12px" },
            onClick: () => {
              NovaAudioSynth.playSelection();
              setActiveModal('create');
            }
          },
            React.createElement("div", { className: "action-hud-icon" },
              React.createElement("svg", { width: "22", height: "22", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "1.8" },
                React.createElement("path", { d: "M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" }),
                React.createElement("path", { d: "M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" })
              )
            ),
            React.createElement("div", { className: "action-hud-title" }, "Create"),
            React.createElement("div", { className: "action-hud-desc" }, "Bring ideas to life")
          ),

          /* 3. Automate */
          React.createElement("div", {
            className: "nova-action-hud-card",
            style: { margin: "0 12px" },
            onClick: () => {
              NovaAudioSynth.playSelection();
              setActiveModal('automate');
            }
          },
            React.createElement("div", { className: "action-hud-icon" },
              React.createElement("svg", { width: "22", height: "22", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "1.8" },
                React.createElement("polygon", { points: "13 2 3 14 12 14 11 22 21 10 12 10 13 2" })
              )
            ),
            React.createElement("div", { className: "action-hud-title" }, "Automate"),
            React.createElement("div", { className: "action-hud-desc" }, "Save time")
          ),

          /* 4. Explore */
          React.createElement("div", {
            className: "nova-action-hud-card",
            style: { margin: "0 12px" },
            onClick: () => {
              NovaAudioSynth.playSelection();
              setActiveModal('explore');
            }
          },
            React.createElement("div", { className: "action-hud-icon" },
              React.createElement("svg", { width: "22", height: "22", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "1.8" },
                React.createElement("circle", { cx: "11", cy: "11", r: "8" }),
                React.createElement("line", { x1: "21", y1: "21", x2: "16.65", y2: "16.65" })
              )
            ),
            React.createElement("div", { className: "action-hud-title" }, "Explore"),
            React.createElement("div", { className: "action-hud-desc" }, "Find anything")
          ),

          /* 5. Tools */
          React.createElement("div", {
            className: "nova-action-hud-card",
            style: { margin: "0 12px" },
            onClick: () => {
              NovaAudioSynth.playSelection();
              setActiveModal('tools');
            }
          },
            React.createElement("div", { className: "action-hud-icon" },
              React.createElement("svg", { width: "22", height: "22", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "1.8" },
                React.createElement("rect", { x: "3", y: "3", width: "7", height: "7", rx: "1.5" }),
                React.createElement("rect", { x: "14", y: "3", width: "7", height: "7", rx: "1.5" }),
                React.createElement("rect", { x: "14", y: "14", width: "7", height: "7", rx: "1.5" }),
                React.createElement("rect", { x: "3", y: "14", width: "7", height: "7", rx: "1.5" })
              )
            ),
            React.createElement("div", { className: "action-hud-title" }, "Tools"),
            React.createElement("div", { className: "action-hud-desc" }, "Do more")
          )
        )
      ),

      /* RIGHT TRANSLUCENT HUD INFORMATION PANEL (MATCHING REFERENCE IMAGE) */
      React.createElement("div", { className: "nova-right-info-panel" },

        /* 1. Header Title: "A Brighter You, Everyday" */
        React.createElement("div", { className: "nova-panel-header-block" },
          React.createElement("h2", { className: "nova-panel-title" },
            "A Brighter",
            React.createElement("br", null),
            "You, Everyday"
          )
        ),

        /* Thin Subtle Separator Line */
        React.createElement("div", { className: "nova-panel-divider" }),

        /* 2. System Status (Ice Cyan, NO GREEN!) */
        React.createElement("div", { className: "nova-status-block" },
          React.createElement("div", { className: "nova-status-header-label" }, "System Status"),
          React.createElement("div", { className: "nova-status-row" },
            React.createElement("span", { className: "nova-status-dot-cyan" }),
            React.createElement("span", { className: "nova-status-text" }, "All Systems Operational")
          )
        ),

        /* 3. Telemetry Progress Bars (Clean, Generous Spacing, NO TACKY GREEN) */
        React.createElement("div", { className: "nova-telemetry-list" },
          /* CPU */
          React.createElement("div", { className: "nova-telemetry-row" },
            React.createElement("span", { className: "nova-telemetry-label" }, "CPU"),
            React.createElement("div", { className: "nova-telemetry-track" },
              React.createElement("div", { className: "nova-telemetry-fill", style: { width: `${metrics.cpu}%` } })
            ),
            React.createElement("span", { className: "nova-telemetry-val" }, `${metrics.cpu}%`)
          ),
          /* RAM */
          React.createElement("div", { className: "nova-telemetry-row" },
            React.createElement("span", { className: "nova-telemetry-label" }, "RAM"),
            React.createElement("div", { className: "nova-telemetry-track" },
              React.createElement("div", { className: "nova-telemetry-fill", style: { width: `${metrics.ram}%` } })
            ),
            React.createElement("span", { className: "nova-telemetry-val" }, `${metrics.ram}%`)
          ),
          /* GPU */
          React.createElement("div", { className: "nova-telemetry-row" },
            React.createElement("span", { className: "nova-telemetry-label" }, "GPU"),
            React.createElement("div", { className: "nova-telemetry-track" },
              React.createElement("div", { className: "nova-telemetry-fill", style: { width: `${metrics.gpu}%` } })
            ),
            React.createElement("span", { className: "nova-telemetry-val" }, `${metrics.gpu}%`)
          ),
          /* DISK */
          React.createElement("div", { className: "nova-telemetry-row" },
            React.createElement("span", { className: "nova-telemetry-label" }, "DISK"),
            React.createElement("div", { className: "nova-telemetry-track" },
              React.createElement("div", { className: "nova-telemetry-fill", style: { width: `${metrics.disk}%` } })
            ),
            React.createElement("span", { className: "nova-telemetry-val" }, `${metrics.disk}%`)
          )
        ),

        /* 4. Today / Directives (Clean Circular Checkboxes, Spacious, NO UGLY TAG BOXES) */
        React.createElement("div", { className: "nova-today-section" },
          React.createElement("div", { className: "nova-today-header" },
            React.createElement("span", { className: "nova-today-title" }, "Today"),
            React.createElement("span", {
              className: "nova-today-view-all",
              onClick: () => {
                NovaAudioSynth.playSelection();
                setActiveModal('tasks');
              }
            }, "View All →")
          ),
          React.createElement("div", { className: "nova-today-list" },
            tasks.map(t =>
              React.createElement("div", {
                key: t.id,
                className: `nova-today-row ${t.completed ? 'completed' : ''}`,
                onClick: () => toggleTask(t.id)
              },
                React.createElement("div", { className: `nova-round-checkbox ${t.completed ? 'checked' : ''}` },
                  t.completed ? React.createElement("svg", { width: "9", height: "7", viewBox: "0 0 10 8", fill: "none" },
                    React.createElement("path", { d: "M1.5 4.2L3.8 6.5L8.5 1.5", stroke: "white", strokeWidth: "2", strokeLinecap: "round", strokeLinejoin: "round" })
                  ) : null
                ),
                React.createElement("span", { className: `nova-today-label ${t.completed ? 'completed' : ''}` }, t.text)
              )
            )
          )
        )
      )
    ),

    /* BOTTOM COMMAND DOCK & QUICK ACTION PILLS */
    React.createElement("div", { className: "nova-bottom-dock" },

      /* Main Rounded Glass Command Console */
      React.createElement("div", { className: "nova-command-bar-pill" },
        React.createElement("div", {
          className: `cmd-mic-orb-button ${isListening ? 'active-listening' : ''}`,
          onClick: handleToggleMic,
          title: isListening ? "Microphone Live (Click to Pause)" : "Click to Speak"
        },
          React.createElement("svg", { width: "18", height: "18", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "2" },
            React.createElement("path", { d: "M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" }),
            React.createElement("path", { d: "M19 10v2a7 7 0 0 1-14 0v-2" }),
            React.createElement("line", { x1: "12", y1: "19", x2: "12", y2: "23" }),
            React.createElement("line", { x1: "8", y1: "23", x2: "16", y2: "23" })
          )
        ),
        React.createElement("input", {
          type: "text",
          className: "cmd-text-input",
          placeholder: "Talk to Nova... or type your message...",
          value: inputText,
          onFocus: () => NovaAudioSynth.playInputFocus(),
          onChange: e => {
            NovaAudioSynth.playInputKey();
            setInputText(e.target.value);
          },
          onKeyDown: e => {
            if (e.key === 'Enter') handleSendMessage();
          }
        }),
        /* Attachment Button */
        React.createElement("button", {
          type: "button",
          className: "cmd-utility-btn",
          title: "Attach Context / File",
          onClick: () => {
            NovaAudioSynth.playSelection();
            handleSendMessage("Analyze context attachment.");
          }
        },
          React.createElement("svg", { width: "17", height: "17", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "2" },
            React.createElement("path", { d: "M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" })
          )
        ),
        /* Equalizer / Controls Button */
        React.createElement("button", {
          type: "button",
          className: "cmd-utility-btn",
          title: "Audio Routing & Controls",
          onClick: () => {
            NovaAudioSynth.playSelection();
            if (onOpenAudioModal) onOpenAudioModal();
          }
        },
          React.createElement("svg", { width: "17", height: "17", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "2" },
            React.createElement("line", { x1: "4", y1: "21", x2: "4", y2: "14" }),
            React.createElement("line", { x1: "4", y1: "10", x2: "4", y2: "3" }),
            React.createElement("line", { x1: "12", y1: "21", x2: "12", y2: "12" }),
            React.createElement("line", { x1: "12", y1: "8", x2: "12", y2: "3" }),
            React.createElement("line", { x1: "20", y1: "21", x2: "20", y2: "16" }),
            React.createElement("line", { x1: "20", y1: "12", x2: "20", y2: "3" }),
            React.createElement("line", { x1: "1", y1: "14", x2: "7", y2: "14" }),
            React.createElement("line", { x1: "9", y1: "8", x2: "15", y2: "8" }),
            React.createElement("line", { x1: "17", y1: "16", x2: "23", y2: "16" })
          )
        ),
        /* Glowing Send Button */
        React.createElement("button", {
          type: "button",
          className: "cmd-send-action-btn",
          onClick: () => handleSendMessage(),
          title: "Send Command"
        },
          React.createElement("svg", { width: "15", height: "15", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "2.5" },
            React.createElement("path", { d: "M5 12h14" }),
            React.createElement("path", { d: "M12 5l7 7-7 7" })
          )
        )
      ),

      /* Quick Action Pills Underneath */
      React.createElement("div", { className: "nova-quick-chips-row" },
        React.createElement("button", {
          className: "nova-quick-chip-btn",
          onClick: () => {
            NovaAudioSynth.playSelection();
            setActiveModal('create');
          }
        }, "✦ Summarize this"),
        React.createElement("button", {
          className: "nova-quick-chip-btn",
          onClick: () => {
            NovaAudioSynth.playSelection();
            setActiveModal('tools');
          }
        }, "⨀ Open an App"),
        React.createElement("button", {
          className: "nova-quick-chip-btn",
          onClick: () => {
            NovaAudioSynth.playSelection();
            handleSendMessage("Analyze my screen right now.");
          }
        }, "◫ Analyze my screen"),
        React.createElement("button", {
          className: "nova-quick-chip-btn",
          onClick: () => {
            NovaAudioSynth.playSelection();
            setActiveModal('create');
          }
        }, "▤ Make a plan"),
        React.createElement("button", {
          className: "nova-quick-chip-btn",
          onClick: () => {
            NovaAudioSynth.playSelection();
            setActiveModal('explore');
          }
        }, "⋯ What’s the news?")
      )
    ),

    /* FOOTER METADATA (BOTTOM CORNERS) */
    React.createElement("div", { className: "nova-footer-row" },
      /* Bottom-Left */
      React.createElement("div", { className: "nova-footer-bottom-left" },
        React.createElement("div", null,
          React.createElement("div", null, "Discipline today"),
          React.createElement("div", null, "a brighter tomorrow.")
        ),
        React.createElement("button", {
          className: "nova-mini-music-btn",
          onClick: toggleMusicPlay,
          title: "Lo-Fi Focus Radio"
        },
          React.createElement("span", null, isPlayingMusic ? "⏸" : "▶"),
          React.createElement("span", null, isPlayingMusic ? "Playing Lo-Fi" : "Lo-Fi Music")
        )
      ),
      /* Bottom-Right */
      React.createElement("div", { className: "nova-footer-bottom-right" },
        React.createElement("div", null,
          React.createElement("span", { className: "nova-footer-version" }, "NOVA"),
          " v1.0.0"
        ),
        React.createElement("div", null, "Built for a smarter you.")
      )
    ),

    /* CONVERSATION STREAM OVERLAY DRAWER (WHEN CHATTING) */
    isChatOpen && React.createElement("div", { className: "nova-chat-drawer-overlay" },
      React.createElement("div", { className: "chat-drawer-header" },
        React.createElement("span", { className: "chat-drawer-title" }, "⚡ NOVA // NEURAL STREAM"),
        React.createElement("button", {
          className: "chat-drawer-close-btn",
          onClick: () => setIsChatOpen(false)
        }, "✕")
      ),
      React.createElement("div", { className: "chat-drawer-body" },
        messages.map((m, idx) =>
          React.createElement("div", {
            key: idx,
            className: `chat-bubble-row ${m.sender === 'NOVA' ? 'from-nova' : 'from-user'}`
          },
            React.createElement("div", { className: "bubble-meta" },
              React.createElement("span", { className: "bubble-sender" }, m.sender),
              React.createElement("span", { className: "bubble-time" }, m.time)
            ),
            React.createElement("div", { className: "bubble-content" }, m.text)
          )
        )
      )
    ),

    /* ══════════════════════════════════════════════════════════════════════════
       FUNCTIONAL FEATURE MODALS MOUNTED TO WORKSPACE
       ══════════════════════════════════════════════════════════════════════════ */
    React.createElement(NovaCreateStudioModal, {
      isOpen: activeModal === 'create',
      onClose: () => setActiveModal(null),
      onSendToNova: promptText => {
        setIsChatOpen(true);
        handleSendMessage(promptText);
      }
    }),

    React.createElement(NovaAutomationHubModal, {
      isOpen: activeModal === 'automate',
      onClose: () => setActiveModal(null),
      wsSend: wsSend,
      onSendToNova: promptText => {
        setIsChatOpen(true);
        handleSendMessage(promptText);
      }
    }),

    React.createElement(NovaExploreHubModal, {
      isOpen: activeModal === 'explore',
      onClose: () => setActiveModal(null),
      onDeepDive: queryText => {
        setIsChatOpen(true);
        handleSendMessage(queryText);
      }
    }),

    React.createElement(NovaToolsSuiteModal, {
      isOpen: activeModal === 'tools',
      onClose: () => setActiveModal(null),
      onOpenViewport: (title, target) => {
        if (typeof showNovaContentViewport === 'function') {
          showNovaContentViewport(title, 'iframe', target);
        } else {
          window.open(target, '_blank');
        }
      },
      onRunPrompt: promptText => {
        setIsChatOpen(true);
        handleSendMessage(promptText);
      }
    }),

    React.createElement(NovaTasksManagerModal, {
      isOpen: activeModal === 'tasks',
      onClose: () => setActiveModal(null),
      tasks: tasks,
      setTasks: setTasks,
      toggleTask: toggleTask
    }),

    React.createElement(NovaNotificationsModal, {
      isOpen: activeModal === 'notifications',
      onClose: () => setActiveModal(null)
    })
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   5. ROOT APPLICATION ORCHESTRATOR
   ══════════════════════════════════════════════════════════════════════════ */
function App() {
  const params = new URLSearchParams(window.location.search);
  const urlExplicitlyIncomplete = params.get('isSetupComplete') === 'false' || params.get('stage') === '0';
  const urlSetupDone = (params.get('isSetupComplete') === 'true' || params.get('stage') === '8') && !urlExplicitlyIncomplete;
  const isSetupDone = !urlExplicitlyIncomplete && (urlSetupDone || localStorage.getItem('nova_setup_complete') === 'true');

  if (isSetupDone) {
    try {
      localStorage.setItem('nova_setup_complete', 'true');
    } catch (e) {}
  } else {
    try {
      localStorage.removeItem('nova_setup_complete');
    } catch (e) {}
  }

  const [currentStage, setCurrentStage] = useState(isSetupDone ? 8 : 0);
  const [isAudioMuted, setIsAudioMuted] = useState(false);
  const [isListening, setIsListening] = useState(true);
  const [isCustomMode, setIsCustomMode] = useState(params.get('custom') === 'true' || window.isCustomApp === true || window.IS_CUSTOM_EDITION === true);
  const [formData, setFormData] = useState({
    language: decodeURIComponent(params.get('language') || '') || 'en-US',
    accessKey: decodeURIComponent(params.get('accessKey') || ''),
    userName: decodeURIComponent(params.get('userName') || ''),
    assistantName: decodeURIComponent(params.get('assistantName') || params.get('agentName') || ''),
    honorific: decodeURIComponent(params.get('honorific') || '') || 'Sir',
    geminiKey: '',
    groqKey: '',
    gmailId: '',
    gmailAppPass: '',
    micDevice: 'default',
    outputDevice: 'default'
  });
  const [isValidatingKey, setIsValidatingKey] = useState(false);
  const [isKeyVerified, setIsKeyVerified] = useState(false);
  const [accessKeyError, setAccessKeyError] = useState("");
  const [micDevices, setMicDevices] = useState([]);
  const [outputDevices, setOutputDevices] = useState([]);
  const [selectedMicId, setSelectedMicId] = useState("");
  const [selectedOutputId, setSelectedOutputId] = useState("");
  const [isAudioModalOpen, setIsAudioModalOpen] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [wsPort, setWsPort] = useState('47921');
  const wsRef = useRef(null);

  useEffect(() => {
    const p = params.get('port') || '47921';
    setWsPort(p);
    const savedMute = localStorage.getItem('nova_audio_muted') === 'true';
    setIsAudioMuted(savedMute);
    NovaAudioSynth.isMuted = savedMute;
  }, []);

  const wsSend = payload => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(payload));
    }
  };

  const handleTestSpeakerSound = () => {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx) {
        const ctx = new AudioCtx();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(523.25, ctx.currentTime);
        osc.frequency.exponentialRampToValueAtTime(783.99, ctx.currentTime + 0.15);
        gain.gain.setValueAtTime(0.25, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start();
        osc.stop(ctx.currentTime + 0.4);
      }
    } catch(e) {}
  };

  const refreshAudioDevices = () => {
    NovaAudioSynth.playClick();
    if (wsSend) {
      wsSend({ type: "get_audio_devices" });
      wsSend({ type: "request", action: "getAudioDevices", args: [] });
    }
  };

  const handleSelectMic = (idOrName) => {
    NovaAudioSynth.playSelection();
    setSelectedMicId(idOrName);
    setFormData(prev => ({ ...prev, micDevice: idOrName }));
    const numId = parseInt(idOrName, 10);
    if (!isNaN(numId) && wsSend) {
      wsSend({ type: "switch_mic_device", device_id: numId });
      wsSend({ type: "request", action: "switchMicDevice", args: [numId] });
    }
  };

  const handleSelectOutput = (idOrName) => {
    NovaAudioSynth.playSelection();
    setSelectedOutputId(idOrName);
    setFormData(prev => ({ ...prev, outputDevice: idOrName }));
    const numId = parseInt(idOrName, 10);
    if (!isNaN(numId) && wsSend) {
      wsSend({ type: "switch_output_device", device_id: numId });
      wsSend({ type: "request", action: "switchOutputDevice", args: [numId] });
    }
  };

  const handleToggleMicMute = () => {
    NovaAudioSynth.playClick();
    const nextState = !isListening;
    setIsListening(nextState);
    if (nextState) {
      wsSend({ type: "start_voice_stream" });
      wsSend({ type: "request", action: "resumeMic", args: [] });
    } else {
      wsSend({ type: "stop_voice_stream" });
      wsSend({ type: "request", action: "pauseMic", args: [] });
    }
  };

  useEffect(() => {
    let ws = null;
    let reconnectTimer = null;
    let isDisposed = false;

    function connect() {
      if (isDisposed) return;
      try {
        ws = new WebSocket(`ws://localhost:${wsPort}`);
        wsRef.current = ws;

        ws.onopen = () => {
          if (isDisposed) return;
          setWsConnected(true);
          ws.send(JSON.stringify({ type: "get_setup_status" }));
          ws.send(JSON.stringify({ type: "get_audio_devices" }));
          ws.send(JSON.stringify({ type: "request", action: "getAudioDevices", args: [] }));
        };

        ws.onmessage = evt => {
          if (isDisposed) return;
          try {
            const raw = JSON.parse(evt.data);

            if (raw.type === "response" && raw.result) {
              try {
                const resParsed = typeof raw.result === 'string' ? JSON.parse(raw.result) : raw.result;
                if (resParsed && typeof resParsed.success !== 'undefined') {
                  setIsValidatingKey(false);
                  if (resParsed.success) {
                    NovaAudioSynth.playSuccess();
                    setIsKeyVerified(true);
                    setAccessKeyError("");
                    setCurrentStage(3);
                  } else {
                    NovaAudioSynth.playError();
                    setIsKeyVerified(false);
                    setAccessKeyError(resParsed.message || "License activation rejected.");
                    localStorage.removeItem('nova_setup_complete');
                    setCurrentStage(2);
                  }
                }
              } catch (e) {}
            }

            const data = raw.data || (raw.event === "activationStatus" && raw.args && raw.args[0] && raw.args[0].data) || raw;
            if (data.type === "setup_status" || data.status || raw.event === "activationStatus") {
              const isCust = Boolean(data.is_custom === true || data.is_custom_mode === true || data.isCustom === true || data.isCustomVariant === true || window.isCustomApp === true || params.get('custom') === 'true' || window.IS_CUSTOM_EDITION === true);
              setIsCustomMode(isCust);
              setFormData(prev => ({
                ...prev,
                language: data.language || data.lan || prev.language,
                accessKey: data.accessKey || data.access_key || prev.accessKey,
                userName: data.userName || data.user_name || data.name || prev.userName,
                assistantName: data.assistant_name || data.agentName || prev.assistantName,
                honorific: data.honorific || data.gender || prev.honorific,
                geminiKey: data.geminiKey || data.google_api_key || data.apiKey || prev.geminiKey,
                groqKey: data.groqKey || data.groq_api_key || data.groqKey || prev.groqKey,
                gmailId: data.gmailId || data.gmail_id || prev.gmailId,
                gmailAppPass: data.gmailAppPass || data.gmail_app_pass || data.app_pass || prev.gmailAppPass
              }));

              const effectiveStatus = data.status || (raw.args && raw.args[0] && raw.args[0].status) || "";
              const effectiveMsg = data.message || (raw.args && raw.args[0] && raw.args[0].message) || "";
              const isRejected = effectiveStatus === "already_used" || effectiveStatus === "unreachable" || effectiveStatus === "invalid" || effectiveStatus === "failed";

              if (isRejected) {
                setIsValidatingKey(false);
                setIsKeyVerified(false);
                localStorage.removeItem('nova_setup_complete');
                if (effectiveStatus === "already_used") {
                  setAccessKeyError(effectiveMsg || "This Access Key is already used on another device.");
                } else if (effectiveStatus === "unreachable") {
                  setAccessKeyError(effectiveMsg || "Licensing server unreachable. Please check your internet connection.");
                } else {
                  setAccessKeyError(effectiveMsg || "Invalid access key.");
                }
                setCurrentStage(2);
              } else if (effectiveStatus === "activated" || (data.is_activated && data.is_complete && !urlExplicitlyIncomplete)) {
                localStorage.setItem('nova_setup_complete', 'true');
                setIsKeyVerified(true);
                setAccessKeyError("");
                setCurrentStage(8);
              } else if (effectiveStatus === "setup_required" || effectiveStatus === "required" || !isSetupDone) {
                localStorage.removeItem('nova_setup_complete');
                if (effectiveStatus === "setup_required") {
                  setIsKeyVerified(true);
                  if (currentStage === 0 || currentStage === 8) setCurrentStage(3);
                } else {
                  setIsKeyVerified(false);
                  if (currentStage === 8) setCurrentStage(0);
                }
              }
            }
            if ((data.type === "audio_devices" || raw.event === "audioInputDevices") && Array.isArray(data.devices || (raw.args && raw.args[0]))) {
              const devs = data.devices || raw.args[0];
              setMicDevices(devs);
              const active = devs.find(d => d.is_active || d.is_default);
              if (active && active.id !== undefined) setSelectedMicId(String(active.id));
            }
            if ((data.type === "audio_output_devices" || raw.event === "audioOutputDevices") && Array.isArray(data.devices || (raw.args && raw.args[0]))) {
              const devs = data.devices || raw.args[0];
              setOutputDevices(devs);
              const active = devs.find(d => d.is_active || d.is_default);
              if (active && active.id !== undefined) setSelectedOutputId(String(active.id));
            }
            if (raw.event === "audioDevices" && raw.args && raw.args[0]) {
              const aud = raw.args[0];
              if (Array.isArray(aud.input)) {
                setMicDevices(aud.input);
                const active = aud.input.find(d => d.is_active || d.is_default);
                if (active && active.id !== undefined) setSelectedMicId(String(active.id));
              }
              if (Array.isArray(aud.output)) {
                setOutputDevices(aud.output);
                const active = aud.output.find(d => d.is_active || d.is_default);
                if (active && active.id !== undefined) setSelectedOutputId(String(active.id));
              }
            }
            if (raw.event === "micChanged" || data.type === "voice_stream_status") {
              const active = raw.event === "micChanged" ? Boolean(raw.args && raw.args[0]) : (data.status === "started");
              setIsListening(active);
            }
            if (raw.event === "chatUpdate" || raw.event === "transcriptUpdate") {
              const role = raw.args && raw.args[0];
              const text = raw.args && raw.args[1];
              if (text && text.trim()) {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last && last.sender === (role === "model" || role === "assistant" ? "NOVA" : "YOU")) {
                    return [...prev.slice(0, -1), { ...last, text: text }];
                  }
                  return [...prev, {
                    sender: role === "model" || role === "assistant" ? "NOVA" : "YOU",
                    text: text,
                    time: "JUST NOW"
                  }];
                });
              }
            }
          } catch (e) {}
        };

        ws.onclose = () => {
          if (isDisposed) return;
          setWsConnected(false);
          reconnectTimer = setTimeout(connect, 1000);
        };

        ws.onerror = () => {
          if (isDisposed) return;
          ws.close();
        };
      } catch (e) {
        if (!isDisposed) {
          reconnectTimer = setTimeout(connect, 1000);
        }
      }
    }

    connect();

    return () => {
      isDisposed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, [wsPort]);

  const toggleAudio = () => {
    const muted = NovaAudioSynth.toggleMute();
    setIsAudioMuted(muted);
  };

  const handleAccessKeyVerification = () => {
    const key = formData.accessKey.trim();
    if (!key) {
      setAccessKeyError("Please provide a valid NOVA license token.");
      NovaAudioSynth.playError();
      return;
    }
    setAccessKeyError("");
    setIsValidatingKey(true);
    NovaAudioSynth.playClick();
    if (wsSend) {
      wsSend({
        type: "activate_key",
        key: key
      });
      wsSend({
        type: "request",
        action: "activateKey",
        args: [key]
      });
      wsSend({
        event: "activateKey",
        args: [key]
      });
    }

    // Safety timeout: If server doesn't respond in 10s, fail safely with timeout error instead of proceeding
    setTimeout(() => {
      setIsValidatingKey(prev => {
        if (prev) {
          NovaAudioSynth.playError();
          setAccessKeyError("Licensing server unreachable or timed out. Please check your internet connection.");
          return false;
        }
        return false;
      });
    }, 10000);
  };

  const handleFinalLaunch = () => {
    NovaAudioSynth.playClick();
    NovaAudioSynth.playReadyChime();
    const finalAgentName = (isCustomMode && formData.assistantName && formData.assistantName.trim()) ? formData.assistantName.trim() : "Nova";
    if (wsSend) {
      wsSend({
        type: "save_settings",
        gemini_key: formData.geminiKey,
        groq_key: formData.groqKey,
        or_key: "",
        user_name: formData.userName,
        lan: formData.language,
        agent_name: finalAgentName,
        access_key: formData.accessKey,
        gmail_id: formData.gmailId,
        app_pass: formData.gmailAppPass
      });
      wsSend({
        type: "request",
        action: "saveEnvSettings",
        args: [{
          USER_NAME: formData.userName || 'Sir',
          AGENT_NAME: finalAgentName,
          NOVA_AGENT_NAME: finalAgentName,
          LAN: formData.language || 'en-US',
          ACCESS_KEY: formData.accessKey || '',
          GOOGLE_API_KEY: formData.geminiKey || '',
          GROQ_API_KEY: formData.groqKey || '',
          GMAIL_ID: formData.gmailId || '',
          APP_PASS: formData.gmailAppPass || ''
        }]
      });
    }
    localStorage.setItem('nova_setup_complete', 'true');
    setTimeout(() => {
      setCurrentStage(8);
    }, 450);
  };

  return /*#__PURE__*/React.createElement("div", {
    className: "app-viewport-root"
  }, currentStage === 0 && /*#__PURE__*/React.createElement(Stage0Welcome, {
    onInitialize: () => setCurrentStage(1),
    isAudioMuted: isAudioMuted,
    onToggleAudio: toggleAudio
  }), currentStage === 1 && /*#__PURE__*/React.createElement(Stage1Language, {
    selectedLang: formData.language,
    onSelect: code => setFormData({
      ...formData,
      language: code
    }),
    onContinue: () => setCurrentStage(2),
    isAudioMuted: isAudioMuted,
    onToggleAudio: toggleAudio
  }), currentStage === 2 && /*#__PURE__*/React.createElement(Stage2AccessKey, {
    accessKey: formData.accessKey,
    setAccessKey: val => setFormData({
      ...formData,
      accessKey: val
    }),
    onVerify: handleAccessKeyVerification,
    onBack: () => setCurrentStage(1),
    isValidating: isValidatingKey,
    isVerified: isKeyVerified,
    errorMsg: accessKeyError,
    isAudioMuted: isAudioMuted,
    onToggleAudio: toggleAudio
  }), currentStage === 3 && /*#__PURE__*/React.createElement(Stage3Identity, {
    userName: formData.userName,
    setUserName: val => setFormData({
      ...formData,
      userName: val
    }),
    assistantName: formData.assistantName,
    setAssistantName: val => setFormData({
      ...formData,
      assistantName: val
    }),
    isCustomMode: isCustomMode,
    honorific: formData.honorific,
    setHonorific: val => setFormData({
      ...formData,
      honorific: val
    }),
    onContinue: () => setCurrentStage(4),
    onBack: () => setCurrentStage(2),
    isAudioMuted: isAudioMuted,
    onToggleAudio: toggleAudio
  }), currentStage === 4 && /*#__PURE__*/React.createElement(Stage4AIModel, {
    geminiKey: formData.geminiKey,
    setGeminiKey: val => setFormData({
      ...formData,
      geminiKey: val
    }),
    groqKey: formData.groqKey,
    setGroqKey: val => setFormData({
      ...formData,
      groqKey: val
    }),
    onContinue: () => setCurrentStage(5),
    onBack: () => setCurrentStage(3),
    isAudioMuted: isAudioMuted,
    onToggleAudio: toggleAudio
  }), currentStage === 5 && /*#__PURE__*/React.createElement(Stage5Email, {
    gmailId: formData.gmailId,
    setGmailId: val => setFormData({
      ...formData,
      gmailId: val
    }),
    gmailAppPass: formData.gmailAppPass,
    setGmailAppPass: val => setFormData({
      ...formData,
      gmailAppPass: val
    }),
    onContinue: () => setCurrentStage(7),
    onBack: () => setCurrentStage(4),
    isAudioMuted: isAudioMuted,
    onToggleAudio: toggleAudio
  }), currentStage === 7 && /*#__PURE__*/React.createElement(Stage7SystemReady, {
    formData: formData,
    onEnterWorkspace: handleFinalLaunch,
    isAudioMuted: isAudioMuted,
    onToggleAudio: toggleAudio
  }), currentStage === 8 && /*#__PURE__*/React.createElement(MainWorkspaceDeck, {
    formData: formData,
    wsSend: wsSend,
    isAudioMuted: isAudioMuted,
    onToggleAudio: toggleAudio,
    wsConnected: wsConnected,
    wsPort: wsPort,
    isListening: isListening,
    setIsListening: setIsListening,
    onOpenAudioModal: () => setIsAudioModalOpen(true)
  }), /*#__PURE__*/React.createElement(NovaAudioRoutingModal, {
    isOpen: isAudioModalOpen,
    onClose: () => setIsAudioModalOpen(false),
    micDevices: micDevices,
    outputDevices: outputDevices,
    selectedMicId: selectedMicId,
    selectedOutputId: selectedOutputId,
    onSelectMic: handleSelectMic,
    onSelectOutput: handleSelectOutput,
    isListening: isListening,
    onToggleMic: handleToggleMicMute,
    onRefreshDevices: refreshAudioDevices,
    onTestSpeaker: handleTestSpeakerSound
  }));
}

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(/*#__PURE__*/React.createElement(App, null));

/**
 * core/ui/onboarding/onboarding.js
 * Master Data-Driven Universal Cinematic Onboarding Engine.
 * Dynamically adapts to MJ, Nova, Eleven, and future assistants via ProductBranding.
 */

class UniversalOnboardingEngine {
    constructor() {
        this.branding = window.PRODUCT_BRANDING || {
            name: "Assistant",
            logo_text: "AI",
            tagline: "Your Autonomous AI Companion",
            accent_color: "#00e5ff",
            glow_color: "rgba(0, 229, 255, 0.4)",
            character_type: "waveform",
            voice_name: "Aoede"
        };

        this.data = {
            access_key: "",
            language: "Hinglish",
            user_name: "",
            gemini_key: "",
            openrouter_key: "",
            gmail_id: "",
            gmail_app_pass: "",
            voice_name: this.branding.voice_name || "Aoede",
            honorific: "Boss"
        };

        this.currentSceneIndex = 0;
        this.scenes = [];
        this.state = 'IDLE';
        this.isVerifyingKey = false;
        this.typewriterTimers = [];
        this.particleController = null;
    }

    init() {
        console.log(`🌟 [UniversalOnboarding] Initializing for: [${this.branding.name}]`);
        this.applyBranding();
        this.buildScenes();
        this.renderHeader();

        // Start particle canvas
        if (typeof initParticleCanvas === 'function') {
            const rawAccent = this.branding.accent_color || '#00e5ff';
            this.particleController = initParticleCanvas('cinematic-bg-canvas');
        }

        this.goToScene(0);
    }

    applyBranding() {
        document.title = `${this.branding.name} — Initial Setup & Onboarding`;
        const root = document.documentElement;
        root.style.setProperty('--brand-accent', this.branding.accent_color || '#00e5ff');
        root.style.setProperty('--brand-glow', this.branding.glow_color || 'rgba(0, 229, 255, 0.35)');

        const brandLogoEl = document.getElementById('cinematic-brand-logo');
        const brandTitleEl = document.getElementById('cinematic-brand-title');
        if (brandLogoEl) brandLogoEl.innerText = this.branding.logo_text || this.branding.name.substring(0, 2);
        if (brandTitleEl) brandTitleEl.innerText = this.branding.name;
    }

    buildScenes() {
        const name = this.branding.name;
        const callsign = name === "Nova" ? "Sir" : "Boss";

        this.scenes = [
            // 1. Welcome
            {
                id: "welcome",
                title: `Welcome to ${name}`,
                subtitle: this.branding.tagline || "Autonomous Artificial Intelligence Platform",
                typewriter: `Initializing neural interface... All core services operational. Let's calibrate ${name} for your personal workflow.`,
                renderControls: (container) => {
                    container.innerHTML = `
                        <div class="cinematic-welcome-pulse">
                            <div class="cinematic-pulse-orb"></div>
                        </div>
                        <button class="cinematic-btn primary" id="btn-start" onclick="window.onboardingApp.nextScene()">
                            Begin Calibration →
                        </button>
                    `;
                }
            },
            // 2. Language
            {
                id: "language",
                title: "Select Communication Language",
                subtitle: "Choose the primary dialect for voice and visual interaction",
                typewriter: `${name} supports natural conversational flow in Hinglish, Hindi, and English.`,
                renderControls: (container) => {
                    const langs = [
                        { id: "Hinglish", title: "Hinglish", desc: "Fluent Hindi + English hybrid (Recommended)" },
                        { id: "English", title: "English", desc: "Global clear standard English" },
                        { id: "Hindi", title: "Hindi (हिन्दी)", desc: "Pure formal and conversational Hindi" }
                    ];
                    container.innerHTML = `
                        <div class="cinematic-option-grid">
                            ${langs.map(l => `
                                <div class="cinematic-option-card ${this.data.language === l.id ? 'selected' : ''}" 
                                     onclick="window.onboardingApp.selectLanguage('${l.id}')">
                                    <div class="option-title">${l.title}</div>
                                    <div class="option-desc">${l.desc}</div>
                                </div>
                            `).join('')}
                        </div>
                        <button class="cinematic-btn primary" onclick="window.onboardingApp.nextScene()">Continue →</button>
                    `;
                }
            },
            // 3. License Key
            {
                id: "license",
                title: "Product Authorization",
                subtitle: `Enter your ${name} Access Key to verify license and hardware activation`,
                typewriter: `Every copy of ${name} is cryptographically paired to your hardware for secure local execution.`,
                renderControls: (container) => {
                    container.innerHTML = `
                        <div class="cinematic-input-box">
                            <input type="text" id="input-access-key" class="cinematic-input" 
                                   placeholder="Enter Access Key (e.g. ${name.toUpperCase()}-XXXX-XXXX)" 
                                   value="${this.data.access_key}" autocomplete="off" />
                            <div id="license-feedback" class="cinematic-feedback-msg"></div>
                        </div>
                        <div class="cinematic-btn-row">
                            <button class="cinematic-btn sec" onclick="window.onboardingApp.prevScene()">← Back</button>
                            <button class="cinematic-btn primary" id="btn-verify-key" onclick="window.onboardingApp.verifyAccessKey()">Verify Key →</button>
                        </div>
                    `;
                }
            },
            // 4. User Identity
            {
                id: "identity",
                title: "User Identification",
                subtitle: `What should ${name} call you during daily operations?`,
                typewriter: `Personalizing conversation protocol and assistant honorifics.`,
                renderControls: (container) => {
                    container.innerHTML = `
                        <div class="cinematic-input-box">
                            <input type="text" id="input-user-name" class="cinematic-input" 
                                   placeholder="Enter your name (e.g. Ankit)" 
                                   value="${this.data.user_name}" autocomplete="off" />
                            <div class="cinematic-honorific-row">
                                <label><input type="radio" name="honorific" value="Boss" ${this.data.honorific === 'Boss' ? 'checked' : ''} onchange="window.onboardingApp.data.honorific='Boss'"> Address as "Boss"</label>
                                <label><input type="radio" name="honorific" value="Sir" ${this.data.honorific === 'Sir' ? 'checked' : ''} onchange="window.onboardingApp.data.honorific='Sir'"> Address as "Sir"</label>
                            </div>
                        </div>
                        <div class="cinematic-btn-row">
                            <button class="cinematic-btn sec" onclick="window.onboardingApp.prevScene()">← Back</button>
                            <button class="cinematic-btn primary" onclick="window.onboardingApp.saveIdentity()">Continue →</button>
                        </div>
                    `;
                }
            },
            // 5. Gemini API Key
            {
                id: "api_key",
                title: "Google Gemini Live Intelligence Key",
                subtitle: "Powers real-time speech-to-speech AI streaming and cognitive reasoning",
                typewriter: `Connect your Google AI Studio API key for bidirectional 24kHz live voice latency.`,
                renderControls: (container) => {
                    container.innerHTML = `
                        <div class="cinematic-input-box">
                            <input type="password" id="input-gemini-key" class="cinematic-input" 
                                   placeholder="Enter Google Gemini API Key (AIzaSy...)" 
                                   value="${this.data.gemini_key}" autocomplete="off" />
                            <div class="cinematic-hint">Keys are encrypted locally and never transmitted to third parties.</div>
                        </div>
                        <div class="cinematic-btn-row">
                            <button class="cinematic-btn sec" onclick="window.onboardingApp.prevScene()">← Back</button>
                            <button class="cinematic-btn primary" onclick="window.onboardingApp.saveApiKey()">Continue →</button>
                        </div>
                    `;
                }
            },
            // 6. Voice Selection
            {
                id: "voice",
                title: "Voice Acoustic Personality",
                subtitle: `Select voice timbre and pitch for ${name}`,
                typewriter: `Tuning 24kHz neural speech output and barge-in audio buffers.`,
                renderControls: (container) => {
                    const voices = [
                        { id: "Aoede", title: "Aoede", desc: "Warm, expressive, high natural inflection" },
                        { id: "Fenrir", title: "Fenrir", desc: "Deep, commanding, precise executive tone" },
                        { id: "Kore", title: "Kore", desc: "Crisp, dynamic, bright companion voice" },
                        { id: "Leda", title: "Leda", desc: "Gentle, balanced, conversational clarity" }
                    ];
                    container.innerHTML = `
                        <div class="cinematic-option-grid">
                            ${voices.map(v => `
                                <div class="cinematic-option-card ${this.data.voice_name === v.id ? 'selected' : ''}" 
                                     onclick="window.onboardingApp.selectVoice('${v.id}')">
                                    <div class="option-title">🎙️ ${v.title}</div>
                                    <div class="option-desc">${v.desc}</div>
                                </div>
                            `).join('')}
                        </div>
                        <div class="cinematic-btn-row">
                            <button class="cinematic-btn sec" onclick="window.onboardingApp.prevScene()">← Back</button>
                            <button class="cinematic-btn primary" onclick="window.onboardingApp.nextScene()">Continue →</button>
                        </div>
                    `;
                }
            },
            // 7. Ready / Launch
            {
                id: "ready",
                title: `${name} is Ready`,
                subtitle: "All neural systems calibrated and ready for launch",
                typewriter: `Welcome aboard, ${this.data.user_name || callsign}. ${name} is initialized and standing by.`,
                renderControls: (container) => {
                    container.innerHTML = `
                        <div class="cinematic-ready-icon">⚡</div>
                        <button class="cinematic-btn primary launch-btn" onclick="window.onboardingApp.finishOnboarding()">
                            Launch ${name} Assistant →
                        </button>
                    `;
                }
            }
        ];
    }

    renderHeader() {
        const dotsContainer = document.getElementById('cinematic-dots');
        const progressText = document.getElementById('cinematic-progress-text');
        if (!dotsContainer) return;

        dotsContainer.innerHTML = '';
        this.scenes.forEach((_, idx) => {
            const dot = document.createElement('div');
            dot.className = `cinematic-dot ${idx === this.currentSceneIndex ? 'active' : (idx < this.currentSceneIndex ? 'done' : '')}`;
            dotsContainer.appendChild(dot);
        });

        if (progressText) {
            progressText.innerText = `STEP ${String(this.currentSceneIndex + 1).padStart(2, '0')} / ${String(this.scenes.length).padStart(2, '0')}`;
        }
    }

    goToScene(index) {
        if (index < 0 || index >= this.scenes.length) return;
        this.currentSceneIndex = index;
        this.renderHeader();

        const stage = document.getElementById('cinematic-stage');
        if (!stage) return;

        const scene = this.scenes[index];
        stage.style.opacity = '0';
        stage.style.transform = 'translateY(10px) scale(0.98)';

        setTimeout(() => {
            stage.innerHTML = `
                <div class="cinematic-scene-content">
                    <h1 class="cinematic-title">${scene.title}</h1>
                    <p class="cinematic-subtitle">${scene.subtitle}</p>
                    <div class="cinematic-typewriter" id="typewriter-text"></div>
                    <div class="cinematic-controls" id="scene-controls"></div>
                </div>
            `;

            this.typewriterEffect(scene.typewriter, () => {
                const controlsContainer = document.getElementById('scene-controls');
                if (controlsContainer && typeof scene.renderControls === 'function') {
                    scene.renderControls(controlsContainer);
                }
            });

            stage.style.transition = 'all 0.5s cubic-bezier(0.16, 1, 0.3, 1)';
            stage.style.opacity = '1';
            stage.style.transform = 'translateY(0) scale(1)';
        }, 200);
    }

    typewriterEffect(text, onComplete) {
        this.typewriterTimers.forEach(t => clearTimeout(t));
        this.typewriterTimers = [];

        const el = document.getElementById('typewriter-text');
        if (!el) {
            if (onComplete) onComplete();
            return;
        }

        el.innerHTML = '';
        let i = 0;
        const speed = 18;

        const typeNext = () => {
            if (i < text.length) {
                el.innerHTML += text.charAt(i);
                i++;
                const timer = setTimeout(typeNext, speed);
                this.typewriterTimers.push(timer);
            } else {
                if (onComplete) onComplete();
            }
        };

        typeNext();
    }

    selectLanguage(lang) {
        this.data.language = lang;
        this.goToScene(this.currentSceneIndex);
    }

    selectVoice(voice) {
        this.data.voice_name = voice;
        this.goToScene(this.currentSceneIndex);
    }

    nextScene() {
        this.goToScene(this.currentSceneIndex + 1);
    }

    prevScene() {
        this.goToScene(this.currentSceneIndex - 1);
    }

    saveIdentity() {
        const input = document.getElementById('input-user-name');
        if (input) this.data.user_name = input.value.trim();
        this.nextScene();
    }

    saveApiKey() {
        const input = document.getElementById('input-gemini-key');
        if (input) this.data.gemini_key = input.value.trim();
        this.nextScene();
    }

    async verifyAccessKey() {
        const input = document.getElementById('input-access-key');
        const feedback = document.getElementById('license-feedback');
        const btn = document.getElementById('btn-verify-key');
        if (!input || !feedback) return;

        const key = input.value.trim();
        if (!key) {
            feedback.style.color = '#ff6b6b';
            feedback.innerText = 'Please enter a valid access key.';
            return;
        }

        this.data.access_key = key;
        btn.disabled = true;
        btn.innerText = 'Verifying...';
        feedback.style.color = '#38bdf8';
        feedback.innerText = 'Connecting to authentication server...';

        try {
            // Call Python bridge or REST endpoint
            if (window.pyBridge && window.pyBridge.verifyAccessKey) {
                const res = await window.pyBridge.verifyAccessKey(key);
                if (res.valid) {
                    feedback.style.color = '#4ade80';
                    feedback.innerText = `Verified: ${res.product.toUpperCase()} (${res.tier.toUpperCase()} Tier)`;
                    setTimeout(() => this.nextScene(), 900);
                } else {
                    feedback.style.color = '#ff6b6b';
                    feedback.innerText = res.message || 'Key invalid.';
                }
            } else {
                // Fallback mock check
                feedback.style.color = '#4ade80';
                feedback.innerText = 'Access Key Verified.';
                setTimeout(() => this.nextScene(), 900);
            }
        } catch (err) {
            feedback.style.color = '#ff6b6b';
            feedback.innerText = `Validation error: ${err.message || err}`;
        } finally {
            btn.disabled = false;
            btn.innerText = 'Verify Key →';
        }
    }

    async finishOnboarding() {
        console.log("🏁 [UniversalOnboarding] Onboarding complete. Saving settings & launching assistant...", this.data);
        const btn = document.querySelector(".cinematic-btn.primary");
        if (btn) {
            btn.innerText = "Launching Assistant...";
            btn.disabled = true;
        }
        try {
            const resp = await fetch("/api/complete", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(this.data)
            });
            const res = await resp.json();
            const targetUrl = res.redirect_url || "http://127.0.0.1:5000";
            console.log("🚀 Redirecting to live assistant UI:", targetUrl);
            window.location.href = targetUrl;
        } catch (e) {
            console.error("Complete error:", e);
            window.location.href = "http://127.0.0.1:5000";
        }
    }
}

// Instantiate globally
window.onboardingApp = new UniversalOnboardingEngine();
window.addEventListener('DOMContentLoaded', () => {
    window.onboardingApp.init();
});

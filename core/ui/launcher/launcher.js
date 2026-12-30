/**
 * core/ui/launcher/launcher.js
 * Master UI controller for Universal Assistant Selection & First-Time Setup.
 */

class UniversalLauncherUI {
    constructor() {
        this.availableProducts = window.AVAILABLE_PRODUCTS || [];
        const urlParams = new URLSearchParams(window.location.search);
        const forceSetup = urlParams.get("mode") === "setup";
        this.setupProductHint = urlParams.get("product") || "";

        // Default to first valid/allowed product if available
        const firstValid = this.availableProducts.find(p => p.valid || p.allowed);
        this.selectedProduct = firstValid ? firstValid.product : (this.availableProducts.length > 0 ? this.availableProducts[0].product : "mj");
        
        const hasValid = this.availableProducts.some(p => p.valid || p.allowed);
        this.mode = (hasValid && !forceSetup) ? "SELECTION" : "SETUP";
    }

    init() {
        console.log("🚀 [UniversalLauncher] Initializing mode:", this.mode, "Products:", this.availableProducts);
        const container = document.getElementById("launcher-dynamic-content");
        if (!container) return;

        if (this.mode === "SELECTION") {
            this.renderSelectionUI(container);
        } else {
            this.renderSetupUI(container);
        }
    }

    renderSelectionUI(container) {
        const curProd = this.availableProducts.find(p => p.product === this.selectedProduct) || {};
        const isBlocked = (curProd.is_already_used === true || curProd.status === 'already_used' || curProd.allowed === false || curProd.valid === false);
        const prodDisplayName = this.getSelectedProductName();

        container.innerHTML = `
            <div class="vash-brand-wrapper">
                <img src="vash_logo.png" alt="VASH Logo" class="vash-brand-logo" />
                <div class="vash-brand-title">VASH</div>
                <div class="vash-brand-badge">${window.IS_CUSTOM_EDITION ? 'CUSTOM EDITION // UNIVERSAL AI' : 'UNIVERSAL AI PLATFORM'}</div>
            </div>
            <h1 class="launcher-title">Select Assistant</h1>
            <p class="launcher-subtitle">Choose an AI environment to initialize this session</p>

            <div class="assistant-grid">
                ${this.availableProducts.map(p => {
                    const hasIssue = (p.is_already_used === true || p.status === 'already_used' || p.valid === false);
                    let badgeClass = "tier-badge";
                    let badgeText = p.tier || 'Elite';
                    let tagline = p.tagline || 'Autonomous AI Assistant';

                    if (p.is_already_used || p.status === 'already_used') {
                        badgeClass = "tier-badge issue-badge";
                        badgeText = "⚠️ KEY ALREADY USED";
                        tagline = "Key used on another device";
                    } else if (p.status === 'invalid') {
                        badgeClass = "tier-badge issue-badge";
                        badgeText = "❌ INVALID KEY";
                        tagline = p.message || "Invalid license key";
                    }

                    return `
                        <div class="assistant-card ${this.selectedProduct === p.product ? 'selected' : ''} ${hasIssue ? 'has-issue' : ''}"
                             onclick="window.launcherApp.selectProduct('${p.product}')">
                            <div class="assistant-info">
                                <div class="assistant-icon">${p.product === 'eleven' ? '🌸' : (p.product === 'nova' ? '🛡️' : '⚡')}</div>
                                <div>
                                    <div class="assistant-name">${p.name || p.product.toUpperCase()}</div>
                                    <div class="assistant-tagline ${hasIssue ? 'issue-text' : ''}">${tagline}</div>
                                </div>
                            </div>
                            <div class="${badgeClass}">${badgeText}</div>
                        </div>
                    `;
                }).join('')}
            </div>

            ${isBlocked ? `
                <div class="issue-warning-box">
                    <div class="issue-warning-header">
                        <span class="warning-icon">⚠️</span>
                        <span class="warning-title">Key Already Used</span>
                    </div>
                    <div class="issue-warning-body">
                        <strong>${prodDisplayName}</strong> cannot be started because its Access Key is already in use on another device. Please enter a valid, unused key to launch ${prodDisplayName}.
                    </div>
                </div>

                <button class="launcher-btn disabled" disabled title="This assistant cannot be started with an already used key">
                    🚫 Cannot Start ${prodDisplayName} (Key Already Used)
                </button>

                <button class="launcher-btn action-key-btn" onclick="window.launcherApp.openAddAssistant('${this.selectedProduct}')">
                    🔑 Enter New Key for ${prodDisplayName} →
                </button>
            ` : `
                <button class="launcher-btn" onclick="window.launcherApp.launchSelected()">
                    Continue to ${prodDisplayName} →
                </button>

                <button class="launcher-btn secondary" onclick="window.launcherApp.openAddAssistant()">
                    ➕ Add / Update Assistant Key
                </button>
            `}
        `;
    }

    renderSetupUI(container) {
        const targetProd = (this.setupProductHint || (this.selectedProduct && this.selectedProduct !== "mj" ? this.selectedProduct : "")).toUpperCase();
        const titleText = targetProd ? `Activate ${targetProd}` : "Activate Assistant";
        const placeholderText = targetProd ? `e.g. ${targetProd}-ELITE-XXXX-XXXX` : "e.g. ELEVEN-ELITE-XXXX-XXXX";

        container.innerHTML = `
            <div class="vash-brand-wrapper">
                <img src="vash_logo.png" alt="VASH Logo" class="vash-brand-logo" />
                <div class="vash-brand-title">VASH</div>
                <div class="vash-brand-badge">${window.IS_CUSTOM_EDITION ? 'CUSTOM EDITION // UNIVERSAL AI' : 'UNIVERSAL AI PLATFORM'}</div>
            </div>
            <h1 class="launcher-title">${titleText}</h1>
            <p class="launcher-subtitle">Enter your license key to activate your assistant in VASH</p>

            <div class="setup-input-group" id="key-input-container">
                <label class="setup-input-label">Access Key</label>
                <input type="text" id="setup-access-key" class="setup-input" placeholder="${placeholderText}" autocomplete="off" autofocus />
                <div id="setup-feedback" class="setup-feedback"></div>
                <button class="launcher-btn" id="btn-activate-key" onclick="window.launcherApp.activateEnteredKey()">
                    Verify & Activate →
                </button>
                ${this.availableProducts.length > 0 ? `
                <button class="launcher-btn secondary" onclick="window.launcherApp.backToSelection()">
                    ← Back to Assistants
                </button>
                ` : ''}
            </div>
        `;

        setTimeout(() => {
            const input = document.getElementById("setup-access-key");
            if (input) {
                input.focus();
                input.addEventListener("keydown", (e) => {
                    if (e.key === "Enter") {
                        this.activateEnteredKey();
                    }
                });
            }
        }, 100);
    }

    openAddAssistant(productHint = "") {
        this.setupProductHint = productHint || "";
        this.mode = "SETUP";
        this.renderSetupUI(document.getElementById("launcher-dynamic-content"));
    }

    backToSelection() {
        this.mode = "SELECTION";
        this.renderSelectionUI(document.getElementById("launcher-dynamic-content"));
    }

    selectProduct(prod) {
        this.selectedProduct = prod;
        this.renderSelectionUI(document.getElementById("launcher-dynamic-content"));
    }

    getSelectedProductName() {
        const found = this.availableProducts.find(p => p.product === this.selectedProduct);
        return found ? (found.name || found.product.toUpperCase()) : "Assistant";
    }

    async launchSelected() {
        const curProd = this.availableProducts.find(p => p.product === this.selectedProduct) || {};
        if (curProd.is_already_used === true || curProd.status === 'already_used' || curProd.allowed === false) {
            alert(`Cannot start ${this.getSelectedProductName()}: Access key is already used on another device.`);
            return;
        }

        console.log("⚡ Launching selected assistant:", this.selectedProduct);
        const btn = document.querySelector(".launcher-btn");
        if (btn) {
            btn.innerText = `Starting ${this.getSelectedProductName()}...`;
            btn.disabled = true;
        }
        try {
            const resp = await fetch("/api/select_product", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ product: this.selectedProduct })
            });
            const data = await resp.json();
            if (data.status === "ok" && data.redirect_url) {
                console.log("🚀 Redirecting to active assistant UI:", data.redirect_url);
                window.location.href = data.redirect_url;
            } else {
                console.warn("Launch rejected by server:", data.message);
                alert(data.message || `Cannot start ${this.getSelectedProductName()}: Key issue.`);
                if (btn) {
                    btn.innerText = `Continue to ${this.getSelectedProductName()} →`;
                    btn.disabled = false;
                }
            }
        } catch (e) {
            console.error("Selection error:", e);
            if (btn) {
                btn.innerText = `Continue to ${this.getSelectedProductName()} →`;
                btn.disabled = false;
            }
        }
    }

    async activateEnteredKey() {
        const input = document.getElementById("setup-access-key");
        const feedback = document.getElementById("setup-feedback");
        const btn = document.getElementById("btn-activate-key");
        if (!input || !feedback) return;

        const key = input.value.trim();
        if (!key) {
            feedback.style.color = "#ff6b6b";
            feedback.innerText = "Please enter your access key.";
            return;
        }

        btn.disabled = true;
        btn.innerText = "Verifying with server...";
        feedback.style.color = "#38bdf8";
        feedback.innerText = "Connecting to licensing server...";

        try {
            const resp = await fetch("/api/verify_key", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ access_key: key })
            });
            const res = await resp.json();

            if (res.valid) {
                feedback.style.color = "#4ade80";
                const prodName = (res.product || "Assistant").toUpperCase();
                const tierName = (res.tier || "Elite").toUpperCase();
                feedback.innerText = `✅ Verified: ${prodName} (${tierName} Tier). Launching...`;

                setTimeout(() => {
                    if (res.onboarding_url) {
                        window.location.href = res.onboarding_url;
                    } else if (res.redirect_url) {
                        window.location.href = res.redirect_url;
                    } else {
                        window.location.href = "/";
                    }
                }, 900);
            } else {
                feedback.style.color = "#ff6b6b";
                feedback.innerText = res.message || "Invalid access key.";
                btn.disabled = false;
                btn.innerText = "Verify & Activate →";
            }
        } catch (e) {
            feedback.style.color = "#ff6b6b";
            feedback.innerText = `Network error: ${e.message || e}`;
            btn.disabled = false;
            btn.innerText = "Verify & Activate →";
        }
    }
}

function jsonString(obj) {
    return JSON.stringify(obj);
}

window.launcherApp = new UniversalLauncherUI();
window.addEventListener("DOMContentLoaded", () => {
    window.launcherApp.init();
});

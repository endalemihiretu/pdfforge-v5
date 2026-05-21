/**
 * cookie-consent.js
 * Lightweight cookie consent banner for AdSense approval and GDPR compliance.
 *
 * Usage: Add <script src="/static/js/cookie-consent.js"></script> to any page.
 * No dependencies. Self-contained. Stores consent in localStorage.
 *
 * Fires window.cookieConsentGranted(categories) when user accepts.
 * Use this to conditionally load analytics/ad scripts.
 */

(function () {
  'use strict';

  const STORAGE_KEY = 'pdfforge_cookie_consent';
  const CONSENT_VERSION = '1';

  // Check if already decided
  const existing = localStorage.getItem(STORAGE_KEY);
  if (existing) {
    try {
      const parsed = JSON.parse(existing);
      if (parsed.version === CONSENT_VERSION) {
        // Already consented — fire event so analytics can init
        window.dispatchEvent(new CustomEvent('cookieConsentReady', { detail: parsed }));
        return;
      }
    } catch (_) {}
  }

  // ─── Build banner ────────────────────────────────────────────────────────────

  const style = document.createElement('style');
  style.textContent = `
    #pdfforge-consent {
      position: fixed; bottom: 0; left: 0; right: 0; z-index: 9999;
      background: #fff; border-top: 1px solid rgba(0,0,0,0.1);
      padding: 18px clamp(16px,4vw,48px); display: flex;
      align-items: center; gap: 16px; flex-wrap: wrap;
      box-shadow: 0 -4px 32px rgba(0,0,0,0.08);
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
      font-size: 13px; color: #32324A; line-height: 1.5;
      animation: slideUp 0.3s ease;
    }
    @keyframes slideUp { from { transform: translateY(100%); } to { transform: translateY(0); } }
    #pdfforge-consent .cc-text { flex: 1; min-width: 240px; }
    #pdfforge-consent .cc-text strong { color: #0A0A10; }
    #pdfforge-consent .cc-text a { color: #4F46E5; text-decoration: underline; }
    #pdfforge-consent .cc-actions { display: flex; gap: 8px; flex-wrap: wrap; flex-shrink: 0; }
    #pdfforge-consent .cc-btn {
      border: none; border-radius: 8px; padding: 9px 20px; font-size: 13px;
      font-weight: 600; cursor: pointer; font-family: inherit; transition: all 0.15s;
    }
    #pdfforge-consent .cc-accept { background: #4F46E5; color: #fff; }
    #pdfforge-consent .cc-accept:hover { background: #4338CA; transform: translateY(-1px); }
    #pdfforge-consent .cc-essential { background: #F7F7FA; color: #6B6B88; border: 1px solid rgba(0,0,0,0.1); }
    #pdfforge-consent .cc-essential:hover { background: #EEEFF5; }
  `;
  document.head.appendChild(style);

  const banner = document.createElement('div');
  banner.id = 'pdfforge-consent';
  banner.innerHTML = `
    <div class="cc-text">
      <strong>🍪 We use cookies</strong> to improve your experience and understand how PDFforge is used.
      We never sell your data. <a href="/cookie-policy" target="_blank">Cookie Policy</a> · <a href="/privacy-policy" target="_blank">Privacy Policy</a>
    </div>
    <div class="cc-actions">
      <button class="cc-btn cc-essential" id="cc-essential-only">Essential Only</button>
      <button class="cc-btn cc-accept" id="cc-accept-all">Accept All</button>
    </div>
  `;
  document.body.appendChild(banner);

  // ─── Handlers ────────────────────────────────────────────────────────────────

  function saveConsent(categories) {
    const consent = { version: CONSENT_VERSION, categories, timestamp: Date.now() };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(consent));
    banner.style.animation = 'none';
    banner.style.transform = 'translateY(100%)';
    banner.style.transition = 'transform 0.3s ease';
    setTimeout(() => banner.remove(), 350);
    window.dispatchEvent(new CustomEvent('cookieConsentReady', { detail: consent }));
  }

  document.getElementById('cc-accept-all').addEventListener('click', () => {
    saveConsent(['essential', 'analytics', 'advertising']);
    // Initialize GA if available
    if (typeof gtag === 'function') {
      gtag('consent', 'update', { analytics_storage: 'granted', ad_storage: 'granted' });
    }
  });

  document.getElementById('cc-essential-only').addEventListener('click', () => {
    saveConsent(['essential']);
    if (typeof gtag === 'function') {
      gtag('consent', 'update', { analytics_storage: 'denied', ad_storage: 'denied' });
    }
  });

})();

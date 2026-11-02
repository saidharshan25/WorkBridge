/**
 * theme.js — WorkBridge Theme Manager
 * Manages light / dark mode with localStorage persistence and OS preference detection.
 * Zero FOUC guaranteed in conjunction with head script.
 */
(function () {
  'use strict';

  const STORAGE_KEY = 'wb-theme';
  const root = document.documentElement;

  function getPreferredTheme() {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === 'dark' || saved === 'light') return saved;
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches
      ? 'dark'
      : 'light';
  }

  function applyTheme(theme) {
    root.setAttribute('data-theme', theme);
    try {
      localStorage.setItem(STORAGE_KEY, theme);
    } catch (e) {
      /* localStorage may be restricted */
    }

    const toggles = document.querySelectorAll('.theme-toggle-btn, #theme-toggle');
    toggles.forEach(btn => {
      btn.setAttribute('aria-label', theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode');
      btn.setAttribute('aria-pressed', theme === 'dark' ? 'true' : 'false');
    });
  }

  function initTheme() {
    // Initial sync
    const currentTheme = root.getAttribute('data-theme') || getPreferredTheme();
    applyTheme(currentTheme);

    // Event listeners
    document.addEventListener('click', function (e) {
      const toggleBtn = e.target.closest('.theme-toggle-btn, #theme-toggle');
      if (!toggleBtn) return;
      e.preventDefault();
      const current = root.getAttribute('data-theme') || 'light';
      applyTheme(current === 'dark' ? 'light' : 'dark');
    });

    // Listen to OS theme changes if user hasn't explicitly set a preference
    if (window.matchMedia) {
      window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function (e) {
        if (!localStorage.getItem(STORAGE_KEY)) {
          applyTheme(e.matches ? 'dark' : 'light');
        }
      });
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initTheme);
  } else {
    initTheme();
  }

  window.wbApplyTheme = applyTheme;
})();

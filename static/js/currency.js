/**
 * currency.js — WorkBridge Live Currency Converter
 * Real-time conversion across USD, EUR, and INR for all pricing elements.
 * Number count tween animation with localStorage persistence.
 */
(function () {
  'use strict';

  const STORAGE_KEY = 'wb-currency';

  const RATES = {
    USD: { symbol: '$', rate: 1.0, position: 'before' },
    EUR: { symbol: '€', rate: 0.92, position: 'before' },
    INR: { symbol: '₹', rate: 83.5, position: 'before' }
  };

  function getSavedCurrency() {
    const saved = localStorage.getItem(STORAGE_KEY);
    return RATES[saved] ? saved : 'USD';
  }

  function formatCurrency(amount, currencyCode) {
    const config = RATES[currencyCode] || RATES.USD;
    const converted = Math.round(amount * config.rate);

    // Format with commas
    let formatted;
    if (currencyCode === 'INR') {
      formatted = converted.toLocaleString('en-IN');
    } else {
      formatted = converted.toLocaleString('en-US');
    }

    return config.symbol + formatted;
  }

  function animateNumberChange(element, startVal, endVal, currencyCode) {
    const config = RATES[currencyCode] || RATES.USD;
    const duration = 240;
    const startTime = performance.now();

    function update(currentTime) {
      const elapsed = currentTime - startTime;
      const progress = Math.min(elapsed / duration, 1);
      // Ease-out cubic
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = Math.round(startVal + (endVal - startVal) * eased);

      let formatted;
      if (currencyCode === 'INR') {
        formatted = current.toLocaleString('en-IN');
      } else {
        formatted = current.toLocaleString('en-US');
      }

      element.textContent = config.symbol + formatted;

      if (progress < 1) {
        requestAnimationFrame(update);
      }
    }

    requestAnimationFrame(update);
  }

  function applyCurrency(currencyCode, animate) {
    if (!RATES[currencyCode]) return;

    try {
      localStorage.setItem(STORAGE_KEY, currencyCode);
    } catch (e) {}

    // Update navbar trigger text
    const triggerBtn = document.getElementById('currency-trigger');
    if (triggerBtn) {
      const label = triggerBtn.querySelector('.currency-code');
      if (label) label.textContent = currencyCode;
      triggerBtn.setAttribute('aria-label', 'Selected currency: ' + currencyCode);
    }

    // Update menu selected states
    document.querySelectorAll('.currency-item').forEach(item => {
      const code = item.getAttribute('data-currency');
      const isSelected = code === currencyCode;
      item.classList.toggle('is-selected', isSelected);
      item.setAttribute('aria-selected', isSelected ? 'true' : 'false');
    });

    // Update all price tags with data-price-usd
    document.querySelectorAll('[data-price-usd]').forEach(el => {
      const baseUSD = parseFloat(el.getAttribute('data-price-usd'));
      if (isNaN(baseUSD)) return;

      const targetConverted = Math.round(baseUSD * RATES[currencyCode].rate);

      if (animate) {
        const prevCode = el.getAttribute('data-current-currency') || 'USD';
        const prevConverted = Math.round(baseUSD * RATES[prevCode].rate);
        animateNumberChange(el, prevConverted, targetConverted, currencyCode);
      } else {
        el.textContent = formatCurrency(baseUSD, currencyCode);
      }

      el.setAttribute('data-current-currency', currencyCode);
    });

    if (window.wbAnnounce) {
      window.wbAnnounce('Currency updated to ' + currencyCode);
    }
  }

  function initCurrencyDropdown() {
    const trigger = document.getElementById('currency-trigger');
    const menu = document.getElementById('currency-menu');

    if (!trigger || !menu) return;

    function openMenu() {
      menu.classList.add('is-open');
      trigger.setAttribute('aria-expanded', 'true');
    }

    function closeMenu() {
      menu.classList.remove('is-open');
      trigger.setAttribute('aria-expanded', 'false');
    }

    trigger.addEventListener('click', function (e) {
      e.stopPropagation();
      const isOpen = menu.classList.contains('is-open');
      if (isOpen) closeMenu();
      else openMenu();
    });

    menu.querySelectorAll('.currency-item').forEach(btn => {
      btn.addEventListener('click', function () {
        const code = btn.getAttribute('data-currency');
        applyCurrency(code, true);
        closeMenu();
        trigger.focus();
      });
    });

    document.addEventListener('click', function (e) {
      if (!menu.contains(e.target) && e.target !== trigger) {
        closeMenu();
      }
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && menu.classList.contains('is-open')) {
        closeMenu();
        trigger.focus();
      }
    });

    // Initial load
    const initial = getSavedCurrency();
    applyCurrency(initial, false);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initCurrencyDropdown);
  } else {
    initCurrencyDropdown();
  }

  window.wbApplyCurrency = applyCurrency;
})();

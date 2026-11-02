/**
 * nav.js — WorkBridge Sticky Navigation & Mobile Menu
 * Accessible slide-down menu with focus trap, ESC closing, and scroll detection.
 */
(function () {
  'use strict';

  function initNav() {
    const header = document.querySelector('.site-header');
    const toggleBtn = document.querySelector('.nav-toggle-btn');
    const mobileMenu = document.querySelector('.mobile-menu');

    // 1. Scroll detection for header border & elevation
    function handleScroll() {
      if (!header) return;
      if (window.scrollY > 15) {
        header.classList.add('is-scrolled');
      } else {
        header.classList.remove('is-scrolled');
      }
    }

    window.addEventListener('scroll', handleScroll, { passive: true });
    handleScroll();

    // 2. Mobile drawer toggle with focus trap
    if (!toggleBtn || !mobileMenu) return;

    let previousActiveElement = null;

    function openMobileMenu() {
      previousActiveElement = document.activeElement;
      mobileMenu.classList.add('is-open');
      toggleBtn.setAttribute('aria-expanded', 'true');
      document.body.style.overflow = 'hidden';

      // Focus the first focusable link in the drawer
      const focusable = mobileMenu.querySelectorAll('a, button, input, [tabindex="0"]');
      if (focusable.length > 0) {
        focusable[0].focus();
      }
    }

    function closeMobileMenu() {
      mobileMenu.classList.remove('is-open');
      toggleBtn.setAttribute('aria-expanded', 'false');
      document.body.style.overflow = '';
      if (previousActiveElement && previousActiveElement.focus) {
        previousActiveElement.focus();
      }
    }

    toggleBtn.addEventListener('click', function (e) {
      e.stopPropagation();
      const isOpen = toggleBtn.getAttribute('aria-expanded') === 'true';
      if (isOpen) {
        closeMobileMenu();
      } else {
        openMobileMenu();
      }
    });

    // Close on clicking backdrop
    mobileMenu.addEventListener('click', function (e) {
      if (e.target === mobileMenu) {
        closeMobileMenu();
      }
    });

    // Close on navigation link click
    mobileMenu.querySelectorAll('a').forEach(link => {
      link.addEventListener('click', closeMobileMenu);
    });

    // Keyboard accessibility: ESC to close & Focus trap inside mobile drawer
    document.addEventListener('keydown', function (e) {
      if (!mobileMenu.classList.contains('is-open')) return;

      if (e.key === 'Escape') {
        e.preventDefault();
        closeMobileMenu();
        return;
      }

      if (e.key === 'Tab') {
        const focusable = Array.from(
          mobileMenu.querySelectorAll('a, button:not([disabled]), input, [tabindex="0"]')
        );
        if (focusable.length === 0) return;

        const firstElement = focusable[0];
        const lastElement = focusable[focusable.length - 1];

        if (e.shiftKey) {
          if (document.activeElement === firstElement || document.activeElement === toggleBtn) {
            e.preventDefault();
            lastElement.focus();
          }
        } else {
          if (document.activeElement === lastElement) {
            e.preventDefault();
            firstElement.focus();
          }
        }
      }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initNav);
  } else {
    initNav();
  }
})();

/**
 * main.js — WorkBridge Interactive Controller
 * Implements:
 * 1. Talent Hourly / Fixed pricing toggle
 * 2. Follow Freelancer button with toast notification & Undo
 * 3. Talent "Available now" switch filter
 * 4. Transparent Fees comparison toggle (Client fee vs Freelancer fee)
 * 5. How It Works segmented switch with 60ms staggered animation
 * 6. Testimonials toggle (Clients vs Freelancers quote swap)
 * 7. FAQ Category tabs filtering
 * 8. Footer language dropdown with keyboard & focus management
 */
(function () {
  'use strict';

  function initApp() {

    // ----------------------------------------------------------------------
    // 1. TALENT PRICING DISPLAY TOGGLE (Hourly vs Day / Fixed Rate)
    // ----------------------------------------------------------------------
    const talentPricingToggle = document.querySelector('.segmented[data-toggle-group="talent-pricing"]');
    if (talentPricingToggle) {
      document.addEventListener('wb-toggle-change', function (e) {
        if (e.detail && e.detail.group === 'talent-pricing') {
          const mode = e.detail.target; // 'hourly' or 'day'
          document.querySelectorAll('.talent-rate-display').forEach(el => {
            const hourlyUSD = parseFloat(el.getAttribute('data-hourly-usd') || '85');
            const dayUSD = hourlyUSD * 8; // 8-hour day rate estimation
            const unitEl = el.querySelector('.talent-rate-unit');

            if (mode === 'day') {
              el.setAttribute('data-price-usd', dayUSD);
              if (unitEl) unitEl.textContent = ' / day';
            } else {
              el.setAttribute('data-price-usd', hourlyUSD);
              if (unitEl) unitEl.textContent = ' / hr';
            }

            // Sync with current currency
            if (window.wbApplyCurrency && localStorage.getItem('wb-currency')) {
              window.wbApplyCurrency(localStorage.getItem('wb-currency'), false);
            }
          });
        }
      });
    }

    // ----------------------------------------------------------------------
    // 2. TALENT AVAILABILITY TOGGLE ("Available now" switch)
    // ----------------------------------------------------------------------
    document.addEventListener('wb-switch-change', function (e) {
      if (e.detail && e.detail.name === 'talent-availability') {
        const onlyAvailable = e.detail.checked;
        document.querySelectorAll('.talent-card').forEach(card => {
          const isAvail = card.getAttribute('data-available') === 'true';
          if (onlyAvailable && !isAvail) {
            card.style.opacity = '0.35';
            card.style.pointerEvents = 'none';
            card.style.filter = 'grayscale(0.6)';
          } else {
            card.style.opacity = '1';
            card.style.pointerEvents = '';
            card.style.filter = '';
          }
        });
      }
    });

    // ----------------------------------------------------------------------
    // 3. FOLLOW FREELANCER (Heart button toggle with toast & Undo)
    // ----------------------------------------------------------------------
    let followedIds = [];
    try {
      followedIds = JSON.parse(localStorage.getItem('wb-followed-talent') || '[]');
    } catch (e) {
      followedIds = [];
    }

    function syncFollowButtons() {
      document.querySelectorAll('.btn-follow[data-talent-id]').forEach(btn => {
        const tId = btn.getAttribute('data-talent-id');
        const isFollowed = followedIds.includes(tId);
        btn.classList.toggle('is-following', isFollowed);
        btn.setAttribute('aria-pressed', isFollowed ? 'true' : 'false');
        btn.setAttribute('title', isFollowed ? 'Unfollow' : 'Follow talent');
      });
    }

    document.addEventListener('click', function (e) {
      const btn = e.target.closest('.btn-follow[data-talent-id]');
      if (!btn) return;
      e.preventDefault();
      e.stopPropagation();

      const tId = btn.getAttribute('data-talent-id');
      const tName = btn.getAttribute('data-talent-name') || 'Specialist';
      if (!tId) return;

      const idx = followedIds.indexOf(tId);
      const wasFollowed = idx > -1;

      if (wasFollowed) {
        followedIds.splice(idx, 1);
        btn.classList.remove('is-following');
        btn.setAttribute('aria-pressed', 'false');
        if (window.wbShowToast) {
          window.wbShowToast(`Unfollowed ${tName}`, () => {
            followedIds.push(tId);
            syncFollowButtons();
            localStorage.setItem('wb-followed-talent', JSON.stringify(followedIds));
          });
        }
      } else {
        followedIds.push(tId);
        btn.classList.add('is-following');
        btn.setAttribute('aria-pressed', 'true');
        btn.style.transform = 'scale(1.25)';
        setTimeout(() => btn.style.transform = '', 180);

        if (window.wbShowToast) {
          window.wbShowToast(`Now following ${tName}`, () => {
            const undoIdx = followedIds.indexOf(tId);
            if (undoIdx > -1) followedIds.splice(undoIdx, 1);
            syncFollowButtons();
            localStorage.setItem('wb-followed-talent', JSON.stringify(followedIds));
          });
        }
      }

      try {
        localStorage.setItem('wb-followed-talent', JSON.stringify(followedIds));
      } catch (err) {}
    });

    syncFollowButtons();

    // ----------------------------------------------------------------------
    // 4. TALENT CAROUSEL HORIZONTAL CONTROLS
    // ----------------------------------------------------------------------
    const talentTrack = document.querySelector('.talent-track');
    const prevBtn = document.querySelector('.carousel-btn--prev');
    const nextBtn = document.querySelector('.carousel-btn--next');

    if (talentTrack && prevBtn && nextBtn) {
      prevBtn.addEventListener('click', function () {
        const cardWidth = talentTrack.querySelector('.talent-card')?.offsetWidth || 300;
        talentTrack.scrollBy({ left: -(cardWidth + 24), behavior: 'smooth' });
      });

      nextBtn.addEventListener('click', function () {
        const cardWidth = talentTrack.querySelector('.talent-card')?.offsetWidth || 300;
        talentTrack.scrollBy({ left: cardWidth + 24, behavior: 'smooth' });
      });
    }

    // ----------------------------------------------------------------------
    // 5. HOW IT WORKS (Sliding tabs + 60ms staggered step animation)
    // ----------------------------------------------------------------------
    document.addEventListener('wb-toggle-change', function (e) {
      if (e.detail && e.detail.group === 'hiw-role') {
        const role = e.detail.target;
        const panels = document.querySelectorAll('.hiw-panel');

        panels.forEach(panel => {
          const isMatch = panel.getAttribute('data-role') === role;
          if (isMatch) {
            panel.style.display = 'block';
            panel.classList.add('is-active');

            // 60ms staggered entry for step cards
            const steps = panel.querySelectorAll('.hiw-step-card');
            steps.forEach((step, idx) => {
              step.style.opacity = '0';
              step.style.transform = 'translateY(10px)';
              step.style.transition = 'opacity 220ms ease, transform 220ms ease';
              setTimeout(() => {
                step.style.opacity = '1';
                step.style.transform = 'translateY(0)';
              }, idx * 60);
            });
          } else {
            panel.style.display = 'none';
            panel.classList.remove('is-active');
          }
        });
      }
    });

    // ----------------------------------------------------------------------
    // 6. PRICING / FEES COMPARISON TABLE SWITCH
    // ----------------------------------------------------------------------
    document.addEventListener('wb-toggle-change', function (e) {
      if (e.detail && e.detail.group === 'fees-mode') {
        const mode = e.detail.target; // 'client' or 'freelancer'
        const clientTable = document.getElementById('fees-panel-client');
        const freelancerTable = document.getElementById('fees-panel-freelancer');

        if (clientTable && freelancerTable) {
          if (mode === 'client') {
            freelancerTable.style.opacity = '0';
            setTimeout(() => {
              freelancerTable.style.display = 'none';
              clientTable.style.display = 'block';
              requestAnimationFrame(() => clientTable.style.opacity = '1');
            }, 140);
          } else {
            clientTable.style.opacity = '0';
            setTimeout(() => {
              clientTable.style.display = 'none';
              freelancerTable.style.display = 'block';
              requestAnimationFrame(() => freelancerTable.style.opacity = '1');
            }, 140);
          }
        }
      }
    });

    // ----------------------------------------------------------------------
    // 7. TESTIMONIALS TOGGLE (Clients vs Freelancers)
    // ----------------------------------------------------------------------
    document.addEventListener('wb-toggle-change', function (e) {
      if (e.detail && e.detail.group === 'testimonials-role') {
        const role = e.detail.target;
        const panelClients = document.getElementById('testimonials-clients');
        const panelFreelancers = document.getElementById('testimonials-freelancers');

        if (panelClients && panelFreelancers) {
          if (role === 'clients') {
            panelFreelancers.style.opacity = '0';
            setTimeout(() => {
              panelFreelancers.style.display = 'none';
              panelClients.style.display = 'grid';
              requestAnimationFrame(() => panelClients.style.opacity = '1');
            }, 140);
          } else {
            panelClients.style.opacity = '0';
            setTimeout(() => {
              panelClients.style.display = 'none';
              panelFreelancers.style.display = 'grid';
              requestAnimationFrame(() => panelFreelancers.style.opacity = '1');
            }, 140);
          }
        }
      }
    });

    // ----------------------------------------------------------------------
    // 8. FAQ CATEGORY TABS FILTER
    // ----------------------------------------------------------------------
    const faqTabs = document.querySelectorAll('.faq-category-chips .chip-toggle');
    const faqItems = document.querySelectorAll('.accordion-item[data-faq-category]');

    faqTabs.forEach(tab => {
      tab.addEventListener('click', function () {
        faqTabs.forEach(t => {
          t.classList.remove('is-active');
          t.setAttribute('aria-pressed', 'false');
        });
        tab.classList.add('is-active');
        tab.setAttribute('aria-pressed', 'true');

        const cat = tab.getAttribute('data-category'); // 'all', 'payments', 'contracts', 'safety'

        faqItems.forEach(item => {
          const itemCat = item.getAttribute('data-faq-category');
          if (cat === 'all' || itemCat === cat) {
            item.style.display = '';
            item.style.opacity = '1';
          } else {
            item.style.display = 'none';
            item.style.opacity = '0';
          }
        });

        if (window.wbAnnounce) {
          window.wbAnnounce(`FAQ filtered by ${tab.textContent.trim()}`);
        }
      });
    });

    // ----------------------------------------------------------------------
    // 9. FOOTER LANGUAGE SELECTOR DROPDOWN
    // ----------------------------------------------------------------------
    const langBtn = document.getElementById('footer-lang-btn');
    const langMenu = document.getElementById('footer-lang-menu');

    if (langBtn && langMenu) {
      function openLang() {
        langMenu.classList.add('is-open');
        langBtn.setAttribute('aria-expanded', 'true');
      }

      function closeLang() {
        langMenu.classList.remove('is-open');
        langBtn.setAttribute('aria-expanded', 'false');
      }

      langBtn.addEventListener('click', function (e) {
        e.stopPropagation();
        const isOpen = langMenu.classList.contains('is-open');
        if (isOpen) closeLang();
        else openLang();
      });

      langMenu.querySelectorAll('.lang-item').forEach(item => {
        item.addEventListener('click', function () {
          const text = item.getAttribute('data-lang') || item.textContent.trim();
          const labelSpan = langBtn.querySelector('.lang-label');
          if (labelSpan) labelSpan.textContent = text;

          langMenu.querySelectorAll('.lang-item').forEach(i => i.classList.remove('is-selected'));
          item.classList.add('is-selected');

          closeLang();
          langBtn.focus();
          if (window.wbShowToast) {
            window.wbShowToast(`Language set to ${text}`);
          }
        });
      });

      document.addEventListener('click', function (e) {
        if (!langMenu.contains(e.target) && e.target !== langBtn) {
          closeLang();
        }
      });

      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && langMenu.classList.contains('is-open')) {
          closeLang();
          langBtn.focus();
        }
      });
    }

    // ----------------------------------------------------------------------
    // 10. FLASH ALERTS DISMISSAL
    // ----------------------------------------------------------------------
    document.querySelectorAll('.flash-message').forEach((msg, idx) => {
      const closeBtn = msg.querySelector('.flash-message__close');
      if (closeBtn) {
        closeBtn.addEventListener('click', () => msg.remove());
      }
      setTimeout(() => {
        msg.style.transition = 'opacity 220ms ease, transform 220ms ease';
        msg.style.opacity = '0';
        msg.style.transform = 'translateY(-6px)';
        setTimeout(() => msg.remove(), 230);
      }, 5500 + idx * 500);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initApp);
  } else {
    initApp();
  }
})();

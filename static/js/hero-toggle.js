/**
 * hero-toggle.js — WorkBridge Hero Mode Toggle & Full State Switcher
 * Integrates with .segmented sliding pill control.
 * Smoothly cross-fades and swaps:
 * 1. Headline line 2 ("Meaningful Work" <-> "Ambitious Teams")
 * 2. Subcopy
 * 3. Search placeholder & form target
 * 4. Category select options
 * 5. CTA label
 * 6. Popular search chips
 * 7. Right-side card collage (Find Work vs Hire Talent composition)
 */
(function () {
  'use strict';

  function initHeroMode() {
    const segmentedCtrl = document.querySelector('.segmented[data-toggle-group="hero-mode"]');
    if (!segmentedCtrl) return;

    const headlineLine2 = document.getElementById('hero-headline-line2');
    const subcopy = document.getElementById('hero-dynamic-subcopy');
    const searchForm = document.getElementById('hero-search-form');
    const searchInput = document.getElementById('hero-search-input');
    const searchBtn = document.getElementById('hero-search-submit');
    const categorySelect = document.getElementById('hero-category-select');
    const chipsContainer = document.getElementById('hero-quick-chips');

    const collageWork = document.getElementById('hero-collage-work');
    const collageHire = document.getElementById('hero-collage-hire');

    const MODES = {
      work: {
        headline: 'Meaningful Work.',
        subcopy: 'Direct contracts, transparent milestones, and zero platform interference. Pitch directly to verified clients.',
        action: searchForm ? searchForm.getAttribute('data-action-work') || '/jobs' : '/jobs',
        placeholder: 'Search by skill or project',
        cta: 'Find Work',
        categories: [
          { val: '', label: 'All Disciplines' },
          { val: 'Web Development', label: 'Web Development' },
          { val: 'UI/UX Design', label: 'UI/UX Design' },
          { val: 'Mobile App Development', label: 'Mobile Engineering' },
          { val: 'AI & ML', label: 'AI & Machine Learning' },
          { val: 'Data Science', label: 'Data Engineering' }
        ],
        chips: [
          { label: 'Design Systems', query: 'Design Systems' },
          { label: 'Python', query: 'Python' },
          { label: 'Full-Stack', query: 'Full-Stack' },
          { label: 'Swift', query: 'Swift' }
        ]
      },
      hire: {
        headline: 'Ambitious Teams.',
        subcopy: 'Post a project, receive qualified proposals within a day, and hire with milestone escrow protection.',
        action: searchForm ? searchForm.getAttribute('data-action-hire') || '/explore' : '/explore',
        placeholder: 'Search by talent, role, or skill',
        cta: 'Find Talent',
        categories: [
          { val: '', label: 'All Specialists' },
          { val: 'UI/UX Design', label: 'Staff Product Designers' },
          { val: 'Web Development', label: 'Full-Stack Engineers' },
          { val: 'AI & ML', label: 'AI / LLM Architects' },
          { val: 'Mobile App Development', label: 'Mobile Developers' },
          { val: 'Data Science', label: 'Data Consultants' }
        ],
        chips: [
          { label: 'Staff Designers', query: 'Design' },
          { label: 'LLM Engineers', query: 'AI' },
          { label: 'iOS Leads', query: 'iOS' },
          { label: 'Cloud Architects', query: 'Backend' }
        ]
      }
    };

    function crossFadeText(element, newText) {
      if (!element) return;
      element.style.opacity = '0';
      element.style.transition = 'opacity 140ms ease-out';
      setTimeout(() => {
        element.textContent = newText;
        element.style.opacity = '1';
      }, 140);
    }

    function applyMode(mode) {
      const config = MODES[mode] || MODES.work;

      // 1. Cross-fade headline line 2 & subcopy
      crossFadeText(headlineLine2, config.headline);
      crossFadeText(subcopy, config.subcopy);

      // 2. Form action & placeholder
      if (searchForm) searchForm.action = config.action;
      if (searchInput) searchInput.placeholder = config.placeholder;

      // 3. CTA button label
      if (searchBtn) {
        const textSpan = searchBtn.querySelector('.btn-text');
        if (textSpan) crossFadeText(textSpan, config.cta);
        else searchBtn.textContent = config.cta;
      }

      // 4. Category select options
      if (categorySelect) {
        categorySelect.innerHTML = '';
        config.categories.forEach(cat => {
          const opt = document.createElement('option');
          opt.value = cat.val;
          opt.textContent = cat.label;
          categorySelect.appendChild(opt);
        });
      }

      // 5. Popular chips
      if (chipsContainer) {
        chipsContainer.innerHTML = '';
        config.chips.forEach(chip => {
          const a = document.createElement('a');
          const baseRoute = mode === 'hire' ? '/explore' : '/jobs';
          a.href = baseRoute + '?q=' + encodeURIComponent(chip.query);
          a.textContent = chip.label;
          chipsContainer.appendChild(a);
        });
      }

      // 6. Right-side collage swap
      if (collageWork && collageHire) {
        if (mode === 'work') {
          collageHire.classList.remove('is-active');
          setTimeout(() => {
            collageHire.style.display = 'none';
            collageWork.style.display = 'flex';
            requestAnimationFrame(() => collageWork.classList.add('is-active'));
          }, 150);
        } else {
          collageWork.classList.remove('is-active');
          setTimeout(() => {
            collageWork.style.display = 'none';
            collageHire.style.display = 'flex';
            requestAnimationFrame(() => collageHire.classList.add('is-active'));
          }, 150);
        }
      }

      if (window.wbAnnounce) {
        window.wbAnnounce(`Switched to ${mode === 'work' ? 'Find Work' : 'Hire Talent'} mode.`);
      }
    }

    // Listen to wb-toggle-change from shared toggle engine
    document.addEventListener('wb-toggle-change', function (e) {
      if (e.detail && e.detail.group === 'hero-mode') {
        applyMode(e.detail.target);
      }
    });

    // Initial sync
    const initialActive = segmentedCtrl.querySelector('.segmented__btn.is-active');
    if (initialActive) {
      const mode = initialActive.getAttribute('data-toggle-target');
      if (mode && mode !== 'work') applyMode(mode);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initHeroMode);
  } else {
    initHeroMode();
  }
})();

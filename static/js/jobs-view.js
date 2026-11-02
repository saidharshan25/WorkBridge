/**
 * jobs-view.js — WorkBridge Jobs Filtering, Layout Switching & Bookmarks
 * 1. Animated Category & Skill Filter Chips (Single & Multi-select with active count & Clear)
 * 2. Animated Grid / List View Toggle with localStorage persistence
 * 3. Bookmark / Save Job with scale animation and auto-dismissing toast with Undo action.
 */
(function () {
  'use strict';

  const STORAGE_VIEW_KEY = 'wb-jobs-view';
  const STORAGE_SAVED_KEY = 'wb-saved-jobs';

  function initJobsSection() {
    const jobsGrid = document.querySelector('.jobs-grid');
    const jobCards = Array.from(document.querySelectorAll('.job-card'));
    const categoryChips = document.querySelectorAll('.jobs-filter-chips .chip-toggle');
    const skillChips = document.querySelectorAll('.jobs-skill-chips .chip-toggle');
    const activeCountBadge = document.getElementById('jobs-active-filter-count');
    const clearFiltersBtn = document.getElementById('jobs-clear-filters-btn');

    let selectedCategory = 'all';
    let selectedSkills = [];

    // 1. Filtering Logic with Animated Fade/Reflow
    function applyJobFilters() {
      let visibleCount = 0;

      jobCards.forEach(card => {
        const cardCategory = (card.getAttribute('data-job-category') || '').toLowerCase();
        const cardSkills = (card.getAttribute('data-job-skills') || '').toLowerCase().split(',').map(s => s.trim());

        const matchesCategory = (selectedCategory === 'all') || cardCategory.includes(selectedCategory.toLowerCase());
        const matchesSkills = (selectedSkills.length === 0) || selectedSkills.every(s => cardSkills.some(cs => cs.includes(s.toLowerCase())));

        if (matchesCategory && matchesSkills) {
          visibleCount++;
          card.style.display = '';
          requestAnimationFrame(() => {
            card.style.opacity = '1';
            card.style.transform = 'scale(1)';
          });
        } else {
          card.style.opacity = '0';
          card.style.transform = 'scale(0.97)';
          setTimeout(() => {
            if (card.style.opacity === '0') {
              card.style.display = 'none';
            }
          }, 180);
        }
      });

      // Update active filters badge & clear button
      const totalActiveFilters = (selectedCategory !== 'all' ? 1 : 0) + selectedSkills.length;
      if (activeCountBadge) {
        activeCountBadge.textContent = totalActiveFilters;
        activeCountBadge.style.display = totalActiveFilters > 0 ? 'inline-flex' : 'none';
      }
      if (clearFiltersBtn) {
        clearFiltersBtn.style.display = totalActiveFilters > 0 ? 'inline-flex' : 'none';
      }

      // Empty state handler if 0 matches
      let emptyMsg = document.getElementById('jobs-empty-filter-state');
      if (visibleCount === 0) {
        if (!emptyMsg && jobsGrid) {
          emptyMsg = document.createElement('div');
          emptyMsg.id = 'jobs-empty-filter-state';
          emptyMsg.className = 'card';
          emptyMsg.style.cssText = 'text-align: center; padding: 40px 20px; grid-column: 1 / -1;';
          emptyMsg.innerHTML = '<p style="font-weight: 600; margin-bottom: 4px;">No projects match your active filters.</p><p style="font-size: 13px; color: var(--text-muted);">Try deselecting one or more skill tags.</p>';
          jobsGrid.appendChild(emptyMsg);
        }
      } else if (emptyMsg) {
        emptyMsg.remove();
      }

      if (window.wbAnnounce) {
        window.wbAnnounce(`Showing ${visibleCount} project${visibleCount === 1 ? '' : 's'}`);
      }
    }

    // Category chips click
    categoryChips.forEach(chip => {
      chip.addEventListener('click', function () {
        categoryChips.forEach(c => {
          c.classList.remove('is-active');
          c.setAttribute('aria-pressed', 'false');
        });
        chip.classList.add('is-active');
        chip.setAttribute('aria-pressed', 'true');
        selectedCategory = chip.getAttribute('data-category') || 'all';
        applyJobFilters();
      });
    });

    // Skill chips click (multi-select)
    skillChips.forEach(chip => {
      chip.addEventListener('click', function () {
        const skill = chip.getAttribute('data-skill');
        const isActive = chip.classList.contains('is-active');

        chip.classList.toggle('is-active', !isActive);
        chip.setAttribute('aria-pressed', String(!isActive));

        if (!isActive) {
          if (!selectedSkills.includes(skill)) selectedSkills.push(skill);
        } else {
          selectedSkills = selectedSkills.filter(s => s !== skill);
        }

        applyJobFilters();
      });
    });

    // Clear filters button
    if (clearFiltersBtn) {
      clearFiltersBtn.addEventListener('click', function () {
        selectedCategory = 'all';
        selectedSkills = [];

        categoryChips.forEach((c, idx) => {
          c.classList.toggle('is-active', idx === 0);
          c.setAttribute('aria-pressed', idx === 0 ? 'true' : 'false');
        });

        skillChips.forEach(c => {
          c.classList.remove('is-active');
          c.setAttribute('aria-pressed', 'false');
        });

        applyJobFilters();
      });
    }

    // 2. Animated Grid / List View Toggle with localStorage
    const viewButtons = document.querySelectorAll('.view-btn[data-view]');

    function applyView(view) {
      if (!jobsGrid) return;

      // Animate transition with opacity
      jobsGrid.style.opacity = '0.6';
      jobsGrid.style.transition = 'opacity 140ms ease';

      setTimeout(() => {
        jobsGrid.classList.toggle('is-list-view', view === 'list');
        jobsGrid.style.opacity = '1';

        viewButtons.forEach(btn => {
          const isCurrent = btn.getAttribute('data-view') === view;
          btn.classList.toggle('is-active', isCurrent);
          btn.setAttribute('aria-pressed', isCurrent ? 'true' : 'false');
        });

        try {
          localStorage.setItem(STORAGE_VIEW_KEY, view);
        } catch (e) {}

        if (window.wbAnnounce) {
          window.wbAnnounce(`${view === 'list' ? 'List' : 'Grid'} view applied`);
        }
      }, 120);
    }

    viewButtons.forEach(btn => {
      btn.addEventListener('click', function () {
        applyView(btn.getAttribute('data-view'));
      });
    });

    // Restore saved view
    const savedView = localStorage.getItem(STORAGE_VIEW_KEY);
    if (savedView === 'list' || savedView === 'grid') {
      applyView(savedView);
    }

    // 3. Save Job Bookmark Toggle with Toast Notification & Undo
    let savedJobIds = [];
    try {
      savedJobIds = JSON.parse(localStorage.getItem(STORAGE_SAVED_KEY) || '[]');
    } catch (e) {
      savedJobIds = [];
    }

    function syncSavedButtons() {
      document.querySelectorAll('.btn-save[data-job-id]').forEach(btn => {
        const jobId = btn.getAttribute('data-job-id');
        const isSaved = savedJobIds.includes(jobId);
        btn.classList.toggle('is-saved', isSaved);
        btn.setAttribute('aria-pressed', isSaved ? 'true' : 'false');
        btn.setAttribute('title', isSaved ? 'Remove from saved projects' : 'Save project');
      });
    }

    document.addEventListener('click', function (e) {
      const saveBtn = e.target.closest('.btn-save[data-job-id]');
      if (!saveBtn) return;
      e.preventDefault();
      e.stopPropagation();

      const jobId = saveBtn.getAttribute('data-job-id');
      const jobTitle = saveBtn.getAttribute('data-job-title') || 'Project';
      if (!jobId) return;

      const idx = savedJobIds.indexOf(jobId);
      const wasSaved = idx > -1;

      if (wasSaved) {
        savedJobIds.splice(idx, 1);
        saveBtn.classList.remove('is-saved');
        saveBtn.setAttribute('aria-pressed', 'false');
        if (window.wbShowToast) {
          window.wbShowToast(`Removed "${jobTitle}" from saved list`, () => {
            savedJobIds.push(jobId);
            syncSavedButtons();
            localStorage.setItem(STORAGE_SAVED_KEY, JSON.stringify(savedJobIds));
          });
        }
      } else {
        savedJobIds.push(jobId);
        saveBtn.classList.add('is-saved');
        saveBtn.setAttribute('aria-pressed', 'true');
        // Gentle scale bump animation
        saveBtn.style.transform = 'scale(1.25)';
        setTimeout(() => saveBtn.style.transform = '', 180);

        if (window.wbShowToast) {
          window.wbShowToast(`Saved "${jobTitle}" to your list`, () => {
            const undoIdx = savedJobIds.indexOf(jobId);
            if (undoIdx > -1) savedJobIds.splice(undoIdx, 1);
            syncSavedButtons();
            localStorage.setItem(STORAGE_SAVED_KEY, JSON.stringify(savedJobIds));
          });
        }
      }

      try {
        localStorage.setItem(STORAGE_SAVED_KEY, JSON.stringify(savedJobIds));
      } catch (err) {}
    });

    syncSavedButtons();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initJobsSection);
  } else {
    initJobsSection();
  }
})();

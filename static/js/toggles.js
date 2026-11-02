/**
 * toggles.js — WorkBridge Complete Reusable Toggle Engine
 * 
 * Implements:
 * 1. .segmented: Tab-style control with sliding pill indicator (transform only, 200ms ease-out).
 *    Keyboard: ArrowLeft, ArrowRight, Home, End. role="tablist", role="tab", aria-selected.
 *    Supports cross-fade content swapping (150ms) with reserved min-height (zero layout shift).
 *    Configured via data-toggle-group, data-target, data-persist, data-default.
 * 2. .switch: Accessible on/off toggle switch, role="switch", aria-checked.
 *    Syncs with real hidden checkbox for native form submission.
 *    Configured via data-toggle-switch, data-persist, data-filter-target.
 * 3. .chip-toggle: Filter chips with filled active state.
 *    Supports data-mode="single|multi", data-chip-group, data-chip-value.
 * 4. .view-toggle: Grid / List view toggle (18px SVG), updates target container and persists to localStorage.
 * 5. .icon-toggle: Heart / bookmark / follow button with scale-pop animation, aria-pressed, and toast notification with Undo.
 * 6. .accordion-row: Expandable row with rotating chevron for milestones and FAQ.
 * 7. Screen reader live announcer: window.wbAnnounce(msg).
 * 8. Toast notification: window.wbShowToast(msg, undoFn).
 */

(function () {
  'use strict';

  // --------------------------------------------------------------------------
  // 1. Accessibility Live Announcer
  // --------------------------------------------------------------------------
  function ensureAnnouncer() {
    let announcer = document.getElementById('wb-live-announcer');
    if (!announcer) {
      announcer = document.createElement('div');
      announcer.id = 'wb-live-announcer';
      announcer.className = 'sr-only';
      announcer.setAttribute('aria-live', 'polite');
      announcer.setAttribute('aria-atomic', 'true');
      document.body.appendChild(announcer);
    }
    return announcer;
  }

  window.wbAnnounce = function (message) {
    if (!message) return;
    const announcer = ensureAnnouncer();
    announcer.textContent = '';
    setTimeout(function () {
      announcer.textContent = message;
    }, 50);
  };

  // --------------------------------------------------------------------------
  // 2. Sliding Segmented Controls (.segmented)
  // --------------------------------------------------------------------------
  function updateIndicator(segmentedEl, activeBtn) {
    if (!segmentedEl || !activeBtn) return;
    let indicator = segmentedEl.querySelector('.segmented__indicator');
    if (!indicator) {
      indicator = document.createElement('span');
      indicator.className = 'segmented__indicator';
      indicator.setAttribute('aria-hidden', 'true');
      segmentedEl.insertBefore(indicator, segmentedEl.firstChild);
    }

    const left = activeBtn.offsetLeft;
    const width = activeBtn.offsetWidth;

    segmentedEl.style.setProperty('--indicator-x', left + 'px');
    segmentedEl.style.setProperty('--indicator-w', width + 'px');
  }

  function swapContentPanes(group, targetId) {
    if (!targetId) return;

    // Look for panes matching this group or targetId
    const panes = document.querySelectorAll(
      `.wb-toggle-pane[data-group="${group}"], .wb-toggle-pane[data-toggle-group="${group}"]`
    );

    if (panes.length === 0) {
      // Direct ID lookup fallback
      const directTarget = document.getElementById(targetId);
      if (directTarget && directTarget.classList.contains('wb-toggle-pane')) {
        const parent = directTarget.parentElement;
        if (parent) {
          parent.querySelectorAll('.wb-toggle-pane').forEach(p => {
            if (p === directTarget) {
              p.classList.remove('is-hidden');
              p.classList.remove('is-fading-out');
              p.classList.add('is-fading-in');
            } else {
              p.classList.add('is-hidden');
            }
          });
        }
      }
      return;
    }

    panes.forEach(pane => {
      const paneId = pane.id || pane.getAttribute('data-pane-id') || pane.getAttribute('data-target');
      if (paneId === targetId || pane.getAttribute('data-toggle-target') === targetId) {
        pane.classList.remove('is-hidden');
        pane.classList.remove('is-fading-out');
        pane.classList.add('is-fading-in');
        setTimeout(() => pane.classList.remove('is-fading-in'), 160);
      } else {
        pane.classList.add('is-fading-out');
        setTimeout(() => {
          pane.classList.add('is-hidden');
          pane.classList.remove('is-fading-out');
        }, 150);
      }
    });
  }

  function initSegmentedControls() {
    const controls = document.querySelectorAll('.segmented');

    controls.forEach(ctrl => {
      // Ensure role="tablist"
      if (!ctrl.getAttribute('role')) {
        ctrl.setAttribute('role', 'tablist');
      }

      // Create indicator if missing
      let indicator = ctrl.querySelector('.segmented__indicator');
      if (!indicator) {
        indicator = document.createElement('span');
        indicator.className = 'segmented__indicator';
        indicator.setAttribute('aria-hidden', 'true');
        ctrl.insertBefore(indicator, ctrl.firstChild);
      }

      const buttons = Array.from(ctrl.querySelectorAll('.segmented__btn'));
      const groupName = ctrl.getAttribute('data-toggle-group');
      const persistKey = ctrl.getAttribute('data-persist');
      let savedVal = persistKey ? localStorage.getItem(persistKey) : null;

      // Select active button: check persisted -> active class -> aria-selected -> first
      let activeBtn = null;
      if (savedVal) {
        activeBtn = buttons.find(b => 
          b.getAttribute('data-target') === savedVal || 
          b.getAttribute('data-toggle-target') === savedVal ||
          b.getAttribute('data-value') === savedVal
        );
      }

      if (!activeBtn) {
        activeBtn = ctrl.querySelector('.segmented__btn.is-active') || 
                    ctrl.querySelector('.segmented__btn[aria-selected="true"]') || 
                    buttons[0];
      }

      buttons.forEach(btn => {
        if (!btn.getAttribute('role')) {
          btn.setAttribute('role', 'tab');
        }
        btn.setAttribute('tabindex', btn === activeBtn ? '0' : '-1');
        btn.setAttribute('aria-selected', btn === activeBtn ? 'true' : 'false');
        btn.classList.toggle('is-active', btn === activeBtn);
      });

      if (activeBtn) {
        updateIndicator(ctrl, activeBtn);
        const initialTarget = activeBtn.getAttribute('data-target') || activeBtn.getAttribute('data-toggle-target');
        if (groupName && initialTarget) {
          swapContentPanes(groupName, initialTarget);
        }
      }

      // Click handling
      buttons.forEach(btn => {
        btn.addEventListener('click', function (e) {
          if (btn.disabled || btn.getAttribute('aria-disabled') === 'true') {
            e.preventDefault();
            return;
          }

          buttons.forEach(b => {
            b.classList.remove('is-active');
            b.setAttribute('aria-selected', 'false');
            b.setAttribute('tabindex', '-1');
          });

          btn.classList.add('is-active');
          btn.setAttribute('aria-selected', 'true');
          btn.setAttribute('tabindex', '0');
          updateIndicator(ctrl, btn);

          const target = btn.getAttribute('data-target') || btn.getAttribute('data-toggle-target') || btn.getAttribute('data-value');

          if (persistKey && target) {
            try {
              localStorage.setItem(persistKey, target);
            } catch (err) {}
          }

          if (groupName && target) {
            swapContentPanes(groupName, target);
          }

          // Custom event
          ctrl.dispatchEvent(new CustomEvent('wb-toggle-change', {
            bubbles: true,
            detail: { group: groupName, target: target, button: btn }
          }));

          const label = btn.textContent.trim().replace(/\s+/g, ' ');
          window.wbAnnounce(label + ' selected');
        });
      });

      // Keyboard navigation (ArrowLeft, ArrowRight, Home, End)
      ctrl.addEventListener('keydown', function (e) {
        if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;

        const currentActive = ctrl.querySelector('.segmented__btn.is-active') || document.activeElement;
        const currentIndex = buttons.indexOf(currentActive);
        if (currentIndex === -1) return;

        e.preventDefault();
        let nextIndex;

        if (e.key === 'ArrowRight') {
          nextIndex = (currentIndex + 1) % buttons.length;
        } else if (e.key === 'ArrowLeft') {
          nextIndex = (currentIndex - 1 + buttons.length) % buttons.length;
        } else if (e.key === 'Home') {
          nextIndex = 0;
        } else if (e.key === 'End') {
          nextIndex = buttons.length - 1;
        }

        const nextBtn = buttons[nextIndex];
        if (nextBtn && !nextBtn.disabled) {
          nextBtn.focus();
          nextBtn.click();
        }
      });

      // Resize observer to align indicator
      if ('ResizeObserver' in window) {
        const ro = new ResizeObserver(() => {
          const current = ctrl.querySelector('.segmented__btn.is-active');
          if (current) updateIndicator(ctrl, current);
        });
        ro.observe(ctrl);
      }
    });
  }

  // --------------------------------------------------------------------------
  // 3. Accessible Switch Control (.switch)
  // --------------------------------------------------------------------------
  function initSwitches() {
    document.querySelectorAll('.switch').forEach(switchEl => {
      const input = switchEl.querySelector('.switch__input');
      if (!input) return;

      const switchName = input.getAttribute('data-toggle-switch') || input.name || switchEl.getAttribute('data-toggle-switch');
      const persistKey = switchEl.getAttribute('data-persist');

      // Set accessible attributes
      switchEl.setAttribute('role', 'switch');
      switchEl.setAttribute('aria-checked', input.checked ? 'true' : 'false');
      if (input.disabled) {
        switchEl.setAttribute('aria-disabled', 'true');
        switchEl.classList.add('is-disabled');
      }

      // Restore from localStorage if configured
      if (persistKey) {
        const saved = localStorage.getItem(persistKey);
        if (saved !== null) {
          input.checked = (saved === 'true');
          switchEl.setAttribute('aria-checked', input.checked ? 'true' : 'false');
        }
      }

      // Keyboard support on wrapper (Space & Enter)
      if (!switchEl.hasAttribute('tabindex')) {
        switchEl.setAttribute('tabindex', '0');
      }

      switchEl.addEventListener('keydown', function (e) {
        if (e.key === ' ' || e.key === 'Enter') {
          e.preventDefault();
          if (!input.disabled) {
            input.checked = !input.checked;
            input.dispatchEvent(new Event('change', { bubbles: true }));
          }
        }
      });

      input.addEventListener('change', function () {
        const isChecked = input.checked;
        switchEl.setAttribute('aria-checked', isChecked ? 'true' : 'false');

        if (persistKey) {
          try {
            localStorage.setItem(persistKey, String(isChecked));
          } catch (e) {}
        }

        // Filter target rows if data-filter-target is set
        const filterSelector = switchEl.getAttribute('data-filter-target') || input.getAttribute('data-filter-target');
        const filterAttr = switchEl.getAttribute('data-filter-attr') || 'data-available';
        if (filterSelector) {
          document.querySelectorAll(filterSelector).forEach(item => {
            if (!isChecked) {
              item.style.display = '';
            } else {
              const val = item.getAttribute(filterAttr);
              item.style.display = (val === 'true' || val === 'available') ? '' : 'none';
            }
          });
        }

        switchEl.dispatchEvent(new CustomEvent('wb-switch-change', {
          bubbles: true,
          detail: { name: switchName, checked: isChecked, input: input }
        }));

        const labelEl = switchEl.querySelector('.switch__label') || switchEl;
        const labelText = labelEl.textContent.trim().replace(/\s+/g, ' ');
        window.wbAnnounce(labelText + (isChecked ? ' enabled' : ' disabled'));
      });
    });
  }

  // --------------------------------------------------------------------------
  // 4. Chip Toggles (.chip-toggle & .chip-toggle-group)
  // --------------------------------------------------------------------------
  function initChipToggles() {
    document.querySelectorAll('.chip-toggle').forEach(chip => {
      if (!chip.getAttribute('role')) {
        chip.setAttribute('role', 'button');
      }
      if (!chip.hasAttribute('aria-pressed')) {
        chip.setAttribute('aria-pressed', chip.classList.contains('is-active') ? 'true' : 'false');
      }

      chip.addEventListener('click', function (e) {
        const group = chip.getAttribute('data-chip-group');
        const mode = chip.getAttribute('data-mode') || (chip.getAttribute('data-chip-multi') === 'true' ? 'multi' : 'single');
        const val = chip.getAttribute('data-chip-value') || chip.getAttribute('data-value') || chip.textContent.trim();

        if (mode === 'single' && group) {
          // Single select: uncheck siblings
          document.querySelectorAll(`.chip-toggle[data-chip-group="${group}"]`).forEach(c => {
            if (c !== chip) {
              c.classList.remove('is-active');
              c.setAttribute('aria-pressed', 'false');
            }
          });
          chip.classList.add('is-active');
          chip.setAttribute('aria-pressed', 'true');
        } else {
          // Multi select toggle
          const wasActive = chip.classList.contains('is-active');
          chip.classList.toggle('is-active', !wasActive);
          chip.setAttribute('aria-pressed', String(!wasActive));
        }

        // Active values in group
        const activeChips = Array.from(document.querySelectorAll(`.chip-toggle[data-chip-group="${group}"].is-active`))
          .map(c => c.getAttribute('data-chip-value') || c.getAttribute('data-value') || c.textContent.trim());

        chip.dispatchEvent(new CustomEvent('wb-chip-change', {
          bubbles: true,
          detail: { group, value: val, activeValues: activeChips, mode }
        }));

        const label = chip.textContent.trim().replace(/\s+/g, ' ');
        window.wbAnnounce(label + (chip.classList.contains('is-active') ? ' selected' : ' unselected'));
      });
    });
  }

  // --------------------------------------------------------------------------
  // 5. View Toggle (Grid / List) (.view-toggle)
  // --------------------------------------------------------------------------
  function initViewToggles() {
    document.querySelectorAll('.view-toggle').forEach(toggleWrap => {
      const targetSelector = toggleWrap.getAttribute('data-target') || 
                             toggleWrap.closest('[data-view-group]')?.getAttribute('data-view-group');
      const persistKey = toggleWrap.getAttribute('data-persist') || 'wb-jobs-view';
      const btns = toggleWrap.querySelectorAll('.view-toggle__btn, .view-toggle-btn');

      // Restore saved view mode
      const savedView = localStorage.getItem(persistKey) || 'grid';
      applyViewMode(savedView);

      btns.forEach(btn => {
        btn.addEventListener('click', function () {
          const view = btn.getAttribute('data-view');
          if (!view) return;

          applyViewMode(view);
          try {
            localStorage.setItem(persistKey, view);
          } catch (e) {}

          window.wbAnnounce(`Switched to ${view} view`);
        });
      });

      function applyViewMode(view) {
        btns.forEach(b => {
          const match = b.getAttribute('data-view') === view;
          b.classList.toggle('is-active', match);
          b.classList.toggle('active', match);
          b.setAttribute('aria-pressed', match ? 'true' : 'false');
        });

        // Find targets: via selector or data-view-target
        let targets = [];
        if (targetSelector && targetSelector.startsWith('#')) {
          const el = document.querySelector(targetSelector);
          if (el) targets.push(el);
        } else if (targetSelector) {
          targets = Array.from(document.querySelectorAll(`[data-view-target="${targetSelector}"], #${targetSelector}`));
        } else {
          targets = Array.from(document.querySelectorAll('.jobs-grid-v2, .freelancers-marketplace-grid, [data-view-target]'));
        }

        targets.forEach(container => {
          if (view === 'list') {
            container.classList.add('wb-list-view');
          } else {
            container.classList.remove('wb-list-view');
          }
        });
      }
    });
  }

  // --------------------------------------------------------------------------
  // 6. Icon Toggles (Heart / Bookmark / Follow) (.icon-toggle)
  // --------------------------------------------------------------------------
  function initIconToggles() {
    document.querySelectorAll('.icon-toggle').forEach(btn => {
      if (!btn.hasAttribute('aria-pressed')) {
        btn.setAttribute('aria-pressed', btn.classList.contains('is-active') ? 'true' : 'false');
      }

      btn.addEventListener('click', function (e) {
        e.preventDefault();
        e.stopPropagation();

        const wasActive = btn.classList.contains('is-active') || btn.getAttribute('aria-pressed') === 'true';
        const isNowActive = !wasActive;

        btn.classList.toggle('is-active', isNowActive);
        btn.setAttribute('aria-pressed', String(isNowActive));

        const actionType = btn.getAttribute('data-action') || 'save';
        const itemName = btn.getAttribute('data-name') || 'Item';
        const itemId = btn.getAttribute('data-id');

        // Manage localStorage persistence for saved jobs or followed freelancers
        if (itemId) {
          try {
            const storageKey = `wb-${actionType}s`;
            let saved = JSON.parse(localStorage.getItem(storageKey) || '[]');
            if (isNowActive) {
              if (!saved.includes(itemId)) saved.push(itemId);
            } else {
              saved = saved.filter(id => id !== itemId);
            }
            localStorage.setItem(storageKey, JSON.stringify(saved));
          } catch (err) {}
        }

        // Pop toast with Undo action
        if (isNowActive) {
          const toastMsg = actionType === 'follow' 
            ? `Now following ${itemName}` 
            : `Saved "${itemName}" to your list`;

          window.wbShowToast(toastMsg, function () {
            // Undo callback
            btn.classList.remove('is-active');
            btn.setAttribute('aria-pressed', 'false');
            if (itemId) {
              try {
                const storageKey = `wb-${actionType}s`;
                let saved = JSON.parse(localStorage.getItem(storageKey) || '[]');
                saved = saved.filter(id => id !== itemId);
                localStorage.setItem(storageKey, JSON.stringify(saved));
              } catch (err) {}
            }
          });
        } else {
          window.wbAnnounce(`Removed ${itemName} from saved items`);
        }

        btn.dispatchEvent(new CustomEvent('wb-icon-toggle', {
          bubbles: true,
          detail: { action: actionType, active: isNowActive, id: itemId }
        }));
      });
    });
  }

  // --------------------------------------------------------------------------
  // 7. Accordion Rows (.accordion-row)
  // --------------------------------------------------------------------------
  function initAccordions() {
    document.querySelectorAll('.accordion-row__header').forEach(header => {
      header.addEventListener('click', function () {
        const row = header.closest('.accordion-row');
        if (!row) return;

        const isExpanded = header.getAttribute('aria-expanded') === 'true';
        const nextState = !isExpanded;

        // If parent has data-single="true", collapse others
        const parent = row.parentElement;
        if (parent && parent.getAttribute('data-accordion-single') === 'true') {
          parent.querySelectorAll('.accordion-row').forEach(other => {
            if (other !== row) {
              other.classList.remove('is-open');
              const otherHeader = other.querySelector('.accordion-row__header');
              if (otherHeader) otherHeader.setAttribute('aria-expanded', 'false');
            }
          });
        }

        header.setAttribute('aria-expanded', String(nextState));
        row.classList.toggle('is-open', nextState);

        const label = header.textContent.trim().replace(/\s+/g, ' ');
        window.wbAnnounce(label + (nextState ? ' expanded' : ' collapsed'));
      });
    });
  }

  // --------------------------------------------------------------------------
  // 8. Toast Notification System
  // --------------------------------------------------------------------------
  window.wbShowToast = function (message, undoAction) {
    let container = document.getElementById('wb-toast-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'wb-toast-container';
      container.className = 'toast-container';
      container.setAttribute('aria-live', 'polite');
      document.body.appendChild(container);
    }

    const toast = document.createElement('div');
    toast.className = 'toast-notification';
    toast.setAttribute('role', 'status');

    const textSpan = document.createElement('span');
    textSpan.textContent = message;
    toast.appendChild(textSpan);

    if (undoAction && typeof undoAction === 'function') {
      const undoBtn = document.createElement('button');
      undoBtn.type = 'button';
      undoBtn.className = 'toast-notification__undo';
      undoBtn.textContent = 'Undo';
      undoBtn.setAttribute('aria-label', `Undo ${message}`);
      undoBtn.addEventListener('click', () => {
        undoAction();
        toast.remove();
        window.wbAnnounce('Action undone');
      });
      toast.appendChild(undoBtn);
    }

    container.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateY(8px)';
      toast.style.transition = 'opacity 200ms ease, transform 200ms ease';
      setTimeout(() => toast.remove(), 220);
    }, 4000);
  };

  // --------------------------------------------------------------------------
  // Master Initialization
  // --------------------------------------------------------------------------
  function initAllToggles() {
    initSegmentedControls();
    initSwitches();
    initChipToggles();
    initViewToggles();
    initIconToggles();
    initAccordions();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initAllToggles);
  } else {
    initAllToggles();
  }

  window.wbUpdateSegmentedIndicator = updateIndicator;
  window.wbInitToggles = initAllToggles;
})();

# WorkBridge Design System v3.1 — Confident Editorial Marketplace

This design system shifts WorkBridge from a generic SaaS appearance to an editorial marketplace inspired by **Linear's precision** and **Read.cv / Contra's personality**.

---

## 1. Modular Architecture

```
static/
├── css/
│   ├── tokens.css        # Palette (#F6F3EE / #101311 / #1F6B4F), typography, spacing, radii
│   ├── base.css          # Reset, accessible focus outlines, buttons, inputs, alerts
│   ├── components.css    # Shared toggles (.segmented, .switch, .chip-toggle), navbar, cards, footer
│   └── home.css          # Recomposed hero collage, bento grid, pricing table, FAQ tabs
└── js/
    ├── toggles.js        # Universal toggle engine (sliding pill, switch, chips, live announcer)
    ├── currency.js       # Live currency converter (USD/EUR/INR) with count tween
    ├── theme.js          # Light/dark mode with localStorage & OS detection
    ├── nav.js            # Sticky scroll elevation & mobile menu with focus trap
    ├── hero-toggle.js    # Find Work / Hire Talent mode switcher & right collage cross-fade
    ├── jobs-view.js      # Job filter chips, multi-select skills, grid/list view, bookmark toast
    ├── accordion.js      # Accessible single-expand FAQ accordion
    ├── reveal.js         # IntersectionObserver 12px fade-and-rise on scroll
    └── main.js           # Talent pricing toggle, follow button, fees comparison, language menu
```

---

## 2. Reusable Toggle Engine (`toggles.js` & `components.css`)

### 1. Sliding Segmented Control (`.segmented`)
```html
<div class="segmented" role="tablist" data-toggle-group="hero-mode">
  <span class="segmented__indicator" aria-hidden="true"></span>
  <button type="button" class="segmented__btn is-active" role="tab" aria-selected="true" data-toggle-target="work">Find Work</button>
  <button type="button" class="segmented__btn" role="tab" aria-selected="false" data-toggle-target="hire">Hire Talent</button>
</div>
```
- **Sliding indicator:** Automatically measures the active button's offset and width.
- **Keyboard navigation:** Uses `ArrowLeft` and `ArrowRight` with `role="tablist"` and `role="tab"`.
- **Events:** Dispatches `wb-toggle-change` with `{ group, target, button }`.

### 2. On/Off Switch (`.switch`)
```html
<label class="switch">
  <input type="checkbox" class="switch__input" data-toggle-switch="talent-availability" />
  <span class="switch__track" aria-hidden="true">
    <span class="switch__thumb"></span>
  </span>
  <span class="switch__label">Available now</span>
</label>
```
- **Accessibility:** Uses native checkbox semantics with visible focus-visible outline.
- **Events:** Dispatches `wb-switch-change` with `{ name, checked }`.

### 3. Chip Toggles (`.chip-toggle`)
```html
<!-- Single Select -->
<button type="button" class="chip-toggle is-active" data-chip-group="jobs-cat" data-category="all" aria-pressed="true">All</button>

<!-- Multi-Select -->
<button type="button" class="chip-toggle" data-chip-group="jobs-skills" data-chip-multi="true" data-skill="Python" aria-pressed="false">Python</button>
```
- **Events:** Dispatches `wb-chip-change` with `{ group, value, activeValues, isMulti }`.

### 4. Live Announcer & Toast System
- `window.wbAnnounce(message)`: Automatically announces state changes to screen readers via `#wb-live-announcer`.
- `window.wbShowToast(message, undoAction)`: Displays a 4-second auto-dismissing toast with an optional `Undo` callback.
- `window.wbApplyCurrency(code, animate)`: Live currency engine converting all `[data-price-usd]` elements.

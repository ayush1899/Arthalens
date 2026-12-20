# UI/UX Standards & Design Guidelines

## 1. Design Vision

ArthaLens should feel like a **premium financial intelligence terminal** with the depth of Bloomberg Terminal, the charting experience of TradingView, the usability of modern investment apps like Infosys IndiGo or Smallcase, and the visual polish of premium SaaS products.

**NOT:** Generic template, neon flashy, overly animated, cluttered, mobile-after-thought.

**YES:** Elegant, premium, purposeful, responsive, accessible, performant.

## 2. Color Palette

### Dark Theme (Primary)
```
Background:
  Primary:     #0f1419  (Deep navy, almost black)
  Secondary:   #1a1f2e  (Dark blue-gray)
  Tertiary:    #252d3d  (Slightly lighter for depth)

Surfaces:
  Card:        #1a1f2e  (Elevated surface)
  Input:       #0f1419  (Form inputs)
  Hover:       #2a3344  (Hover state)

Accents:
  Positive:    #10b981  (Emerald - gains, bullish)
  Negative:    #ef4444  (Red - losses, bearish)
  Neutral:     #64748b  (Slate - neutral data)
  Primary:     #0ea5e9  (Cyan - AI, interactive)
  Secondary:   #8b5cf6  (Violet - secondary actions)

Text:
  Primary:     #f1f5f9  (Light slate)
  Secondary:   #94a3b8  (Medium slate)
  Tertiary:    #64748b  (Muted slate)
  Disabled:    #475569  (Disabled text)
```

### Light Theme
```
Background:
  Primary:     #f8fafc  (Off-white)
  Secondary:   #f1f5f9  (Light gray)
  Tertiary:    #e2e8f0  (Slightly darker)

Surfaces:
  Card:        #ffffff  (White)
  Input:       #f8fafc  (Light input)
  Hover:       #f1f5f9  (Hover state)

Accents:
  Positive:    #059669  (Emerald - darker for light theme)
  Negative:    #dc2626  (Red - darker)
  Neutral:     #64748b  (Slate)
  Primary:     #0284c7  (Blue - darker AI accent)
  Secondary:   #7c3aed  (Violet)

Text:
  Primary:     #0f172a  (Dark text)
  Secondary:   #334155  (Medium text)
  Tertiary:    #64748b  (Muted text)
  Disabled:    #cbd5e1  (Disabled text)
```

## 3. Typography

### Font Selection
- **Primary font:** Inter or Roboto (system fonts)
- **Monospace:** Fira Code or JetBrains Mono (for prices, ticker symbols)
- **Line height:** 1.5 for body, 1.2 for headings

### Type Scale
```
Display:    48px, font-weight 700
Heading 1:  36px, font-weight 700
Heading 2:  28px, font-weight 700
Heading 3:  24px, font-weight 600
Heading 4:  20px, font-weight 600
Heading 5:  16px, font-weight 600
Heading 6:  14px, font-weight 600
Body Large: 16px, font-weight 400
Body:       14px, font-weight 400
Body Small: 12px, font-weight 400
Label:      12px, font-weight 600
Caption:    11px, font-weight 400
```

### Financial Numerals
- **Use:** Tabular numerals (fixed-width digits)
- **Apply to:** Prices, quantities, percentages, volumes
- **Benefit:** Easier scanning and comparison

## 4. Spacing System

```
4px   - smallest gaps, inline spacing
8px   - tight spacing, related elements
12px  - standard small spacing
16px  - standard spacing, component padding
24px  - large spacing, section gaps
32px  - extra large spacing, major sections
48px  - huge spacing, page-level sections

Apply as multiples of 4px for consistency.
```

## 5. Component Patterns

### Buttons
```
Primary Button:
  Background: #0ea5e9 (Cyan)
  Text: white
  Padding: 8px 16px
  Border radius: 6px
  Hover: #0284c7 (darker)
  Disabled: #475569

Secondary Button:
  Background: transparent
  Border: 1px #64748b
  Text: #f1f5f9
  Hover background: #2a3344

Danger Button:
  Background: #ef4444
  Text: white
  Hover: #dc2626
```

### Cards
```
- Background: surface color (adjusted per theme)
- Border radius: 8px
- Padding: 16px or 24px
- Shadow: subtle elevation (0 1px 3px rgba(0,0,0,0.1))
- Hover: slight scale (1.02) or shadow increase
```

### Forms
```
- Label: 12px, font-weight 600, above input
- Input: 14px, padding 10px 12px, border 1px #64748b
- Placeholder: muted color, should not be sole instruction
- Error: red text below input, red border
- Success: green text, green checkmark
- Help text: smaller, secondary color below input
```

### Tables
```
- Header: bold, slightly darker background
- Rows: alternating subtle background (every other row)
- Hover: highlight row on hover
- Sorting: clickable headers with up/down arrows
- Pagination: at bottom, numbered or cursor-based
- Responsiveness: horizontal scroll on mobile, or stacked view
```

## 6. Data Visualization

### Financial Charts
```
Candlestick:
  Up candle:   #10b981 (Emerald)
  Down candle: #ef4444 (Red)
  Wicks:       same color as candle body

Volume:
  Up volume:   #10b981 with 40% opacity
  Down volume: #ef4444 with 40% opacity

Indicators:
  SMA/EMA:     #0ea5e9 (Cyan)
  RSI:         #8b5cf6 (Violet)
  MACD:        #0ea5e9 (line), #ef4444 (histogram)
  Bands:       #94a3b8 (gray bands)

Grid:
  Color:       #2a3344 (subtle)
  Opacity:     20%
  Width:       1px
```

### Performance Charts
```
Gains:        #10b981 (Emerald)
Losses:       #ef4444 (Red)
Neutral:      #64748b (Slate)

Multi-line:   Use distinct colors from accent palette
```

### Heatmaps
```
Scale: Green (-) → Gray (neutral) → Red (+)
Examples:
  - Sector performance: green for best, red for worst
  - Correlation: green for positive, red for negative
```

## 7. Layout Principles

### Dashboard
```
┌─────────────────────────────────────────────────────────┐
│  Top Navigation (ArthaLens | Search | Market | Profile) │
├──────────┬────────────────────────────────────────────┐
│          │                                             │
│ Sidebar  │        Main Content Area                    │
│ (Nav)    ├─────────────────────────────────────────┤
│          │  Market Ticker (sticky top)                │
│          ├─────────────────────────────────────────┤
│          │  Dashboard Grid                            │
│          │  ┌──────────────┬──────────────┐           │
│          │  │ Opportunities│ Portfolio    │           │
│          │  │ (rank by AI) │ Summary      │           │
│          │  ├──────────────┼──────────────┤           │
│          │  │ Market Chart (full width)   │           │
│          │  ├──────────────────────────────┤           │
│          │  │ News / Alerts              │           │
│          │  └──────────────────────────────┘           │
│          │                                             │
└──────────┴────────────────────────────────────────────┘
```

### Mobile Layout
```
┌─────────────────────────────────┐
│ Hamburger | Search | Profile    │
├─────────────────────────────────┤
│ Market Ticker (scrollable)      │
├─────────────────────────────────┤
│ Dashboard (single column, stack)│
├─────────────────────────────────┤
│ Navigation (bottom tab bar)     │
└─────────────────────────────────┘
```

## 8. Responsive Breakpoints

```
Mobile:     < 640px   (phone)
Tablet:     640px - 1024px
Desktop:    1024px - 1920px
Ultra-wide: > 1920px
```

## 9. Animation & Transitions

### Principles
- **Purpose:** Every animation should guide the user's attention
- **Duration:** Instant (0ms) for state changes, 150-200ms for transitions
- **Easing:** Use `ease-out` for entering, `ease-in` for exiting
- **Performance:** Use `transform` and `opacity` only (60 FPS)

### Examples
```
Button hover:   scale(1.05) + background change, 150ms ease-out
Page transition: fade in 200ms ease-out
Chart draw:     animate values in 300-500ms
Dropdown open:  slide down + fade in 150ms ease-out
Alert appear:   slide in from top + fade in 300ms ease-out
Loading:        spinning icon, 1s linear infinite (but hide if <200ms)
```

### Avoid
- Jittery animations
- Animations longer than 500ms (unless loading)
- Gratuitous motion
- Automatic scroll animations

## 10. Dark/Light Mode

### Implementation
```
// CSS variables for theming
:root {
  --bg-primary: #0f1419;
  --bg-secondary: #1a1f2e;
  --text-primary: #f1f5f9;
  --accent-positive: #10b981;
  --accent-negative: #ef4444;
  /* ... */
}

[data-theme="light"] {
  --bg-primary: #f8fafc;
  --bg-secondary: #ffffff;
  --text-primary: #0f172a;
  --accent-positive: #059669;
  --accent-negative: #dc2626;
  /* ... */
}
```

### Toggle
- **Location:** Top-right corner, next to profile menu
- **Icon:** Sun (light mode) / Moon (dark mode)
- **Persistence:** Save to localStorage, honor system preference
- **Transition:** 150ms ease-out cross-fade

## 11. Accessibility Requirements

### WCAG AA Compliance

```
Color Contrast:
  - Text on background: ≥4.5:1 (normal text)
  - Text on background: ≥3:1 (large text ≥18px or 14px bold)
  - Interactive elements: ≥3:1 on adjacent colors

Keyboard Navigation:
  - Tab order: logical and visible
  - Focus indicator: visible (at least 2px outline)
  - Skip links: "Skip to main content"
  - All interactive: operable with keyboard

Screen Readers:
  - Semantic HTML: proper heading hierarchy
  - ARIA labels: for icon buttons, hidden content
  - Form labels: associated with inputs
  - Error messages: associated with inputs
  - Live regions: for dynamic updates

Motion:
  - Respect: prefers-reduced-motion media query
  - Disable: auto-playing animations for sensitive users

Text:
  - Font size: minimum 12px
  - Line height: at least 1.5
  - Letter spacing: at least 0.12em
  - Word spacing: at least 0.16em
```

### Testing Checklist
- [ ] Run automated checks (axe, Lighthouse)
- [ ] Manual keyboard navigation
- [ ] Screen reader test (NVDA/JAWS on Windows)
- [ ] Color contrast verified
- [ ] Reduced motion tested
- [ ] Mobile accessibility tested
- [ ] Form validation accessible
- [ ] Error messages clear

## 12. Performance Standards

### Loading States
```
<100ms:  Skip loading state (instant feels better)
100-500ms: Show subtle loading indicator (spinner/skeleton)
>500ms:  Show progress indication
```

### Core Web Vitals Targets
```
Largest Contentful Paint (LCP):  <2.5s (green)
First Input Delay (FID):         <100ms (green)
Cumulative Layout Shift (CLS):   <0.1 (green)

Target: 100 Lighthouse score for performance
```

### Image Optimization
- **Format:** Use WebP with fallback to PNG/JPG
- **Size:** Optimize for different devices
- **Lazy load:** Images below the fold
- **Responsive:** Use srcset for different sizes

## 13. Accessibility Audit Checklist

Before shipping any page:

```
Visual Design:
 [ ] Dark theme looks premium
 [ ] Light theme looks premium
 [ ] Icons are recognizable
 [ ] Color contrast ≥4.5:1
 [ ] Focus states visible
 [ ] Loading states clear
 [ ] Error states clear

Navigation:
 [ ] Main navigation obvious
 [ ] Breadcrumbs present (if needed)
 [ ] Active page indicated
 [ ] Search readily available
 [ ] Mobile menu works

Forms:
 [ ] Labels associated with inputs
 [ ] Validation errors clear
 [ ] Success messages present
 [ ] Help text provided
 [ ] Tab order logical
 [ ] Keyboard operable

Accessibility:
 [ ] Keyboard navigation works
 [ ] Screen reader tested
 [ ] Color not only indicator
 [ ] Reduced motion respected
 [ ] Alt text for images
 [ ] ARIA labels for icons
 [ ] Semantic HTML used

Performance:
 [ ] Loads in <2.5s
 [ ] No layout shifts
 [ ] Smooth interactions
 [ ] Mobile fast
 [ ] Responsive tested
```

## 14. Component Library Structure

```
components/
├── ui/
│   ├── Button.tsx
│   ├── Input.tsx
│   ├── Card.tsx
│   ├── Table.tsx
│   ├── Modal.tsx
│   ├── Tabs.tsx
│   └── Badge.tsx
├── financial/
│   ├── Chart.tsx
│   ├── CandlestickChart.tsx
│   ├── PriceDisplay.tsx
│   ├── IndicatorBadge.tsx
│   └── PerformanceChart.tsx
├── layout/
│   ├── Sidebar.tsx
│   ├── TopNav.tsx
│   ├── Dashboard.tsx
│   └── Page.tsx
└── forms/
    ├── InstrumentSearch.tsx
    ├── PortfolioForm.tsx
    └── FilterPanel.tsx
```


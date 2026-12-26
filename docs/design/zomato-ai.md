---
name: Zomato AI
colors:
  surface: '#fcf9f8'
  surface-dim: '#dcd9d9'
  surface-bright: '#fcf9f8'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f6f3f2'
  surface-container: '#f0eded'
  surface-container-high: '#eae7e7'
  surface-container-highest: '#e5e2e1'
  on-surface: '#1b1b1b'
  on-surface-variant: '#5b403f'
  inverse-surface: '#313030'
  inverse-on-surface: '#f3f0ef'
  outline: '#8f6f6e'
  outline-variant: '#e4bebc'
  surface-tint: '#bb162c'
  primary: '#b7122a'
  on-primary: '#ffffff'
  primary-container: '#db313f'
  on-primary-container: '#fffbff'
  inverse-primary: '#ffb3b1'
  secondary: '#635d5e'
  on-secondary: '#ffffff'
  secondary-container: '#eae0e1'
  on-secondary-container: '#696364'
  tertiary: '#006762'
  on-tertiary: '#ffffff'
  tertiary-container: '#00837c'
  on-tertiary-container: '#f3fffd'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#ffdad8'
  primary-fixed-dim: '#ffb3b1'
  on-primary-fixed: '#410007'
  on-primary-fixed-variant: '#92001c'
  secondary-fixed: '#eae0e1'
  secondary-fixed-dim: '#cdc4c5'
  on-secondary-fixed: '#1f1a1b'
  on-secondary-fixed-variant: '#4b4546'
  tertiary-fixed: '#8ef4eb'
  tertiary-fixed-dim: '#71d7cf'
  on-tertiary-fixed: '#00201e'
  on-tertiary-fixed-variant: '#00504c'
  background: '#fcf9f8'
  on-background: '#1b1b1b'
  surface-variant: '#e5e2e1'
typography:
  headline-lg:
    fontFamily: Inter
    fontSize: 28px
    fontWeight: '600'
    lineHeight: 36px
    letterSpacing: -0.02em
  headline-lg-mobile:
    fontFamily: Inter
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
    letterSpacing: -0.015em
  headline-md:
    fontFamily: Inter
    fontSize: 22px
    fontWeight: '600'
    lineHeight: 28px
    letterSpacing: -0.015em
  headline-sm:
    fontFamily: Inter
    fontSize: 18px
    fontWeight: '600'
    lineHeight: 24px
    letterSpacing: -0.01em
  title-lg:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '600'
    lineHeight: 22px
  title-md:
    fontFamily: Inter
    fontSize: 15px
    fontWeight: '500'
    lineHeight: 20px
  body-lg:
    fontFamily: Inter
    fontSize: 15px
    fontWeight: '400'
    lineHeight: 22px
  body-md:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 20px
  body-sm:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: '400'
    lineHeight: 18px
  label-lg:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '500'
    lineHeight: 20px
  label-md:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '500'
    lineHeight: 16px
  label-sm:
    fontFamily: Inter
    fontSize: 11px
    fontWeight: '500'
    lineHeight: 14px
    letterSpacing: 0.02em
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  gutter: 1rem
  margin: 1.25rem
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 0.75rem
  space-lg: 1rem
  space-xl: 1.5rem
---

## Brand & Style

This design system establishes a premium, minimalist, and modern aesthetic tailored for intelligent restaurant discovery. It targets discerning diners who value speed, clarity, and curated culinary recommendations without visual clutter. The interface evokes a sense of effortless sophistication, trust, and culinary refinement.

Drawing from **Minimalism** and **Corporate / Modern** design movements, the visual language relies on generous breathing room, crisp typographic hierarchy, and a disciplined, high-contrast neutral canvas punctuated by purposeful brand accents. Every element is designed to feel light, responsive, and quietly intelligent, keeping the focus on food photography, dining details, and AI-curated insights.

## Colors

The color system operates on a strict, restrained light-mode palette. No unrelated colors are introduced; visual hierarchy is achieved through tonal contrast and disciplined accent placement.

- **Primary (`#E23744`):** Zomato red is reserved strictly for primary calls-to-action, active/selected states, and key highlights (such as top-rated badges or active AI indicators).
- **Secondary Accent (`#FFF5F6`):** A soft, light red tint used exclusively for AI-generated insight containers, selected filter chips, and subtle hover or active-state backgrounds.
- **Surfaces & Backgrounds:** Pure white (`#FFFFFF`) serves as the primary surface for cards, modals, and elevated containers. Light grey (`#F8F8F8`) is used for the main application canvas, secondary surfaces, and subtle section dividers.
- **Typography & Borders:** Primary text uses deep charcoal (`#1C1C1C`) for maximum legibility, while secondary metadata, captions, and placeholders use a muted slate grey (`#696969`). Structural separation is handled by subtle `1px` borders in `#E8E8E8`.

## Typography

**Inter** is used exclusively across all typographic roles to maintain a clean, systematic, and contemporary voice. Weights are intentionally restrained—relying on Regular (`400`), Medium (`500`), and SemiBold (`600`)—to avoid oversized, heavy, or aggressive headings.

- **Headlines:** Compact and balanced, with tight negative letter-spacing (`-0.01em` to `-0.02em`) for a refined editorial feel. `headline-lg` scales down to `headline-lg-mobile` on smaller viewports to preserve screen real estate.
- **Body & Titles:** `body-md` (`14px`) serves as the default reading size for restaurant descriptions and AI responses, paired with `title-lg` (`16px`) for card headers.
- **Labels:** Crisp `500` weight labels ensure clear scannability for ratings, cuisine tags, distance, and interactive controls.

## Layout & Spacing

The design system uses a **fluid grid** paired with compact, sophisticated spacing that maximizes content density without feeling cramped.

- **Grid & Breakpoints:**
  - **Mobile (`< 768px`):** 4-column fluid grid with `1rem` (`16px`) gutters and `1.25rem` (`20px`) outer margins. Cards stack vertically in a single column.
  - **Tablet (`768px – 1024px`):** 8-column fluid grid with `1rem` gutters and `1.5rem` outer margins. Restaurant cards reflow into a 2-column grid.
  - **Desktop (`> 1024px`):** 12-column fluid grid with `1rem` gutters, centered within a `1200px` maximum container width. Discovery feeds display 3-column card grids, while AI chat and map views use a split-pane layout.
- **Spacing Rhythm:** Component internals rely on `space-sm` (`8px`) and `space-md` (`12px`) for tight, cohesive grouping, while `space-lg` (`16px`) and `space-xl` (`24px`) separate distinct sections and card groups.

## Elevation & Depth

Visual hierarchy is achieved through **tonal layers** and **low-contrast outlines**, supported by very restrained, soft ambient shadows.

- **Tonal Layering:** Primary `#FFFFFF` cards sit cleanly atop `#F8F8F8` secondary backgrounds, creating natural separation without heavy drop shadows.
- **Subtle Borders:** Interactive containers, cards, and inputs use a crisp `1px solid #E8E8E8` border to define edges precisely.
- **Restrained Shadows:** Shadows are reserved for floating elements (such as sticky AI prompt bars, dropdown menus, and hover states on clickable cards). When applied, use a soft, diffused shadow (`0 2px 8px rgba(28, 28, 28, 0.04)` at rest, expanding to `0 6px 16px rgba(28, 28, 28, 0.08)` on hover).

## Shapes

The shape language is **rounded and refined**, balancing modern approachability with crisp, structured geometry.

- **Standard Containers (`8px` – `12px`):** Buttons, input fields, and dropdowns use `8px` (`0.5rem`) corner radii. Restaurant cards, AI insight boxes, and modal dialogs use `12px` (`0.75rem`) radii for a softer, premium silhouette.
- **Pills & Badges:** Filter chips and status badges use full pill rounding (`9999px`) to clearly distinguish interactive tags from rectangular content cards.

## Components

- **Buttons:** Primary buttons use `#E23744` fills with `#FFFFFF` `label-lg` text and `8px` rounded corners. Secondary buttons use `#FFFFFF` backgrounds, `1px solid #E8E8E8` borders, and `#1C1C1C` text. Ghost buttons use transparent backgrounds with `#E23744` or `#1C1C1C` text.
- **Chips:** Filter and cuisine chips use pill-shaped containers (`9999px` radius) with `space-xs` vertical and `space-md` horizontal padding. Unselected chips have `#FFFFFF` backgrounds with `1px solid #E8E8E8` borders; selected chips transition to `#FFF5F6` backgrounds with `1px solid #E23744` borders and `#E23744` text.
- **Cards:** Restaurant discovery cards feature `#FFFFFF` backgrounds, `12px` rounded corners, `1px solid #E8E8E8` borders, and `space-lg` (`16px`) internal padding. Images sit flush at the top with matching top corner radii.
- **Input Fields:** Search and form inputs use `#FFFFFF` backgrounds, `1px solid #E8E8E8` borders, `8px` rounded corners, and `space-md` (`12px`) padding. Focus states shift the border to `#1C1C1C` or `#E23744` without heavy outer glows.
- **Lists:** Menu items and search results use clean vertical lists separated by `1px solid #E8E8E8` hairline dividers and `space-md` vertical padding.
- **Checkboxes & Radio Buttons:** Minimal `18px` controls with `1.5px` `#E8E8E8` borders at rest, filling with `#E23744` and crisp `#FFFFFF` indicators when selected.
- **AI Prompt Bar & Recommendation Cards:** The persistent AI discovery bar uses a `12px` rounded `#FFFFFF` container with a soft ambient shadow and a `#E23744` submit icon. AI-curated reasoning blocks within results use `#FFF5F6` backgrounds, `1px solid #FADADD` (or `#E8E8E8`) borders, and `space-md` padding to subtly highlight personalized insights.

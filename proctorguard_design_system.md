---
name: "ProctorGuard Spatial Glass"
description: "High-tech 3D spatial glassmorphic design system for an online examination platform with face-based biometric proctoring."
---

## Overview

ProctorGuard Spatial Glass pairs an architectural alabaster-silver light canvas (`#F2F2F2` and `#CBCBCB`) with frosted translucent glass panels, deep forest-emerald biometric accents (`#174D38`), and high-contrast oxblood security indicators (`#4D1717`). Designed for high-stakes academic and certification assessments, the interface balances calm, distraction-free exam focus with unmistakable, real-time AI proctoring transparency.

## Colors

The palette anchors on a crisp light alabaster canvas (`#F2F2F2`) with architectural silver borders (`#CBCBCB`) and elevated frosted-glass surfaces (`#FFFFFF` at 82% opacity). Deep forest emerald (`#174D38`) drives primary actions, biometric meshes, orbital rings, and verified states, while deep oxblood (`#4D1717`) strictly communicates proctoring flags and security lock states.

```yaml
colors:
  primary: "#174D38"
  on-primary: "#FFFFFF"
  primary-container: "#D6EDE3"
  on-primary-container: "#002114"
  secondary: "#174D38"
  on-secondary: "#FFFFFF"
  secondary-container: "#E2EFE9"
  on-secondary-container: "#002114"
  surface: "#F2F2F2"
  surface-dim: "#E6E6E6"
  surface-container: "#FFFFFF"
  surface-container-high: "#EAEAEA"
  on-surface: "#1A1C1C"
  on-surface-variant: "#454747"
  outline: "#767777"
  outline-variant: "#CBCBCB"
  success: "#174D38"
  on-success: "#FFFFFF"
  success-container: "#D6EDE3"
  on-success-container: "#002114"
  warning: "#9A5B00"
  on-warning: "#FFFFFF"
  warning-container: "#FEF3C7"
  on-warning-container: "#451A03"
  error: "#4D1717"
  on-error: "#FFFFFF"
  error-container: "#F5E2E2"
  on-error-container: "#3A090A"
```

## Typography

**Plus Jakarta Sans** provides geometric, futuristic authority for display and section headings, while **Inter** delivers high-legibility UI copy and form labels. **Fira Code** renders biometric match percentages, countdown timers, and event timestamps with strict `tabular-nums` alignment.

```yaml
typography:
  display-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 48px
    fontWeight: 700
    lineHeight: 56px
    letterSpacing: -0.96px
  display-lg-mobile:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 40px
    letterSpacing: -0.48px
  headline-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 40px
    letterSpacing: -0.48px
  headline-lg-mobile:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 24px
    fontWeight: 700
    lineHeight: 32px
    letterSpacing: -0.24px
  headline-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.24px
  title-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: -0.15px
  title-md:
    fontFamily: "Inter"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Inter"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
    letterSpacing: 0.1px
  label-lg:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.2px
  label-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 14px
    letterSpacing: 0.3px
  mono-lg:
    fontFamily: "Fira Code"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: 0px
  mono-md:
    fontFamily: "Fira Code"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "Fira Code"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

Desktop screens use a 12-column fluid-to-max-width grid (max `1360px`) on a `4px` base spacing grid (`8px` primary rhythm). Generous `24px`–`32px` gutters separate floating glass panels so ambient halos and depth shadows breathe without visual crowding.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 48px
  page-margin: 32px
```

## Elevation & Depth

Hierarchy is constructed through **3D spatial glassmorphism**: translucent `#111B33` panels at 75% opacity (`backdrop-blur-xl`), crisp `1px` luminous cyan/cobalt top-edge inner highlights (`inset 0 1px 0 rgba(34, 211, 238, 0.18)`), and multi-depth ambient drop shadows (`0 24px 60px -12px rgba(2, 6, 18, 0.85)`). Hero biometric visuals—orbital rings, 3D face meshes, and live webcam frames—use subtle 3D perspective tilts and volumetric radial light halos (`rgba(37, 99, 235, 0.18)` / `rgba(34, 211, 238, 0.12)`) to float above the deep space canvas.

## Shapes

Panels and biometric frames use generous, precision-machined radii (`16px`–`24px`) for spatial cards, `12px` for inputs and interactive controls, and `9999px` pill geometry for status badges, pose chips, and orbital reticles.

```yaml
rounded:
  sm: 8px
  DEFAULT: 12px
  md: 16px
  lg: 20px
  xl: 24px
  full: 9999px
```

## Motion & Micro-interaction

Motion is crisp, optical, and telemetry-driven. Interactive hover and focus transitions snap within `120ms`, while biometric scan sweeps and orbital ring rotations glide continuously on GPU-composited `transform` and `opacity` properties.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-enter:
    duration: 240ms
    delay: 0ms
    timingFunction: cubic-bezier(0.16, 1, 0.3, 1)
  scan-sweep:
    duration: 2400ms
    delay: 0ms
    timingFunction: ease-in-out
```

## Voice & Content Strategy

Copy is **authoritative, transparent, and concise**. Biometric and proctoring states always pair color with an explicit icon and plain-English status label (e.g., `Identity Verified — 98.4% Match`, `Proctoring Lock Active`, `Flags: 1 / 4`). Action buttons use direct verb-noun phrasing (`Launch Face Verification`, `Begin Proctored Exam`, `Mark Session Cleared`). Timers, match scores, and event logs use `tabular-nums` and `HH:MM:SS` formatting.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Alert** → `@components/alert.html` — `alert-info`
- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`

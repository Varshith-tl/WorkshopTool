# Enterprise AI Workshop — Visual Design Brief

> Text-only visual specification. No mockups, no Figma. This is the source of truth for UI aesthetics.

## Aesthetic family

**Editorial Enterprise — the Tilicho design system**

Inspired by: the Tilicho Labs website — the application should read as a natural extension of it

## What we look like

Typography-led and flat. A monochrome ink/paper system with exactly **one** red accent moment per view. The words and the whitespace carry the design; there is no chrome to hide behind.

Voice is plain, declarative, technical, confident, calm. Enterprise-grade. Lead with what the thing does. Real measured numbers only — flag anything unverifiable. Say **economical**, never *cheap* or *cheapest*. We are builders, not consultants; we ship systems, not apps.

Banned words in UI copy: revolutionary, cutting-edge, synergy, unlock, supercharge, world-class.

Every page must be suitable for both interaction and projection without a separate slide deck. Per the PRD, the generated artifact is a **Workshop Experience** — never a "presentation", never "slides", in copy, code, types, or routes.

## What we don't look like (AI-slop fingerprints — avoid)

- Gradient backgrounds
- Glow / glassmorphism effects
- Centered hero text with a decorative subtitle
- Card grids where every card has a drop shadow
- Emoji in button labels or headings
- "Comfortable" padding that doesn't follow the spacing scale

## Fonts

- **Display / headings:** Space Grotesk 600, tracking -.02em at large sizes.
- **Body:** IBM Plex Sans 400–600, line-height ~1.6, measure <= 70ch, left-aligned.
- **Mono / labels / numbers:** IBM Plex Mono, UPPERCASE, tracking .04–.22em.

| Role | Size | Weight | Family |
|------|------|--------|--------|
| Display H1 | clamp(38px, 5.4vw, 66px) | 600 · -.02em | Space Grotesk |
| Section H2 | clamp(26px, 3.2vw, 40px) | 600 · max 20ch | Space Grotesk |
| Lede | clamp(15px, 1.5vw, 17px) | 400 · max 56ch | IBM Plex Sans |
| Body | 16px | 400 · lh 1.6–1.72 | IBM Plex Sans |
| Kicker / eyebrow | ~11px | 500 · UPPERCASE · .22em | IBM Plex Mono |
| Meta / tag | 11–12px | 400–500 · .04em | IBM Plex Mono |

## Palette

| Token | Value | Use |
|-------|-------|-----|
| Ink | `#0A0E16` | Primary dark background, dark sections |
| Ink 2 | `#0F141E` | Raised dark surfaces, cards |
| Ink 3 | `#161D29` | Hover / elevated dark surfaces |
| Ink line | `rgba(255,255,255,.09)` | Hairline dividers on dark |
| Paper | `#F2F3F1` | Primary light background, light sections |
| Paper 2 | `#FBFBFA` | Cards / raised surfaces on light |
| Paper line | `rgba(10,14,22,.10)` | Hairline dividers on light |
| **Signal** | `#E00917` | THE brand red. Accents, CTAs, hovers, the mark. **One per view.** |
| Signal deep | `#7E0A11` | Red on light backgrounds (eyebrows), pressed states |
| Telemetry | `#39B98A` | Live/status green **only**. Never decorative. |
| Text hi / lo / mute (dark) | `#EBEEF3` / `#8A96A6` / `#5E6A7A` | Headings / body / meta on dark |
| Text hi / lo / mute (light) | `#11161E` / `#525C69` / `#8A929C` | Headings / body / meta on light |

**Rule:** monochrome ink/paper system with ONE red accent per view. No gradients, glows, or shadows.

### Semantic tokens — what components actually use

The palette above is fixed. It is never referenced directly by a component. Instead, each half of it is bound to a **semantic token**, and `[data-theme]` on `<html>` decides which half is live.

| Semantic token | Light theme | Dark theme |
|---|---|---|
| `surface` | Paper `#F2F3F1` | Ink `#0A0E16` |
| `surface-2` | Paper 2 `#FBFBFA` | Ink 2 `#0F141E` |
| `surface-3` | `#FFFFFF` | Ink 3 `#161D29` |
| `line` | `rgba(10,14,22,.10)` | `rgba(255,255,255,.09)` |
| `line-strong` | `rgba(10,14,22,.22)` | `rgba(255,255,255,.22)` |
| `text-hi` / `text-lo` / `text-mute` | `#11161E` / `#525C69` / `#8A929C` | `#EBEEF3` / `#8A96A6` / `#5E6A7A` |
| `signal-ink` (red **as text**) | Signal deep `#7E0A11` | Signal `#E00917` |
| `scrim` (modal backdrop) | `rgba(10,14,22,.60)` | `rgba(0,0,0,.72)` |

`signal-ink` exists because `#E00917` on `#F2F3F1` does not clear 4.5:1. Red **as a fill** is always `signal`; red **as text** is always `signal-ink`.

**A component that writes `text-text-hi-light` or `bg-ink` has hardcoded a theme and is a bug.** Use the semantic token; it is correct in both.

## Composition rules

- Max-width **1180px**, side padding **28px**, section rhythm **116px** desktop / **78px** mobile.
- **Everything left-aligned.** Never centre body text. Never scatter the red — one accent moment per view.
- Hairline dividers (ink-line / paper-line) carry separation. No boxes, no heavy fills.
- Motifs, sparingly: oversized ghost numerals/words at ~4% opacity; a red left-accent wipe on hover; subtle scroll-reveal motion.
- Buttons: primary = solid red, secondary = ghost outline. Mono labels with arrow glyphs (→ ↗).
- An eyebrow must NOT echo the heading below it.
- Flat only. No gradients, drop shadows, glow, stock photography, or dashboard/feature-matrix chrome.
- Logo: red double-chevron TL mark + Space Grotesk 600 wordmark. White wordmark on dark, ink on light, mark stays red. Clearspace >= mark height. Never recolour, stretch, rotate, or add effects.

## Theme

**One theme for the whole product, chosen by the viewer.** Light and dark are both first-class; every surface — Edit, Stage, Participant, and the generated Workshop Experience inside its sandbox — renders in whichever one is active. There is no surface that is "the dark one".

- Stored under `tilicho-theme`; with no stored choice we follow `prefers-color-scheme`, and keep following it until the viewer overrides it.
- Applied by a **blocking inline script in `<head>`**. A React effect is too late — the page would paint the wrong theme first, on every load.
- The workshop document is on an opaque origin and cannot read our stylesheet, so the theme is pushed to it as a `SET_THEME` host-SDK message. **Generated documents must honour `[data-theme]` on `<html>`** and use `prefers-color-scheme` only as the pre-message default.
- The toggle is mounted globally but hidden on Stage and Participant mode: nobody changes theme mid-presentation, and a stray control on a projector is worse than an absent one.

Contrast is a floor, not a preference: body text clears **4.5:1** and large display text **3:1** in *both* themes. A colour that only passes in one of them is not done.

## Per-surface treatment

### Web — Edit Mode & admin (web/**)

Dense-but-airy authoring UI: hairline-divided panels, mono labels for every field and status, red reserved for the single primary action on screen (Save, Enable Workshop).

The edit surface sits beside a live preview. The preview renders the real Workshop Experience component tree, not an approximation — if the preview and Stage Mode can diverge, the preview is a lie.

Chat-driven editing: the transcript is IBM Plex Sans body, the AI's proposed diff is shown against the preview before it is applied. Nothing auto-saves; the facilitator commits.

### Web — Stage Mode & Participant Mode (web/**)

**Stage Mode** — renders in the active theme like everything else. One idea per view. Display H1 at the top of the clamp, generous negative space, section dividers carry a giant ghost numeral and a red tick. Red as an accent line or underline, never a red-filled view. Keyboard navigation (arrows, space, Esc) and a presenter-visible section index. Must read from the back of a room at 1920.

**Participant Mode** — same content, 390px-first. Single column, 28px padding, touch targets >= 44px. The pain-point capture screen comes before the Workshop Experience and is skippable. A floating red action button stays available to add further pain points once inside. Status uses Telemetry green only — live, submitted, connected.

All three modes render from one source of content. A component that only works in one mode is incomplete.

## Process gate

1. Enter Plan Mode before any visual work.
2. State: "I'm going to implement {screen}. The aesthetic goal is {brief}. The states are {list}."
3. Approve the state brief.
4. Implement.
5. Screenshot at 1440px + 390px. Compare against this brief.
6. Fix divergences in plain English, then re-screenshot.

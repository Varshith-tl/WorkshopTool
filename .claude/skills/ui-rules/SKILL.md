---
name: ui-rules
description: Use when building any UI for Enterprise AI Workshop. Covers design tokens, spacing scale, color palette, typography, and the 5-state rule. Always load alongside visual-direction and component-patterns.
---
# UI Rules — Enterprise AI Workshop

## Design tokens

```
Colors:
  Ink          #0A0E16   primary dark background
  Ink 2        #0F141E   raised dark surfaces, cards
  Ink 3        #161D29   hover / elevated dark surfaces
  Ink line     rgba(255,255,255,.09)   hairline dividers on dark
  Paper        #F2F3F1   primary light background
  Paper 2      #FBFBFA   cards / raised surfaces on light
  Paper line   rgba(10,14,22,.10)      hairline dividers on light
  Signal       #E00917   THE brand red. Accents, CTAs, hovers, the mark. ONE per view.
  Signal deep  #7E0A11   red on light backgrounds (eyebrows), pressed states
  Telemetry    #39B98A   live/status green ONLY. Never decorative.
  Text hi/lo/mute (dark)   #EBEEF3 / #8A96A6 / #5E6A7A
  Text hi/lo/mute (light)  #11161E / #525C69 / #8A929C

Typography:
  Display / headings  Space Grotesk 600, tracking -.02em at large sizes
  Body                IBM Plex Sans 400–600, line-height ~1.6, measure <= 70ch, left-aligned
  Mono / labels / numbers  IBM Plex Mono, UPPERCASE, tracking .04–.22em

  H1     clamp(38px, 5.4vw, 66px)  600 · -.02em   Space Grotesk
  H2     clamp(26px, 3.2vw, 40px)  600 · max 20ch  Space Grotesk
  Lede   clamp(15px, 1.5vw, 17px)  400 · max 56ch  IBM Plex Sans
  Body   16px                      400 · lh 1.6–1.72  IBM Plex Sans
  Kicker ~11px                     500 · UPPERCASE · .22em  IBM Plex Mono
  Meta   11–12px                   400–500 · .04em  IBM Plex Mono

Spacing scale:
  Content max-width  1180px
  Side padding       28px
  Section rhythm     116px desktop · 78px mobile
  Breakpoints        390 (participant phone) · 1024 · 1440 (edit) · 1920 (stage)
```

## The 5-state rule

Every list, table, or data-driven view must handle all five states — no exceptions:

1. **Loading** — skeleton rows or spinner.
2. **Empty (none)** — no data exists yet. Show CTA to create the first item.
3. **Empty (filtered)** — data exists but search/filter returned nothing. Show clear-filter affordance.
4. **Error** — fetch failed. Show retry + support copy.
5. **Success** — data loaded. Render the list.

## Layout principles

- Max-width 1180px, 28px side padding, 116px section rhythm (78px mobile). Alternate ink and paper sections.
- **Everything left-aligned.** Never centre body text. Generous negative space; hairline dividers carry separation, not boxes.
- Motifs, used sparingly: oversized ghost numerals/words at ~4% opacity; a red left-accent wipe on hover; subtle scroll-reveal.
- Buttons: primary = solid red, secondary = ghost outline. Mono labels with arrow glyphs (→ ↗).
- An eyebrow must NOT echo the heading below it.
- Every page must read at 1440 (Edit), projected at 1920 (Stage), and on a phone at 390 (Participant). Design all three, not one.

## NEVER (AI-slop fingerprints to avoid)

- Gradient backgrounds or glow effects.
- Centered hero text with a decorative subtitle.
- Card grids with drop shadows on every card.
- Emoji in button labels.
- Padding that looks "comfortable" — use the spacing scale.

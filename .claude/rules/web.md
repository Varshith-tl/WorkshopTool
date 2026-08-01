---
paths:
  - "web/**/*.{ts,tsx,css}"
---

# Web (web/**) rules (web/**/*.{ts,tsx,css})

- **Tilicho tokens only.** No raw hex, no arbitrary Tailwind colour values. Every colour, type size, and spacing step comes from the tokens in `docs/DESIGN.md`. One red (`#E00917`) accent moment per view; `#39B98A` is status-only and never decorative. Flat — no gradients, drop shadows, or glow.
- **Never hand-edit generated API types.** `web/src/lib/api/types.gen.ts` is produced by `npm run gen:api` from the backend OpenAPI schema. If a type is wrong, fix the Pydantic model in `api/` and regenerate.
- **Three modes, one source of content.** Every workshop surface must render correctly in Edit, Stage, and Participant mode. A component that only works in one mode is incomplete. Stage mode is full-screen and keyboard-navigable; Participant mode is responsive down to 390px.
- **Server state via TanStack Query, forms via react-hook-form + Zod.** No `useEffect` fetching, no ad-hoc fetch in components. Client state (mode, section nav, full-screen) goes in Zustand, not in React Context chains.
- **Call it a Workshop Experience, never a "presentation" or "slides"** — in code, types, routes, and user-facing copy. The website *is* the workshop.
- Detailed conventions: load the `ui-rules` skill.

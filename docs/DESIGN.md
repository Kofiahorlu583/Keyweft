# Keyweft Design System

## Principles

1. **Evidence over decoration.** A colour, chart or icon only appears when it
   carries information. Severity is the only thing that gets saturated
   colour.
2. **Density with air.** A 13px base UI size, 32px rows, and 4px spacing
   steps. Tables are the primary surface, not cards.
3. **Monospace means machine.** Variable names, paths, line numbers and code
   always use the mono face. Prose never does.
4. **One accent.** Weft mint marks the primary action and the "healthy" state.
   Nothing else is mint.

## Identity — the weft mark

A 3×3 lattice: three horizontal threads (configuration files) crossed by
three vertical threads (variables). Where a variable is present in a file,
the threads cross *over* (drawn solid). One crossing is drawn broken. That
broken crossing is the drift Keyweft finds. The mark is in
`frontend/src/components/Logo.tsx` and `frontend/public/favicon.svg`.
The lattice also appears in:

- the sidebar mark,
- the loading indicator (threads weave in sequence),
- empty states (a faint lattice with one thread highlighted),
- the background of the landing hero (a static 1px grid, no gradient).

## Colour tokens (dark / light)

| Token | Dark | Light | Use |
|---|---|---|---|
| `--bg` | `#0b0c0e` | `#f7f7f5` | App background |
| `--bg-sidebar` | `#0e0f12` | `#efefec` | Sidebar |
| `--surface` | `#131418` | `#ffffff` | Panels, tables |
| `--surface-2` | `#1a1c21` | `#f3f3f0` | Hover, inset, code |
| `--border` | `#24262c` | `#e2e2dd` | 1px dividers |
| `--border-strong` | `#33363e` | `#cfcfc8` | Inputs, focus ring base |
| `--text` | `#e7e8ea` | `#16171a` | Primary text |
| `--text-2` | `#9a9ca3` | `#5c5f66` | Secondary text |
| `--text-3` | `#6b6e76` | `#8a8d94` | Meta, placeholders |
| `--accent` | `#3ee6a8` | `#0f9d6c` | Weft mint: primary action, healthy |
| `--critical` | `#f0565a` | `#d23c40` | Critical |
| `--high` | `#f08a4b` | `#c9611f` | High |
| `--medium` | `#d9b44a` | `#a07d10` | Medium (muted amber) |
| `--low` | `#6aa1f0` | `#2f6fd0` | Low (restrained blue) |
| `--info` | `#8b8e96` | `#6b6e76` | Informational |

Severity colours are used for a 6px dot, a 2px left rule on rows, and text in
badges. They are never used as fills larger than a badge.

## Typography

- UI: **Inter Variable** (bundled locally through `@fontsource`; no font
  CDN, so no third-party request).
- Mono: **JetBrains Mono Variable**.
- Scale: 11 (meta, caps-tracked labels) · 12 · 13 (base) · 14 · 16 · 20 ·
  28 · 44 (landing hero only).
- Weights: 400, 500, 600. No bold-700 in the app.

## Components

The button (primary / secondary / ghost / danger), badge, severity dot,
input, select, segmented control, dialog, toast, dropdown menu, tooltip,
tabs, data table, code view with line numbers and highlighted lines, empty
state, and weave loader are all in `frontend/src/components/ui.tsx`. Radii:
6px on controls, 8px on panels. Shadows only on overlays.

## Motion

120–180ms ease-out on hover and focus, and on dialog enter. No motion on
data. `prefers-reduced-motion` turns off the loader's weave animation.

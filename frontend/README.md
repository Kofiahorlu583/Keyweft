# Keyweft web app

The React + TypeScript interface for Keyweft, built with Vite and Tailwind CSS v4. It talks
only to the local Keyweft API; see the [main README](../README.md) to install and start it.

| Command | What it does |
| --- | --- |
| `npm ci` | Install dependencies |
| `npm run dev` | Dev server on `127.0.0.1:5173`, proxying `/api` to port 8765 (`KEYWEFT_API_PORT` changes it) |
| `npm run build` | Type-check and build into `dist/` |
| `npm run lint` | Lint with Oxlint |
| `npm run test:e2e` | Playwright end-to-end tests; they start their own servers |

- `src/pages/`: one file per screen
- `src/components/`: app shell, charts, code viewer and shared UI
- `src/lib/`: API client, app state, formatting and the install snippets
- `e2e/`: Playwright tests

Design rules are in [docs/DESIGN.md](../docs/DESIGN.md).

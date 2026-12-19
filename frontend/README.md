# DupLens Frontend

React 18 + Vite + TypeScript + Tailwind CSS + Recharts interface for DupLens.

## Setup & Run

```bash
npm install
npm run dev
```

The dev server runs at `http://localhost:5173`.

## Build & Lint

```bash
npm run build
npm run lint
```

## Environment Variables

Copy `.env.example` to `.env` if you need to override the backend URL:

- `VITE_API_URL` (default: `http://localhost:8000`)

Never place `GROQ_API_KEY` or any secret in frontend environment files (`VITE_*` variables are bundled into browser JavaScript).

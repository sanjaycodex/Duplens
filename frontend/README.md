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

If you need to override the backend URL, create a `.env` file in the frontend directory:

- `VITE_API_URL` (default: `http://localhost:8000`)

Never place `GROQ_API_KEY` or any secret in frontend environment files (`VITE_*` variables are bundled into browser JavaScript).

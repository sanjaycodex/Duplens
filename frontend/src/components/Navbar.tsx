import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import { api, type HealthResponse } from "../api/client";
import { useTheme } from "../context/ThemeContext";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard" },
  { to: "/upload", label: "Upload" },
  { to: "/clusters", label: "Clusters" },
  { to: "/evaluation", label: "Evaluation" },
];

export function Navbar() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [offline, setOffline] = useState(false);
  const { theme, toggleTheme } = useTheme();

  useEffect(() => {
    let active = true;
    const check = async () => {
      try {
        const res = await api.getHealth();
        if (active) {
          setHealth(res);
          setOffline(false);
        }
      } catch {
        if (active) setOffline(true);
      }
    };
    void check();
    const timer = window.setInterval(check, 15000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-surface/95 backdrop-blur-md transition-colors duration-200">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-5">
          <NavLink to="/" className="flex items-center gap-2.5 text-ink">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-white shadow-sm">
              <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.2}>
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M21 21l-4.35-4.35M10.5 18a7.5 7.5 0 100-15 7.5 7.5 0 000 15z"
                />
              </svg>
            </span>
            <div className="leading-tight">
              <span className="text-base font-semibold tracking-tight text-ink">DupLens</span>
              <span className="ml-2 hidden rounded border border-border bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-muted sm:inline">
                FOR05
              </span>
            </div>
          </NavLink>

          <nav aria-label="Main navigation" className="flex items-center gap-1 rounded-lg border border-border bg-canvas p-1">
            {NAV_ITEMS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  `rounded-md px-3 py-1.5 text-xs font-medium transition-colors sm:text-sm ${
                    isActive
                      ? "bg-accent text-white shadow-sm"
                      : "text-muted hover:bg-surface-elevated hover:text-ink"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            className="flex h-8 items-center gap-1.5 rounded-lg border border-border bg-canvas px-2.5 text-xs font-medium text-ink transition hover:border-slate-400 dark:hover:border-slate-500"
          >
            {theme === "dark" ? (
              <>
                <svg className="h-3.5 w-3.5 text-amber-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364-6.364l-.707.707M6.343 17.657l-.707.707m12.728 0l-.707-.707M6.343 6.343l-.707-.707M16 12a4 4 0 11-8 0 4 4 0 018 0z"
                  />
                </svg>
                <span className="hidden sm:inline">Light</span>
              </>
            ) : (
              <>
                <svg className="h-3.5 w-3.5 text-indigo-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z"
                  />
                </svg>
                <span className="hidden sm:inline">Dark</span>
              </>
            )}
          </button>

          <div className="flex items-center gap-2 rounded-lg border border-border bg-canvas px-3 py-1.5 text-xs">
            <span
              className={`h-2 w-2 rounded-full ${
                offline ? "bg-rose-500" : health ? "bg-emerald-500" : "bg-amber-500"
              }`}
              aria-hidden="true"
            />
            <span className="font-medium text-ink">
              {offline
                ? "API Offline"
                : health
                  ? `API Online · ${health.stored_images} images`
                  : "Checking API…"}
            </span>
          </div>
        </div>
      </div>

      {offline ? (
        <div
          role="alert"
          className="border-t border-rose-500/30 bg-rose-500/10 px-4 py-1.5 text-center text-xs text-rose-700 dark:text-rose-200"
        >
          Backend API is unreachable. Start the FastAPI server on port 8000 and refresh to reconnect.
        </div>
      ) : null}
    </header>
  );
}

import type { ReactNode } from "react";

export type BadgeVariant =
  | "exact"
  | "near"
  | "mixed"
  | "warning"
  | "groq"
  | "template"
  | "success"
  | "danger"
  | "neutral";

interface BadgeProps {
  variant?: BadgeVariant;
  children: ReactNode;
  className?: string;
  title?: string;
}

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  exact: "bg-emerald-500/15 text-emerald-700 border-emerald-500/30 dark:text-emerald-300",
  near: "bg-indigo-500/15 text-indigo-700 border-indigo-500/30 dark:text-indigo-300",
  mixed: "bg-sky-500/15 text-sky-700 border-sky-500/30 dark:text-sky-300",
  warning: "bg-amber-500/15 text-amber-800 border-amber-500/35 dark:text-amber-300",
  groq: "bg-violet-500/15 text-violet-700 border-violet-500/30 dark:text-violet-300",
  template: "bg-slate-500/15 text-slate-700 border-slate-400/40 dark:text-slate-300 dark:border-slate-600/50",
  success: "bg-emerald-500/15 text-emerald-700 border-emerald-500/30 dark:text-emerald-300",
  danger: "bg-rose-500/15 text-rose-700 border-rose-500/30 dark:text-rose-300",
  neutral: "bg-surface-elevated text-muted border-border",
};

export function Badge({ variant = "neutral", children, className = "", title }: BadgeProps) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-medium tracking-wide ${VARIANT_CLASSES[variant]} ${className}`}
    >
      {children}
    </span>
  );
}

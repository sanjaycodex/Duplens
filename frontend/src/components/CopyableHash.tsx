import { useState } from "react";

interface CopyableHashProps {
  value: string | null;
  prefixLength?: number;
  label?: string;
}

export function CopyableHash({ value, prefixLength = 12, label }: CopyableHashProps) {
  const [copied, setCopied] = useState(false);

  if (!value) {
    return <span className="font-mono text-xs text-muted">—</span>;
  }

  const display = value.length > prefixLength ? `${value.slice(0, prefixLength)}…` : value;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard API may be unavailable in insecure contexts.
    }
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      title={label ? `${label}: ${value} (click to copy)` : `${value} (click to copy)`}
      className={`group inline-flex items-center gap-2 rounded-lg border px-2.5 py-1 font-mono text-xs transition-all duration-150 ${
        copied
          ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
          : "border-border bg-canvas text-ink hover:border-accent/60"
      }`}
    >
      <span>{display}</span>
      <span
        className={`text-[10px] font-sans font-medium ${
          copied ? "text-emerald-700 dark:text-emerald-300" : "text-muted group-hover:text-accent"
        }`}
      >
        {copied ? "Copied ✓" : "Copy"}
      </span>
    </button>
  );
}

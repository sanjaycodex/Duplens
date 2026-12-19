interface ScoreBarProps {
  score: number;
  label?: string;
  exactMatch?: boolean;
}

export function ScoreBar({ score, label, exactMatch }: ScoreBarProps) {
  const maxVal = exactMatch === false ? 99 : 100;
  const clamped = Math.max(0, Math.min(maxVal, score));
  const barColor =
    clamped >= 95
      ? "bg-emerald-500"
      : clamped >= 80
        ? "bg-accent"
        : clamped >= 60
          ? "bg-amber-500"
          : "bg-rose-500";

  return (
    <div className="flex items-center gap-2.5">
      <div
        className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-elevated"
        role="progressbar"
        aria-valuenow={Math.round(clamped)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={label ?? "Similarity score"}
      >
        <div
          className={`h-full rounded-full transition-all duration-300 ease-out ${barColor}`}
          style={{ width: `${clamped}%` }}
        />
      </div>
      <span className="w-12 text-right font-mono text-xs font-medium text-ink">
        {clamped.toFixed(1)}%
      </span>
    </div>
  );
}

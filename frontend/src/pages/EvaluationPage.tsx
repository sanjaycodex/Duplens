import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, type EvaluationResponse } from "../api/client";
import { Badge } from "../components/Badge";
import { Skeleton } from "../components/Skeleton";
import { useTheme } from "../context/ThemeContext";

export function EvaluationPage() {
  const [data, setData] = useState<EvaluationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const { theme } = useTheme();

  const isDark = theme === "dark";
  const gridColor = isDark ? "#232a3b" : "#e2e8f0";
  const axisColor = isDark ? "#94a3b8" : "#64748b";
  const tooltipStyle = {
    backgroundColor: isDark ? "#121620" : "#ffffff",
    borderColor: isDark ? "#232a3b" : "#cbd5e1",
    borderRadius: "8px",
    color: isDark ? "#f1f5f9" : "#0f172a",
  };

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        setLoading(true);
        const res = await api.getEvaluation();
        if (active) {
          setData(res);
          setError(null);
        }
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load evaluation report.");
        }
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, []);

  const editTypeChartData = useMemo(() => {
    if (!data) return [];
    return Object.entries(data.per_edit_type).map(([edit, stats]) => ({
      edit,
      rate: Number((stats.detection_rate * 100).toFixed(1)),
      detected: stats.detected,
      total: stats.total,
    }));
  }, [data]);

  const baselineComparisonData = useMemo(() => {
    if (!data) return [];
    return [
      {
        metric: "Precision",
        sha256: Number((data.baseline_sha256.precision * 100).toFixed(1)),
        duplens: Number((data.overall.precision * 100).toFixed(1)),
      },
      {
        metric: "Recall",
        sha256: Number((data.baseline_sha256.recall * 100).toFixed(1)),
        duplens: Number((data.overall.recall * 100).toFixed(1)),
      },
      {
        metric: "F1 Score",
        sha256: Number((data.baseline_sha256.f1 * 100).toFixed(1)),
        duplens: Number((data.overall.f1 * 100).toFixed(1)),
      },
    ];
  }, [data]);

  const sweepChartData = useMemo(() => {
    if (!data) return [];
    return data.threshold_sweep.map((pt) => ({
      threshold: pt.threshold,
      precision: Number((pt.precision * 100).toFixed(1)),
      recall: Number((pt.recall * 100).toFixed(1)),
      f1: Number((pt.f1 * 100).toFixed(1)),
    }));
  }, [data]);

  const weakEdits = useMemo(() => {
    if (!data) return [];
    return Object.entries(data.per_edit_type)
      .filter(([, stats]) => stats.detection_rate < 0.9)
      .sort((a, b) => a[1].detection_rate - b[1].detection_rate);
  }, [data]);

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-10 w-72" />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
        <Skeleton className="h-80" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div
        role="alert"
        className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-700 dark:text-rose-200"
      >
        <span>{error ?? "Evaluation data unavailable."}</span>
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="rounded border border-rose-500/40 px-3 py-1 text-xs font-medium hover:bg-rose-500/20"
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="animate-slide-up space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-border pb-5">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink sm:text-2xl">
            Benchmark Evaluation
          </h1>
          <p className="mt-1 text-sm text-muted">
            Pair-level evaluation on <span className="font-mono text-ink">{data.dataset.total_files}</span>{" "}
            synthetic files ({data.dataset.base_images} base, {data.dataset.variants} variants,{" "}
            {data.dataset.decoys} decoys) at threshold{" "}
            <span className="font-mono text-ink">{data.default_threshold}</span>.
          </p>
        </div>
        <Badge variant="neutral">
          pHash {data.weights.phash} / dHash {data.weights.dhash}
        </Badge>
      </div>

      {/* KPI cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="glass-card p-5">
          <div className="text-xs font-medium uppercase tracking-wider text-muted">Precision</div>
          <div className="mt-2 font-mono text-3xl font-semibold text-ink">
            {(data.overall.precision * 100).toFixed(1)}%
          </div>
          <div className="mt-1 font-mono text-xs text-muted">TP {data.overall.tp}</div>
        </div>
        <div className="glass-card border-accent/40 p-5">
          <div className="text-xs font-medium uppercase tracking-wider text-muted">Recall</div>
          <div className="mt-2 font-mono text-3xl font-semibold text-accent">
            {(data.overall.recall * 100).toFixed(1)}%
          </div>
          <div className="mt-1 font-mono text-xs text-muted">
            vs {(data.baseline_sha256.recall * 100).toFixed(1)}% SHA-256 only
          </div>
        </div>
        <div className="glass-card p-5">
          <div className="text-xs font-medium uppercase tracking-wider text-muted">F1 Score</div>
          <div className="mt-2 font-mono text-3xl font-semibold text-ink">
            {(data.overall.f1 * 100).toFixed(1)}%
          </div>
          <div className="mt-1 font-mono text-xs text-muted">
            {data.overall.clusters_found ?? "—"} clusters formed
          </div>
        </div>
        <div className="glass-card p-5">
          <div className="text-xs font-medium uppercase tracking-wider text-muted">False Positives</div>
          <div className="mt-2 font-mono text-3xl font-semibold text-ink">
            {data.overall.false_positives}
          </div>
          <div className="mt-1 font-mono text-xs text-muted">
            Decoy FPs: {data.overall.decoy_false_positives ?? 0}
          </div>
        </div>
      </div>

      {/* Charts row */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="glass-card p-5">
          <h2 className="text-sm font-semibold text-ink">Detection Rate by Edit Type</h2>
          <p className="mt-0.5 text-xs text-muted">
            Percentage of transformed variants clustered with their base image.
          </p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={editTypeChartData} margin={{ top: 8, right: 16, left: 0, bottom: 48 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis
                  dataKey="edit"
                  angle={-35}
                  textAnchor="end"
                  interval={0}
                  tick={{ fill: axisColor, fontSize: 11 }}
                />
                <YAxis domain={[0, 100]} tick={{ fill: axisColor, fontSize: 11 }} unit="%" />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="rate" name="Detection Rate (%)" fill="#4f6ef7" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="glass-card p-5">
          <h2 className="text-sm font-semibold text-ink">SHA-256 Baseline vs. Perceptual Hashing</h2>
          <p className="mt-0.5 text-xs text-muted">
            Side-by-side comparison showing recall gained from pHash + dHash.
          </p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={baselineComparisonData} margin={{ top: 8, right: 16, left: 0, bottom: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="metric" tick={{ fill: axisColor, fontSize: 12 }} />
                <YAxis domain={[0, 100]} tick={{ fill: axisColor, fontSize: 11 }} unit="%" />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="sha256" name="SHA-256 Only (%)" fill="#64748b" radius={[4, 4, 0, 0]} />
                <Bar dataKey="duplens" name="DupLens pHash+dHash (%)" fill="#4f6ef7" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* Threshold sweep line chart */}
      <section className="glass-card p-5">
        <h2 className="text-sm font-semibold text-ink">Precision & Recall vs. Threshold</h2>
        <p className="mt-0.5 text-xs text-muted">
          Dashed vertical line marks the current default threshold ({data.default_threshold}).
        </p>
        <div className="mt-4 h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={sweepChartData} margin={{ top: 10, right: 24, left: 0, bottom: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
              <XAxis
                dataKey="threshold"
                type="number"
                domain={["dataMin", "dataMax"]}
                tick={{ fill: axisColor, fontSize: 11 }}
              />
              <YAxis domain={[0, 100]} tick={{ fill: axisColor, fontSize: 11 }} unit="%" />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <ReferenceLine
                x={data.default_threshold}
                stroke="#f59e0b"
                strokeDasharray="4 4"
                label={{ value: `Default (${data.default_threshold})`, fill: "#f59e0b", fontSize: 11 }}
              />
              <Line type="monotone" dataKey="precision" name="Precision (%)" stroke="#10b981" strokeWidth={2} dot />
              <Line type="monotone" dataKey="recall" name="Recall (%)" stroke="#4f6ef7" strokeWidth={2} dot />
              <Line type="monotone" dataKey="f1" name="F1 (%)" stroke="#f59e0b" strokeWidth={2} dot />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>

      {/* Known limitations */}
      <section className="rounded-xl border border-amber-500/35 bg-amber-500/10 p-5">
        <h2 className="text-sm font-semibold text-amber-800 dark:text-amber-200">
          Known Limitations (Observed in Benchmark)
        </h2>
        <ul className="mt-2.5 list-disc space-y-1.5 pl-5 text-sm text-ink/90">
          {weakEdits.length > 0 ? (
            weakEdits.map(([edit, stats]) => (
              <li key={edit}>
                <span className="font-mono font-semibold text-amber-800 dark:text-amber-200">{edit}</span> achieved{" "}
                <span className="font-mono font-semibold">
                  {(stats.detection_rate * 100).toFixed(1)}%
                </span>{" "}
                detection ({stats.detected}/{stats.total} pairs) at threshold {data.default_threshold}.
              </li>
            ))
          ) : (
            <li>All evaluated edit types exceeded 90% detection at threshold {data.default_threshold}.</li>
          )}
          {data.overall.false_positives > 0 ? (
            <li>
              At threshold {data.default_threshold},{" "}
              <span className="font-mono font-semibold">{data.overall.false_positives}</span> false-positive
              pairs occurred ({data.overall.decoy_false_positives ?? 0} involving decoys), indicating
              some unrelated base groups merged via transitive edges.
            </li>
          ) : (
            <li>Zero false-positive pairs observed at threshold {data.default_threshold}.</li>
          )}
          <li>
            Missed positive pairs (false negatives):{" "}
            <span className="font-mono font-semibold">{data.overall.fn}</span> of{" "}
            {data.dataset.positive_pairs}.
          </li>
        </ul>
      </section>
    </div>
  );
}

import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  api,
  resolveImageUrl,
  type ClustersResponse,
  type EvaluationResponse,
  type HealthResponse,
  type ImageRecord,
} from "../api/client";
import { Badge } from "../components/Badge";
import { Skeleton } from "../components/Skeleton";

export function DashboardPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [clusters, setClusters] = useState<ClustersResponse | null>(null);
  const [evaluation, setEvaluation] = useState<EvaluationResponse | null>(null);
  const [images, setImages] = useState<ImageRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingDemo, setLoadingDemo] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [h, c, ev, imgs] = await Promise.all([
        api.getHealth(),
        api.getClusters(12),
        api.getEvaluation(),
        api.listImages(),
      ]);
      setHealth(h);
      setClusters(c);
      setEvaluation(ev);
      setImages(imgs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard overview.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const handleLoadDemo = async () => {
    setLoadingDemo(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.loadDemo();
      setMessage(
        `Demo corpus ready: ${res.loaded} added, ${res.skipped_existing} already stored (${res.total_stored} total).`
      );
      await loadDashboard();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load demo dataset.");
    } finally {
      setLoadingDemo(false);
    }
  };

  const exactClusters = clusters?.clusters.filter((c) => c.cluster_type === "exact").length ?? 0;
  const nearClusters =
    clusters?.clusters.filter((c) => c.cluster_type !== "exact").length ?? 0;
  const groupedFiles = clusters?.clusters.reduce((sum, c) => sum + c.size, 0) ?? 0;

  return (
    <div className="animate-slide-up space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-border pb-5">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink sm:text-2xl">
            Forensic Evidence Dashboard
          </h1>
          <p className="mt-1 text-sm text-muted">
            Overview of ingested evidence, duplicate clusters, and perceptual hashing benchmark metrics.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={handleLoadDemo}
            disabled={loadingDemo}
            className={
              !loading && (health?.stored_images ?? 0) === 0
                ? "btn-primary text-xs ring-2 ring-accent/40 ring-offset-2 ring-offset-canvas"
                : "btn-secondary text-xs"
            }
          >
            {loadingDemo ? "Loading demo…" : "Load demo dataset"}
          </button>
          <Link
            to="/upload"
            className={
              !loading && (health?.stored_images ?? 0) === 0
                ? "btn-secondary text-xs"
                : "btn-primary text-xs"
            }
          >
            Upload Evidence
          </Link>
        </div>
      </div>

      {error ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-700 dark:text-rose-200"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={() => void loadDashboard()}
            className="rounded border border-rose-500/40 px-3 py-1 text-xs font-medium hover:bg-rose-500/20"
          >
            Retry
          </button>
        </div>
      ) : null}

      {message ? (
        <div
          role="status"
          className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-700 dark:text-emerald-200"
        >
          {message}
        </div>
      ) : null}

      {!loading && !error && (health?.stored_images ?? 0) === 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-accent/50 bg-accent/10 px-5 py-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <Badge variant="near">Quick Start for Judges</Badge>
              <span className="text-sm font-semibold text-ink">
                No images loaded in this hosted instance yet
              </span>
            </div>
            <p className="text-xs text-muted">
              Click <strong>Load demo dataset</strong> to populate 500 synthetic evidence images (40 base, 440 variants, 20 decoys) and explore clusters immediately.
            </p>
          </div>
          <button
            type="button"
            onClick={handleLoadDemo}
            disabled={loadingDemo}
            className="btn-primary shrink-0 text-xs"
          >
            {loadingDemo ? "Loading 500 images…" : "Load demo dataset (500 images)"}
          </button>
        </div>
      ) : null}

      {/* KPI Strip */}
      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="glass-card p-5">
            <div className="text-xs font-medium uppercase tracking-wider text-muted">
              Stored Evidence
            </div>
            <div className="mt-2 font-mono text-3xl font-semibold text-ink">
              {health?.stored_images ?? 0}
            </div>
            <div className="mt-1 text-xs text-muted">
              {groupedFiles} files grouped in clusters
            </div>
          </div>

          <div className="glass-card p-5">
            <div className="text-xs font-medium uppercase tracking-wider text-muted">
              Active Clusters
            </div>
            <div className="mt-2 font-mono text-3xl font-semibold text-ink">
              {clusters?.total_clusters ?? 0}
            </div>
            <div className="mt-1 text-xs text-muted">
              {exactClusters} exact · {nearClusters} near-duplicate
            </div>
          </div>

          <div className="glass-card border-accent/40 p-5">
            <div className="text-xs font-medium uppercase tracking-wider text-muted">
              Benchmark Recall
            </div>
            <div className="mt-2 font-mono text-3xl font-semibold text-accent">
              {evaluation ? `${(evaluation.overall.recall * 100).toFixed(1)}%` : "—"}
            </div>
            <div className="mt-1 text-xs text-muted">
              vs {evaluation ? `${(evaluation.baseline_sha256.recall * 100).toFixed(1)}%` : "—"} SHA-256 only
            </div>
          </div>

          <div className="glass-card p-5">
            <div className="text-xs font-medium uppercase tracking-wider text-muted">
              Benchmark Precision
            </div>
            <div className="mt-2 font-mono text-3xl font-semibold text-ink">
              {evaluation ? `${(evaluation.overall.precision * 100).toFixed(1)}%` : "—"}
            </div>
            <div className="mt-1 text-xs text-muted">
              Decoy FPs: {evaluation?.overall.decoy_false_positives ?? 0}
            </div>
          </div>
        </div>
      )}

      {/* Workspace Workflow Cards */}
      <div className="grid gap-5 lg:grid-cols-3">
        <Link
          to="/upload"
          className="glass-card group flex flex-col justify-between p-5 transition-all hover:-translate-y-0.5 hover:border-accent/60"
        >
          <div>
            <div className="flex items-center justify-between">
              <Badge variant="neutral">Step 1</Badge>
              <span className="text-xs font-medium text-accent group-hover:underline">
                Open Upload →
              </span>
            </div>
            <h2 className="mt-3 text-base font-semibold text-ink">Ingest & Hash Evidence</h2>
            <p className="mt-1.5 text-sm text-muted">
              Upload new image files or load the 500-image synthetic corpus to compute SHA-256, pHash, and dHash.
            </p>
          </div>
        </Link>

        <Link
          to="/clusters"
          className="glass-card group flex flex-col justify-between p-5 transition-all hover:-translate-y-0.5 hover:border-accent/60"
        >
          <div>
            <div className="flex items-center justify-between">
              <Badge variant="near">Step 2</Badge>
              <span className="text-xs font-medium text-accent group-hover:underline">
                Inspect Clusters →
              </span>
            </div>
            <h2 className="mt-3 text-base font-semibold text-ink">Triage Duplicate Clusters</h2>
            <p className="mt-1.5 text-sm text-muted">
              Tune the Hamming distance threshold, compare pairs side-by-side, and generate AI investigator notes.
            </p>
          </div>
        </Link>

        <Link
          to="/evaluation"
          className="glass-card group flex flex-col justify-between p-5 transition-all hover:-translate-y-0.5 hover:border-accent/60"
        >
          <div>
            <div className="flex items-center justify-between">
              <Badge variant="exact">Step 3</Badge>
              <span className="text-xs font-medium text-accent group-hover:underline">
                View Benchmark →
              </span>
            </div>
            <h2 className="mt-3 text-base font-semibold text-ink">Review Benchmark Metrics</h2>
            <p className="mt-1.5 text-sm text-muted">
              Explore per-edit-type detection rates, precision/recall curves, and known perceptual hash limitations.
            </p>
          </div>
        </Link>
      </div>

      {/* Recent Evidence Preview */}
      <section className="glass-card p-5">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-ink">Recent Evidence Preview</h2>
            <p className="text-xs text-muted">
              Latest files stored in the forensic workspace
            </p>
          </div>
          <Link to="/upload" className="text-xs font-medium text-accent hover:underline">
            View all ({images.length})
          </Link>
        </div>

        {loading ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
            <Skeleton className="h-28" />
            <Skeleton className="h-28" />
            <Skeleton className="h-28" />
            <Skeleton className="h-28" />
            <Skeleton className="h-28" />
            <Skeleton className="h-28" />
          </div>
        ) : images.length === 0 ? (
          <div className="rounded-lg border border-dashed border-border bg-canvas px-4 py-8 text-center text-sm text-muted">
            No evidence files stored yet. Click <strong>Load demo dataset</strong> or{" "}
            <strong>Upload Evidence</strong> to begin.
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
            {images.slice(0, 6).map((img) => {
              const src = resolveImageUrl(img.url);
              return (
                <div
                  key={img.filename}
                  className="overflow-hidden rounded-lg border border-border bg-canvas"
                >
                  <div className="aspect-[4/3] bg-surface-elevated">
                    {src && !img.error ? (
                      <img
                        src={src}
                        alt={`Evidence preview ${img.filename}`}
                        loading="lazy"
                        className="h-full w-full object-cover"
                      />
                    ) : null}
                  </div>
                  <div className="truncate px-2.5 py-1.5 text-[11px] font-medium text-ink" title={img.filename}>
                    {img.filename}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}

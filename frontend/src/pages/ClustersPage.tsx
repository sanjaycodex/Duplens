import { useCallback, useEffect, useMemo, useState, type CSSProperties } from "react";
import { Link } from "react-router-dom";
import {
  api,
  resolveImageUrl,
  type ClusterResponseItem,
  type ExplainResponse,
  type ImageRecord,
  type PairResponse,
} from "../api/client";
import { Badge } from "../components/Badge";
import { CopyableHash } from "../components/CopyableHash";
import { EmptyState } from "../components/EmptyState";
import { ImageCard } from "../components/ImageCard";
import { Modal } from "../components/Modal";
import { ScoreBar } from "../components/ScoreBar";
import { Skeleton } from "../components/Skeleton";

type ClusterFilter = "all" | "exact" | "mixed" | "near-duplicate";
type SortMode = "size" | "score";

function clusterBadgeVariant(clusterType: string): "exact" | "mixed" | "near" {
  if (clusterType === "exact") return "exact";
  if (clusterType === "mixed") return "mixed";
  return "near";
}

function clusterBadgeLabel(clusterType: string): string {
  if (clusterType === "exact") return "Exact";
  if (clusterType === "mixed") return "Mixed";
  return "Near-duplicate";
}

function avgClusterScore(cluster: ClusterResponseItem): number {
  if (cluster.pairwise_scores.length === 0) return 0;
  const total = cluster.pairwise_scores.reduce((acc, p) => acc + p.similarity_score, 0);
  return total / cluster.pairwise_scores.length;
}

function downloadClustersCsv(clusters: ClusterResponseItem[], threshold: number) {
  const headers = ["cluster_id", "cluster_type", "size", "avg_similarity", "threshold", "members"];
  const rows = clusters.map((c) => [
    String(c.cluster_id),
    c.cluster_type,
    String(c.size),
    avgClusterScore(c).toFixed(2),
    String(threshold),
    `"${c.members.join("; ").replace(/"/g, '""')}"`,
  ]);
  const csv = [headers.join(","), ...rows.map((r) => r.join(","))].join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `duplens_clusters_t${threshold}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

export function ClustersPage() {
  const [thresholdInput, setThresholdInput] = useState(10);
  const [debouncedThreshold, setDebouncedThreshold] = useState(10);
  const [clusters, setClusters] = useState<ClusterResponseItem[]>([]);
  const [totalImages, setTotalImages] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [filterType, setFilterType] = useState<ClusterFilter>("all");
  const [sortBy, setSortBy] = useState<SortMode>("size");
  const [selectedClusterId, setSelectedClusterId] = useState<number | null>(null);

  const [clusterExplain, setClusterExplain] = useState<ExplainResponse | null>(null);
  const [loadingClusterExplain, setLoadingClusterExplain] = useState(false);
  const [clusterExplainError, setClusterExplainError] = useState<string | null>(null);

  const [selectedMembers, setSelectedMembers] = useState<string[]>([]);
  const [pairModalOpen, setPairModalOpen] = useState(false);
  const [pairData, setPairData] = useState<PairResponse | null>(null);
  const [pairRecords, setPairRecords] = useState<[ImageRecord | null, ImageRecord | null]>([null, null]);
  const [loadingPair, setLoadingPair] = useState(false);
  const [pairExplain, setPairExplain] = useState<ExplainResponse | null>(null);
  const [loadingPairExplain, setLoadingPairExplain] = useState(false);
  const [pairError, setPairError] = useState<string | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedThreshold(thresholdInput);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [thresholdInput]);

  const fetchClusters = useCallback(async (t: number) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getClusters(t);
      setClusters(res.clusters);
      setTotalImages(res.total_images);
      setSelectedClusterId((prev) =>
        prev && res.clusters.some((c) => c.cluster_id === prev)
          ? prev
          : res.clusters[0]?.cluster_id ?? null
      );
      setClusterExplain(null);
      setClusterExplainError(null);
      setSelectedMembers([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load clusters.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchClusters(debouncedThreshold);
  }, [debouncedThreshold, fetchClusters]);

  const filteredClusters = useMemo(() => {
    const base =
      filterType === "all"
        ? clusters
        : clusters.filter((c) => c.cluster_type === filterType);

    return [...base].sort((a, b) => {
      if (sortBy === "score") {
        return avgClusterScore(b) - avgClusterScore(a) || b.size - a.size;
      }
      return b.size - a.size || a.cluster_id - b.cluster_id;
    });
  }, [clusters, filterType, sortBy]);

  const activeCluster = useMemo(
    () => filteredClusters.find((c) => c.cluster_id === selectedClusterId) ?? null,
    [filteredClusters, selectedClusterId]
  );

  const groupedCount = useMemo(
    () => clusters.reduce((sum, c) => sum + c.size, 0),
    [clusters]
  );

  const sliderStyle = {
    "--slider-pct": `${(thresholdInput / 32) * 100}%`,
  } as CSSProperties;

  const handleSelectCluster = (clusterId: number) => {
    setSelectedClusterId(clusterId);
    setClusterExplain(null);
    setClusterExplainError(null);
    setSelectedMembers([]);
  };

  const handleExplainCluster = async () => {
    if (!activeCluster) return;
    setLoadingClusterExplain(true);
    setClusterExplainError(null);
    try {
      const res = await api.explainCluster(activeCluster.cluster_id, debouncedThreshold);
      setClusterExplain(res);
    } catch (err) {
      setClusterExplainError(err instanceof Error ? err.message : "Could not generate explanation.");
    } finally {
      setLoadingClusterExplain(false);
    }
  };

  const openPairComparison = async (a: string, b: string, cluster: ClusterResponseItem) => {
    setPairModalOpen(true);
    setLoadingPair(true);
    setPairError(null);
    setPairData(null);
    setPairExplain(null);

    const recA = cluster.member_records.find((r) => r.filename === a) ?? null;
    const recB = cluster.member_records.find((r) => r.filename === b) ?? null;
    setPairRecords([recA, recB]);

    try {
      const res = await api.getPair(a, b, debouncedThreshold);
      setPairData(res);
    } catch (err) {
      setPairError(err instanceof Error ? err.message : "Failed to load pair comparison.");
    } finally {
      setLoadingPair(false);
    }
  };

  const handleMemberClick = (filename: string, cluster: ClusterResponseItem) => {
    setSelectedMembers((prev) => {
      if (prev.includes(filename)) {
        return prev.filter((f) => f !== filename);
      }
      if (prev.length === 1) {
        void openPairComparison(prev[0], filename, cluster);
        return [prev[0], filename];
      }
      return [filename];
    });
  };

  const handleExplainPair = async () => {
    if (!pairData) return;
    setLoadingPairExplain(true);
    setPairError(null);
    try {
      const res = await api.explainPair(pairData.a, pairData.b, debouncedThreshold);
      setPairExplain(res);
    } catch (err) {
      setPairError(err instanceof Error ? err.message : "Failed to explain pair.");
    } finally {
      setLoadingPairExplain(false);
    }
  };

  return (
    <div className="animate-slide-up space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-border pb-5">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink sm:text-2xl">
            Duplicate Clusters
          </h1>
          <p className="mt-1 text-sm text-muted">
            Adjust the combined Hamming distance threshold to inspect exact and near-duplicate evidence groups.
          </p>
        </div>

        <button
          type="button"
          onClick={() => downloadClustersCsv(filteredClusters, debouncedThreshold)}
          disabled={filteredClusters.length === 0}
          className="btn-secondary text-xs"
        >
          Export CSV
        </button>
      </div>

      {/* Unified toolbar */}
      <div className="glass-card grid gap-4 p-4 md:grid-cols-12 md:items-center">
        <div className="space-y-1.5 md:col-span-5">
          <div className="flex items-center justify-between text-xs">
            <label htmlFor="threshold-slider" className="font-medium text-ink">
              Distance Threshold
            </label>
            <span className="font-mono font-semibold text-ink">
              {thresholdInput.toFixed(1)} <span className="text-muted">/ 64</span>
            </span>
          </div>
          <input
            id="threshold-slider"
            type="range"
            min={0}
            max={32}
            step={0.5}
            value={thresholdInput}
            style={sliderStyle}
            onChange={(e) => setThresholdInput(Number(e.target.value))}
            className="duplens-slider w-full"
          />
          <p className="text-[11px] text-muted">
            {clusters.length} cluster(s) · {groupedCount} of {totalImages} files grouped
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 md:col-span-4 md:justify-center">
          {(["all", "exact", "mixed", "near-duplicate"] as const).map((type) => (
            <button
              key={type}
              type="button"
              onClick={() => setFilterType(type)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                filterType === type
                  ? "bg-accent text-white"
                  : "border border-border bg-canvas text-muted hover:text-ink"
              }`}
            >
              {type === "all"
                ? "All"
                : type === "exact"
                  ? "Exact"
                  : type === "mixed"
                    ? "Mixed"
                    : "Near-duplicate"}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2 md:col-span-3 md:justify-end">
          <label htmlFor="sort-select" className="text-xs text-muted">
            Sort:
          </label>
          <select
            id="sort-select"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortMode)}
            className="rounded-lg border border-border bg-canvas px-2.5 py-1.5 text-xs text-ink focus:border-accent focus:outline-none"
          >
            <option value="size">Cluster size</option>
            <option value="score">Avg similarity score</option>
          </select>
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
            onClick={() => void fetchClusters(debouncedThreshold)}
            className="rounded border border-rose-500/40 px-3 py-1 text-xs font-medium hover:bg-rose-500/20"
          >
            Retry
          </button>
        </div>
      ) : null}

      {loading ? (
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-4">
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
          </div>
          <div className="lg:col-span-8">
            <Skeleton className="h-[460px]" />
          </div>
        </div>
      ) : filteredClusters.length === 0 ? (
        <EmptyState
          title="No clusters found"
          description={
            totalImages === 0
              ? "No images are stored yet. Upload evidence or load the demo dataset first."
              : "Try increasing the distance threshold or changing the cluster type filter."
          }
          action={
            totalImages === 0 ? (
              <Link to="/upload" className="btn-primary text-xs">
                Go to Upload
              </Link>
            ) : undefined
          }
        />
      ) : (
        <div className="grid gap-5 lg:grid-cols-12">
          {/* Left rail */}
          <div className="space-y-2.5 lg:col-span-4">
            {filteredClusters.map((cluster) => {
              const isSelected = activeCluster?.cluster_id === cluster.cluster_id;
              const avgScore = avgClusterScore(cluster);
              return (
                <button
                  key={cluster.cluster_id}
                  type="button"
                  onClick={() => handleSelectCluster(cluster.cluster_id)}
                  className={`w-full rounded-xl border p-3.5 text-left transition-all ${
                    isSelected
                      ? "border-accent bg-surface-elevated ring-1 ring-accent"
                      : "border-border bg-surface hover:border-slate-400 dark:hover:border-slate-500"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono text-xs font-semibold text-muted">
                        #{cluster.cluster_id}
                      </span>
                      <Badge variant={clusterBadgeVariant(cluster.cluster_type)}>
                        {clusterBadgeLabel(cluster.cluster_type)}
                      </Badge>
                      {cluster.cohesion === "chained" ? (
                        <Badge
                          variant="warning"
                          title="Chained cluster: some member pairs exceed the distance threshold directly and are joined through intermediate neighbors."
                        >
                          chained
                        </Badge>
                      ) : null}
                    </div>
                    <span className="font-mono text-xs text-ink">
                      {cluster.size} · {avgScore.toFixed(1)}%
                    </span>
                  </div>

                  <div className="mt-2.5 flex items-center gap-1.5 overflow-hidden">
                    {cluster.member_records.slice(0, 4).map((rec) => {
                      const src = resolveImageUrl(rec.url);
                      return src ? (
                        <img
                          key={rec.filename}
                          src={src}
                          alt={`Thumbnail ${rec.filename}`}
                          className="h-11 w-14 rounded border border-border object-cover"
                        />
                      ) : null;
                    })}
                    {cluster.size > 4 ? (
                      <span className="flex h-11 w-11 items-center justify-center rounded border border-border bg-canvas font-mono text-xs text-muted">
                        +{cluster.size - 4}
                      </span>
                    ) : null}
                  </div>
                </button>
              );
            })}
          </div>

          {/* Right workspace */}
          <div className="lg:col-span-8">
            {activeCluster ? (
              <div key={activeCluster.cluster_id} className="glass-card animate-fade-in space-y-6 p-5">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2.5">
                      <h2 className="text-base font-semibold text-ink">
                        Cluster #{activeCluster.cluster_id}
                      </h2>
                      <Badge variant={clusterBadgeVariant(activeCluster.cluster_type)}>
                        {clusterBadgeLabel(activeCluster.cluster_type)}
                      </Badge>
                      {activeCluster.cohesion === "chained" ? (
                        <Badge
                          variant="warning"
                          title="Chained cluster: not every pair is within the threshold directly; some files connect through intermediate neighbors."
                        >
                          chained
                        </Badge>
                      ) : null}
                    </div>
                    <p className="mt-1 text-xs text-muted">
                      {activeCluster.distinct_file_count != null
                        ? `${activeCluster.distinct_file_count} distinct file(s) across ${activeCluster.size} entries`
                        : `${activeCluster.size} entries`}
                      {activeCluster.directly_linked_fraction != null
                        ? ` · ${(activeCluster.directly_linked_fraction * 100).toFixed(0)}% directly linked`
                        : ""}
                      {activeCluster.weakest_link?.max_direct_distance != null
                        ? ` · max direct dist ${activeCluster.weakest_link.max_direct_distance}`
                        : ""}
                      . Select any two member cards to compare.
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={handleExplainCluster}
                    disabled={loadingClusterExplain}
                    className="btn-primary text-xs"
                  >
                    {loadingClusterExplain ? "Generating note…" : "Explain this cluster"}
                  </button>
                </div>

                {clusterExplainError ? (
                  <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-700 dark:text-rose-200">
                    {clusterExplainError}
                  </div>
                ) : null}

                {clusterExplain ? (
                  <div className="animate-slide-up space-y-2 rounded-lg border border-border bg-canvas p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <Badge variant={clusterExplain.source === "groq" ? "groq" : "template"}>
                        {clusterExplain.source === "groq" ? "AI-generated" : "Template"}
                      </Badge>
                      <span className="text-[11px] text-muted">
                        Hashes decide matches; explanations only summarize metrics.
                      </span>
                    </div>
                    <p className="text-sm leading-relaxed text-ink">{clusterExplain.explanation}</p>
                  </div>
                ) : null}

                {activeCluster.sub_groups && activeCluster.sub_groups.some((g) => g.length >= 2) ? (
                  <div className="space-y-2 rounded-lg border border-border bg-canvas p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">
                        Byte-Identical Sub-Groups
                      </h3>
                      <span className="text-[11px] text-muted">
                        {activeCluster.distinct_file_count ?? activeCluster.sub_groups.length} distinct file(s) in this cluster
                      </span>
                    </div>
                    <div className="space-y-1.5">
                      {activeCluster.sub_groups
                        .filter((g) => g.length >= 2)
                        .map((group) => (
                          <div
                            key={group.join("|")}
                            className="flex flex-wrap items-center gap-2 text-xs"
                          >
                            <Badge variant="exact">same file</Badge>
                            <span className="font-mono text-ink">{group.join("  =  ")}</span>
                          </div>
                        ))}
                    </div>
                  </div>
                ) : null}

                <div>
                  <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted">
                    Members ({activeCluster.size})
                  </h3>
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
                    {activeCluster.member_records.map((rec) => {
                      const idx = selectedMembers.indexOf(rec.filename);
                      return (
                        <ImageCard
                          key={rec.filename}
                          record={rec}
                          selected={idx !== -1}
                          selectionOrder={idx !== -1 ? idx + 1 : null}
                          onClick={() => handleMemberClick(rec.filename, activeCluster)}
                        />
                      );
                    })}
                  </div>
                </div>

                <div>
                  <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted">
                    Pairwise Similarity ({activeCluster.pairwise_scores.length} pairs)
                  </h3>
                  <div className="max-h-72 divide-y divide-border overflow-y-auto rounded-lg border border-border bg-canvas">
                    {activeCluster.pairwise_scores.map((pair) => (
                      <div
                        key={`${pair.a}__${pair.b}`}
                        className="flex flex-wrap items-center justify-between gap-3 px-3.5 py-2.5 transition-colors hover:bg-surface-elevated/60"
                      >
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-xs font-medium text-ink">
                            {pair.a} <span className="text-muted">↔</span> {pair.b}
                          </div>
                          <div className="mt-0.5 font-mono text-[11px] text-muted">
                            {pair.exact_match
                              ? "Exact: yes (SHA-256) · direct match"
                              : `Exact: no · pHash Δ=${pair.phash_distance ?? "—"} · dHash Δ=${pair.dhash_distance ?? "—"} · ${
                                  pair.link_type ?? (pair.linked ? "direct match" : "indirect match (linked through other files)")
                                }`}
                          </div>
                          {!pair.linked && pair.link_path && pair.link_path.length > 2 ? (
                            <div className="mt-0.5 text-[11px] text-amber-700 dark:text-amber-300">
                              Path: {pair.link_path.join(" → ")}
                            </div>
                          ) : null}
                        </div>
                        <div className="w-36">
                          <ScoreBar
                            score={pair.exact_match ? 100 : (pair.perceptual_similarity ?? Math.min(99, pair.similarity_score))}
                            exactMatch={pair.exact_match}
                          />
                        </div>
                        <button
                          type="button"
                          onClick={() => void openPairComparison(pair.a, pair.b, activeCluster)}
                          className="rounded-md border border-border bg-surface px-2.5 py-1 text-xs font-medium text-ink transition hover:border-accent"
                        >
                          Compare
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}

      {/* Side-by-side comparison modal */}
      <Modal
        open={pairModalOpen}
        onClose={() => setPairModalOpen(false)}
        title="Side-by-Side Pair Comparison"
      >
        {loadingPair ? (
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Skeleton className="h-56" />
              <Skeleton className="h-56" />
            </div>
            <Skeleton className="h-24" />
          </div>
        ) : pairError ? (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-700 dark:text-rose-200">
            {pairError}
          </div>
        ) : pairData ? (
          <div className="space-y-5">
            <div className="grid gap-4 sm:grid-cols-2">
              {pairRecords.map((rec, i) => {
                const name = i === 0 ? pairData.a : pairData.b;
                const src = resolveImageUrl(rec?.url);
                return (
                  <div key={name} className="overflow-hidden rounded-lg border border-border bg-canvas">
                    <div className="aspect-[4/3] bg-surface-elevated">
                      {src ? (
                        <img
                          src={src}
                          alt={`Comparison image ${name}`}
                          className="h-full w-full object-contain"
                        />
                      ) : (
                        <div className="flex h-full items-center justify-center text-xs text-muted">
                          No preview available
                        </div>
                      )}
                    </div>
                    <div className="space-y-1.5 p-3.5 text-xs">
                      <div className="truncate font-semibold text-ink" title={name}>
                        {name}
                      </div>
                      <div className="font-mono text-muted">
                        {rec?.width && rec?.height ? `${rec.width}×${rec.height}` : "Unknown dimensions"}
                        {rec?.file_size ? ` · ${(rec.file_size / 1024).toFixed(1)} KB` : ""}
                      </div>
                      {rec?.sha256 ? (
                        <div className="pt-1">
                          <CopyableHash value={rec.sha256} prefixLength={16} label="SHA-256" />
                        </div>
                      ) : null}
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="grid gap-3 rounded-lg border border-border bg-canvas p-4 sm:grid-cols-5">
              <div>
                <div className="text-[11px] uppercase tracking-wider text-muted">Exact Match</div>
                <div className="mt-1.5">
                  <Badge variant={pairData.sha256_equal ? "exact" : "neutral"}>
                    {pairData.sha256_equal ? "Exact: yes" : "Exact: no"}
                  </Badge>
                </div>
                <div className="mt-1 font-mono text-[10px] text-muted">
                  method: {pairData.match_method ?? (pairData.sha256_equal ? "sha256" : "hash")}
                </div>
              </div>
              <div>
                <div className="text-[11px] uppercase tracking-wider text-muted">Link Type</div>
                <div className="mt-1.5">
                  <Badge variant={pairData.linked === false ? "warning" : "neutral"}>
                    {pairData.link_type ?? (pairData.linked === false ? "indirect match" : "direct match")}
                  </Badge>
                </div>
                {pairData.linked === false && pairData.link_path && pairData.link_path.length > 2 ? (
                  <div className="mt-1 text-[10px] text-amber-700 dark:text-amber-300">
                    {pairData.link_path.join(" → ")}
                  </div>
                ) : null}
              </div>
              <div>
                <div className="text-[11px] uppercase tracking-wider text-muted">pHash Distance</div>
                <div className="mt-1.5 font-mono text-base font-semibold text-ink">
                  {pairData.phash_distance ?? "—"}
                </div>
              </div>
              <div>
                <div className="text-[11px] uppercase tracking-wider text-muted">dHash Distance</div>
                <div className="mt-1.5 font-mono text-base font-semibold text-ink">
                  {pairData.dhash_distance ?? "—"}
                </div>
              </div>
              <div>
                <div className="text-[11px] uppercase tracking-wider text-muted">Look-Alike Score</div>
                <div className="mt-2">
                  <ScoreBar
                    score={
                      pairData.perceptual_similarity ??
                      (pairData.sha256_equal ? 99 : Math.min(99, pairData.similarity_score))
                    }
                    exactMatch={false}
                    label="Look-alike score (max 99%)"
                  />
                </div>
                <div className="mt-1 text-[10px] text-muted">
                  Perceptual cap: 99% (100% = SHA-256 only)
                </div>
              </div>
            </div>

            <div className="space-y-3 rounded-lg border border-border bg-canvas p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-muted">
                    Investigator Note
                  </span>
                  {pairExplain ? (
                    <Badge variant={pairExplain.source === "groq" ? "groq" : "template"}>
                      {pairExplain.source === "groq" ? "AI-generated" : "Template"}
                    </Badge>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={handleExplainPair}
                  disabled={loadingPairExplain}
                  className="btn-primary py-1.5 text-xs"
                >
                  {loadingPairExplain ? "Generating note…" : "Explain this pair"}
                </button>
              </div>

              <p className="text-sm leading-relaxed text-ink">
                {pairExplain ? pairExplain.explanation : pairData.explanation}
              </p>
              <p className="text-[11px] text-muted">
                Note: Cryptographic and perceptual hashes decide matches; explanations only interpret the numeric metrics.
              </p>
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

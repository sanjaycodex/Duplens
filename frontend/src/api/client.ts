export const API_BASE_URL: string =
  (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/+$/, "") ||
  "https://duplens.onrender.com";

export interface HealthResponse {
  status: string;
  version: string;
  stored_images: number;
}

export interface ImageRecord {
  id: number | null;
  filename: string;
  path: string;
  url: string | null;
  source: string;
  sha256: string | null;
  phash_hex: string | null;
  dhash_hex: string | null;
  width: number | null;
  height: number | null;
  file_size: number | null;
  error: string | null;
  created_at: string | null;
}

export interface UploadResponse {
  count: number;
  images: ImageRecord[];
}

export interface PairwiseScore {
  a: string;
  b: string;
  linked: boolean;
  link_type?: string | null;
  link_path?: string[];
  exact_match: boolean;
  sha256_equal?: boolean | null;
  match_method?: "sha256" | "hash" | string | null;
  perceptual_similarity?: number | null;
  phash_distance: number | null;
  dhash_distance: number | null;
  combined_distance: number | null;
  similarity_score: number;
}

export interface WeakestLink {
  a: string;
  b: string;
  combined_distance: number | null;
  phash_distance: number | null;
  dhash_distance: number | null;
  max_direct_distance: number | null;
  max_direct_a?: string | null;
  max_direct_b?: string | null;
}

export interface ClusterResponseItem {
  cluster_id: number;
  cluster_type: "exact" | "near-duplicate" | "mixed" | string;
  size: number;
  members: string[];
  member_records: ImageRecord[];
  pairwise_scores: PairwiseScore[];
  sub_groups?: string[][];
  distinct_file_count?: number | null;
  directly_linked_fraction?: number | null;
  weakest_link?: WeakestLink | null;
  cohesion?: "tight" | "chained" | string | null;
  cluster_mode?: string | null;
}

export interface ClustersResponse {
  threshold: number;
  cluster_mode?: string;
  total_images: number;
  total_clusters: number;
  clusters: ClusterResponseItem[];
}

export interface PairResponse {
  a: string;
  b: string;
  sha256_equal: boolean;
  exact_match?: boolean | null;
  match_method?: "sha256" | "hash" | string | null;
  perceptual_similarity?: number | null;
  phash_distance: number | null;
  dhash_distance: number | null;
  combined_distance: number | null;
  similarity_score: number;
  threshold: number;
  linked?: boolean | null;
  link_type?: string | null;
  link_path?: string[];
  explanation: string;
}

export interface ExplainResponse {
  explanation: string;
  source: "groq" | "template" | string;
}

export interface LoadDemoResponse {
  loaded: number;
  skipped_existing: number;
  errors: number;
  total_stored: number;
}

export interface MetricsSummary {
  precision: number;
  recall: number;
  f1: number;
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  false_positives: number;
  clusters_found?: number;
  decoy_false_positives?: number;
}

export interface EditTypeStats {
  detected: number;
  total: number;
  detection_rate: number;
}

export interface ThresholdSweepPoint {
  threshold: number;
  precision: number;
  recall: number;
  f1: number;
  tp: number;
  fp: number;
  fn: number;
  false_positives: number;
  clusters_found: number;
}

export interface EvaluationResponse {
  dataset: {
    source?: string;
    total_files: number;
    base_images: number;
    variants: number;
    decoys: number;
    hash_errors: number;
    total_pairs: number;
    positive_pairs: number;
  };
  default_threshold: number;
  cluster_mode?: string;
  weights: {
    phash: number;
    dhash: number;
  };
  overall: MetricsSummary;
  baseline_sha256: MetricsSummary;
  per_edit_type: Record<string, EditTypeStats>;
  missed_variants?: Array<{ filename: string; base_id: string; edit_type: string }>;
  threshold_sweep: ThresholdSweepPoint[];
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function requestJson<T>(
  path: string,
  init?: RequestInit,
  timeoutMs = 15000
): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      signal: controller.signal,
    });
    if (!response.ok) {
      let detail = `Request failed with status ${response.status}`;
      try {
        const payload = (await response.json()) as { detail?: string; error?: { message?: string } };
        if (payload?.error?.message) detail = payload.error.message;
        else if (payload?.detail) detail = payload.detail;
      } catch {
        // Ignore JSON parse errors on non-JSON error responses.
      }
      throw new ApiError(detail, response.status);
    }
    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(
        "Request timed out. The backend may be offline or processing a large batch.",
        408
      );
    }
    if (err instanceof TypeError) {
      throw new ApiError(
        "Cannot reach the DupLens backend. Verify the API server is running.",
        0
      );
    }
    throw err;
  } finally {
    window.clearTimeout(timer);
  }
}

export function resolveImageUrl(urlPath: string | null | undefined): string | null {
  if (!urlPath) return null;
  if (urlPath.startsWith("http://") || urlPath.startsWith("https://")) return urlPath;
  return `${API_BASE_URL}${urlPath.startsWith("/") ? "" : "/"}${urlPath}`;
}

export const api = {
  getHealth: (): Promise<HealthResponse> => requestJson<HealthResponse>("/health"),

  listImages: (): Promise<ImageRecord[]> => requestJson<ImageRecord[]>("/images"),

  uploadImages: (files: File[]): Promise<UploadResponse> => {
    const formData = new FormData();
    for (const file of files) {
      formData.append("files", file);
    }
    return requestJson<UploadResponse>(
      "/upload",
      {
        method: "POST",
        body: formData,
      },
      60000
    );
  },

  loadDemo: (): Promise<LoadDemoResponse> =>
    requestJson<LoadDemoResponse>("/load-demo", { method: "POST" }, 90000),

  getClusters: (threshold: number): Promise<ClustersResponse> =>
    requestJson<ClustersResponse>(`/clusters?threshold=${encodeURIComponent(threshold)}`),

  getPair: (a: string, b: string, threshold: number): Promise<PairResponse> =>
    requestJson<PairResponse>(
      `/pair?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}&threshold=${encodeURIComponent(threshold)}`
    ),

  explainPair: (a: string, b: string, threshold: number): Promise<ExplainResponse> =>
    requestJson<ExplainResponse>(
      `/pair/explain?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}&threshold=${encodeURIComponent(threshold)}`
    ),

  explainCluster: (clusterId: number, threshold: number): Promise<ExplainResponse> =>
    requestJson<ExplainResponse>(
      `/cluster/explain?cluster_id=${encodeURIComponent(clusterId)}&threshold=${encodeURIComponent(threshold)}`
    ),

  getEvaluation: (): Promise<EvaluationResponse> =>
    requestJson<EvaluationResponse>("/evaluation"),
};

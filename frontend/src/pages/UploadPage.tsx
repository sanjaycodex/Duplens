import { useCallback, useEffect, useMemo, useState, type DragEvent } from "react";
import { api, resolveImageUrl, type ImageRecord } from "../api/client";
import { Badge } from "../components/Badge";
import { CopyableHash } from "../components/CopyableHash";
import { EmptyState } from "../components/EmptyState";
import { Skeleton } from "../components/Skeleton";

const MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024; // 20 MB per file
const ALLOWED_EXTENSIONS = /\.(png|jpe?g|webp|bmp|tiff?)$/i;

interface PendingPreview {
  file: File;
  previewUrl: string;
}

export function UploadPage() {
  const [images, setImages] = useState<ImageRecord[]>([]);
  const [loadingList, setLoadingList] = useState(true);
  const [pending, setPending] = useState<PendingPreview[]>([]);
  const [uploading, setUploading] = useState(false);
  const [loadingDemo, setLoadingDemo] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const fetchImages = useCallback(async () => {
    try {
      setLoadingList(true);
      const list = await api.listImages();
      setImages(list);
      setErrorMessage(null);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to load stored images.");
    } finally {
      setLoadingList(false);
    }
  }, []);

  useEffect(() => {
    void fetchImages();
  }, [fetchImages]);

  useEffect(() => {
    return () => {
      for (const item of pending) {
        URL.revokeObjectURL(item.previewUrl);
      }
    };
  }, [pending]);

  const validateAndQueueFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setErrorMessage(null);
    setStatusMessage(null);

    const valid: PendingPreview[] = [];
    const rejected: string[] = [];

    for (const file of Array.from(fileList)) {
      const isImage = file.type.startsWith("image/") || ALLOWED_EXTENSIONS.test(file.name);
      if (!isImage) {
        rejected.push(`${file.name} (not a supported image)`);
        continue;
      }
      if (file.size > MAX_FILE_SIZE_BYTES) {
        rejected.push(`${file.name} (exceeds 20 MB limit)`);
        continue;
      }
      valid.push({ file, previewUrl: URL.createObjectURL(file) });
    }

    if (rejected.length > 0) {
      setErrorMessage(`Skipped invalid files: ${rejected.join(", ")}`);
    }
    if (valid.length > 0) {
      setPending((prev) => [...prev, ...valid]);
    }
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragActive(false);
    validateAndQueueFiles(event.dataTransfer.files);
  };

  const handleUpload = async () => {
    if (pending.length === 0) return;
    setUploading(true);
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const result = await api.uploadImages(pending.map((p) => p.file));
      for (const item of pending) {
        URL.revokeObjectURL(item.previewUrl);
      }
      setPending([]);
      setStatusMessage(`Uploaded and hashed ${result.count} file(s).`);
      await fetchImages();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleLoadDemo = async () => {
    setLoadingDemo(true);
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const res = await api.loadDemo();
      setStatusMessage(
        `Demo dataset loaded: ${res.loaded} added, ${res.skipped_existing} already stored (${res.total_stored} total).`
      );
      await fetchImages();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to load demo dataset.");
    } finally {
      setLoadingDemo(false);
    }
  };

  const filteredImages = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return images;
    return images.filter(
      (img) =>
        img.filename.toLowerCase().includes(q) ||
        img.source.toLowerCase().includes(q) ||
        (img.sha256 ?? "").toLowerCase().includes(q)
    );
  }, [images, searchQuery]);

  const totalBytes = useMemo(
    () => images.reduce((sum, img) => sum + (img.file_size ?? 0), 0),
    [images]
  );

  return (
    <div className="animate-slide-up space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-border pb-5">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink sm:text-2xl">
            Evidence Upload & Hashing
          </h1>
          <p className="mt-1 text-sm text-muted">
            Ingest images to compute SHA-256 cryptographic digests and pHash / dHash perceptual fingerprints.
          </p>
        </div>

        <button
          type="button"
          onClick={handleLoadDemo}
          disabled={loadingDemo || uploading}
          className="btn-secondary"
        >
          {loadingDemo ? "Loading demo…" : "Load demo dataset"}
        </button>
      </div>

      {errorMessage ? (
        <div role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-700 dark:text-rose-200">
          {errorMessage}
        </div>
      ) : null}

      {statusMessage ? (
        <div role="status" className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-700 dark:text-emerald-200">
          {statusMessage}
        </div>
      ) : null}

      {/* 2-column ingestion strip */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
          className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition-colors lg:col-span-8 ${
            dragActive
              ? "border-accent bg-accent-muted"
              : "border-border bg-surface hover:border-slate-400 dark:hover:border-slate-500"
          }`}
        >
          <p className="text-sm font-medium text-ink">
            Drag and drop evidence images here
          </p>
          <p className="mt-1 text-xs text-muted">
            PNG, JPEG, WebP, BMP, TIFF · Max 20 MB per file · Up to 25 files per batch
          </p>
          <label className="btn-primary mt-4 cursor-pointer text-xs">
            Select files from disk
            <input
              type="file"
              multiple
              accept="image/*"
              className="sr-only"
              onChange={(e) => validateAndQueueFiles(e.target.files)}
            />
          </label>
        </div>

        <div className="glass-card flex flex-col justify-between p-5 lg:col-span-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-muted">
            Corpus Summary
          </div>
          <div className="my-4 grid grid-cols-2 gap-4">
            <div>
              <div className="text-xs text-muted">Stored Files</div>
              <div className="mt-1 font-mono text-2xl font-semibold text-ink">{images.length}</div>
            </div>
            <div>
              <div className="text-xs text-muted">Total Size</div>
              <div className="mt-1 font-mono text-2xl font-semibold text-ink">
                {(totalBytes / (1024 * 1024)).toFixed(1)} MB
              </div>
            </div>
          </div>
          <div className="border-t border-border pt-3 text-xs text-muted">
            Queued for upload: <span className="font-mono text-ink">{pending.length}</span>
          </div>
        </div>
      </div>

      {/* Pending queue */}
      {pending.length > 0 ? (
        <div className="glass-card animate-slide-up p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted">
              Upload Queue ({pending.length})
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => {
                  for (const item of pending) URL.revokeObjectURL(item.previewUrl);
                  setPending([]);
                }}
                disabled={uploading}
                className="btn-secondary py-1.5 text-xs"
              >
                Clear
              </button>
              <button
                type="button"
                onClick={handleUpload}
                disabled={uploading}
                className="btn-primary py-1.5 text-xs"
              >
                {uploading ? "Uploading & hashing…" : `Upload ${pending.length} file(s)`}
              </button>
            </div>
          </div>

          {uploading ? (
            <div className="mb-4 h-1.5 w-full overflow-hidden rounded-full bg-surface-elevated">
              <div className="h-full w-2/3 animate-pulse rounded-full bg-accent" />
            </div>
          ) : null}

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 md:grid-cols-6">
            {pending.map((item, idx) => (
              <div key={`${item.file.name}-${idx}`} className="overflow-hidden rounded-lg border border-border bg-canvas">
                <img src={item.previewUrl} alt={`Preview of ${item.file.name}`} className="h-20 w-full object-cover" />
                <div className="truncate px-2 py-1.5 text-[11px] text-ink" title={item.file.name}>
                  {item.file.name}
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      {/* Stored images table */}
      <section aria-labelledby="stored-evidence-heading" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="stored-evidence-heading" className="text-base font-semibold text-ink">
            Stored Evidence ({filteredImages.length})
          </h2>

          {images.length > 0 ? (
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter filename, source, or SHA-256…"
              aria-label="Filter stored evidence"
              className="w-full rounded-lg border border-border bg-surface px-3 py-1.5 text-xs text-ink placeholder:text-muted focus:border-accent focus:outline-none sm:w-72"
            />
          ) : null}
        </div>

        {loadingList ? (
          <div className="glass-card space-y-2.5 p-4">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : images.length === 0 ? (
          <EmptyState
            title="No evidence files ingested yet"
            description="Upload images above or click 'Load demo dataset' to populate the synthetic forensic corpus."
          />
        ) : (
          <div className="glass-card overflow-hidden">
            <div className="max-h-[480px] overflow-auto">
              <table className="min-w-full divide-y divide-border text-left text-sm">
                <thead className="sticky top-0 z-10 bg-surface-elevated text-[11px] font-semibold uppercase tracking-wider text-muted">
                  <tr>
                    <th className="px-4 py-3">Preview</th>
                    <th className="px-4 py-3">Filename</th>
                    <th className="px-4 py-3">Dimensions</th>
                    <th className="px-4 py-3">SHA-256</th>
                    <th className="px-4 py-3">pHash</th>
                    <th className="px-4 py-3">Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70">
                  {filteredImages.slice(0, 150).map((img) => {
                    const thumb = resolveImageUrl(img.url);
                    return (
                      <tr key={img.filename} className="transition-colors hover:bg-surface-elevated/60">
                        <td className="px-4 py-2">
                          {thumb && !img.error ? (
                            <img
                              src={thumb}
                              alt={`Thumbnail of ${img.filename}`}
                              loading="lazy"
                              className="h-9 w-12 rounded border border-border object-cover"
                            />
                          ) : (
                            <span className="text-xs text-rose-500">Error</span>
                          )}
                        </td>
                        <td className="max-w-[240px] truncate px-4 py-2 font-medium text-ink" title={img.filename}>
                          {img.filename}
                        </td>
                        <td className="px-4 py-2 font-mono text-xs text-muted">
                          {img.width && img.height ? `${img.width}×${img.height}` : "—"}
                        </td>
                        <td className="px-4 py-2">
                          <CopyableHash value={img.sha256} prefixLength={14} label="SHA-256" />
                        </td>
                        <td className="px-4 py-2">
                          <CopyableHash value={img.phash_hex} prefixLength={16} label="pHash" />
                        </td>
                        <td className="px-4 py-2">
                          <Badge variant="neutral">{img.source}</Badge>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {filteredImages.length > 150 ? (
              <div className="border-t border-border bg-surface-elevated/60 px-4 py-2 text-center text-xs text-muted">
                Showing first 150 of {filteredImages.length} matching records. Use the filter box above to narrow results.
              </div>
            ) : null}
          </div>
        )}
      </section>
    </div>
  );
}

import { resolveImageUrl, type ImageRecord } from "../api/client";

interface ImageCardProps {
  record: ImageRecord;
  selected?: boolean;
  selectionOrder?: number | null;
  onClick?: () => void;
}

export function ImageCard({
  record,
  selected = false,
  selectionOrder = null,
  onClick,
}: ImageCardProps) {
  const src = resolveImageUrl(record.url);

  return (
    <button
      type="button"
      onClick={onClick}
      className={`group relative flex flex-col overflow-hidden rounded-lg border text-left transition-all duration-150 ${
        selected
          ? "border-accent bg-accent-muted ring-1 ring-accent"
          : "border-border bg-canvas hover:border-slate-400 dark:hover:border-slate-500"
      }`}
    >
      {selectionOrder ? (
        <span className="animate-modal-pop absolute right-2 top-2 z-10 flex h-5 w-5 items-center justify-center rounded-full bg-accent text-[11px] font-bold text-white shadow">
          {selectionOrder}
        </span>
      ) : null}

      <div className="aspect-[4/3] w-full overflow-hidden bg-surface-elevated">
        {src && !record.error ? (
          <img
            src={src}
            alt={`Evidence image ${record.filename}`}
            loading="lazy"
            className="h-full w-full object-cover transition-transform duration-200 group-hover:scale-[1.03]"
          />
        ) : (
          <div className="flex h-full items-center justify-center px-3 text-center text-xs text-rose-500">
            {record.error ? "Corrupt / unreadable" : "No preview"}
          </div>
        )}
      </div>

      <div className="flex flex-col gap-0.5 p-2.5">
        <span className="truncate text-xs font-medium text-ink" title={record.filename}>
          {record.filename}
        </span>
        <span className="font-mono text-[11px] text-muted">
          {record.width && record.height ? `${record.width}×${record.height}` : "Unknown size"}
          {record.file_size ? ` · ${(record.file_size / 1024).toFixed(1)} KB` : ""}
        </span>
      </div>
    </button>
  );
}

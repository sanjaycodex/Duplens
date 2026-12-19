interface SkeletonProps {
  className?: string;
}

export function Skeleton({ className = "h-6 w-full" }: SkeletonProps) {
  return <div className={`skeleton-shimmer ${className}`} aria-hidden="true" />;
}

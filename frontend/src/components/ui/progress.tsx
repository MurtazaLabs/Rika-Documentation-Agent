import { cn } from "@/lib/utils";

export function ProgressBar({
  value,
  tone = "accent",
  className,
}: {
  value: number;
  tone?: "accent" | "success" | "danger" | "warning";
  className?: string;
}) {
  const clamped = Math.max(0, Math.min(100, value));
  const colors = {
    accent: "bg-accent",
    success: "bg-success",
    danger: "bg-danger",
    warning: "bg-warning",
  };

  return (
    <div
      className={cn("h-1 overflow-hidden rounded-full bg-surface-2", className)}
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(clamped)}
    >
      <div
        className={cn(
          "h-full rounded-full transition-[width] duration-700 ease-out",
          colors[tone],
        )}
        style={{ width: `${clamped}%` }}
      />
    </div>
  );
}

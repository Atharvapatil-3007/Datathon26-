/**
 * "Your Company Dataset" panel on the Merger / Benchmark set-up screens.
 * Shows the real load state instead of a hard-coded READY badge.
 */
import clsx from "clsx";
import type { DatasetSummary } from "@/lib/types";

type CardState = "loading" | "error" | "not_ready" | "ready";

export function YourCompanyCard({
  dataset,
  loadError,
  onRetry,
}: {
  dataset: DatasetSummary | null;
  loadError: string | null;
  onRetry?: () => void;
}) {
  const state: CardState = loadError
    ? "error"
    : !dataset
      ? "loading"
      : dataset.status === "validated"
        ? "ready"
        : "not_ready";

  const badge = {
    loading: { text: "LOADING", cls: "text-ink-faint" },
    error: { text: "UNAVAILABLE", cls: "text-bad" },
    not_ready: { text: dataset?.status === "failed" ? "FAILED" : "PROCESSING", cls: "text-warn" },
    ready: { text: "READY", cls: "text-good" },
  }[state];

  const tone = {
    loading: "border-line bg-bg-soft",
    error: "border-bad/40 bg-bad-soft/60",
    not_ready: "border-warn/40 bg-warn-soft/50",
    ready: "border-good/40 bg-good-soft/45",
  }[state];

  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between">
        <div className="label">Your Company Dataset</div>
        <div className={clsx("text-[11px] font-mono", badge.cls)} data-testid="your-company-status">
          {badge.text}
        </div>
      </div>
      <div className={clsx("rounded-xl border px-4 py-3.5", tone)} role={state === "error" ? "alert" : undefined}>
        <div className="flex items-center gap-2">
          <span
            className={clsx(
              "inline-flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-semibold",
              state === "ready" && "bg-good/20 text-good",
              state === "error" && "bg-bad/20 text-bad",
              state === "not_ready" && "bg-warn/20 text-warn",
              state === "loading" && "bg-bg-hover text-ink-faint animate-pulseSoft",
            )}
            aria-hidden
          >
            {state === "ready" ? "✓" : state === "loading" ? "…" : "!"}
          </span>
          <div className="text-sm font-semibold text-ink truncate">
            {dataset?.original_filename ?? (state === "error" ? "Couldn't load this dataset" : "Loading…")}
          </div>
        </div>
        <div className="text-[11px] text-ink-muted mt-1.5">
          {state === "ready" && "Validated and profiled through Phase 1 + Phase 2."}
          {state === "loading" && "Fetching the dataset…"}
          {state === "not_ready" &&
            (dataset?.status === "failed"
              ? "This dataset failed to import. Re-upload it before running an analysis."
              : "This dataset is still being processed. Wait a moment, then retry.")}
          {state === "error" && loadError}
        </div>
        {(state === "error" || state === "not_ready") && onRetry && (
          <button type="button" onClick={onRetry} className="mt-2.5 rounded border border-line-strong px-2.5 py-1 text-xs text-ink hover:bg-bg-hover">
            Retry
          </button>
        )}
      </div>
    </div>
  );
}

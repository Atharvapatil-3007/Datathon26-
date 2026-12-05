import { useEffect, useState } from "react";
import clsx from "clsx";
import { api, ApiError } from "@/lib/api";
import { fmtInt, fmtRelative } from "@/lib/format";
import type { DatasetSummary } from "@/lib/types";
import { LoadingState, ErrorBanner, EmptyState } from "@/components/ui/States";

export function DatasetPicker({
  excludeId,
  excludeIds,
  selectedId,
  onSelect,
  label,
  hint,
}: {
  excludeId?: string;
  /** Datasets already used elsewhere on the page (e.g. other benchmark slots). */
  excludeIds?: Array<string | null | undefined>;
  selectedId?: string | null;
  onSelect: (row: DatasetSummary) => void;
  label: string;
  hint?: string;
}) {
  const [rows, setRows] = useState<DatasetSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const retryLoad = () => {
    setError(null);
    setLoadAttempt((n) => n + 1);
  };

  // A stable string key so a new array on every render doesn't refetch.
  const excludedKey = [excludeId, ...(excludeIds ?? [])].filter(Boolean).sort().join("|");

  useEffect(() => {
    const ctrl = new AbortController();
    const excluded = new Set(excludedKey.split("|").filter(Boolean));
    (async () => {
      try {
        const data = await api.listDatasets(50, 0, ctrl.signal);
        setRows(data.filter((r) => !excluded.has(r.id) && r.status === "validated"));
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        setError(err instanceof ApiError ? err.message : (err as Error).message);
      }
    })();
    return () => ctrl.abort();
  }, [excludedKey, loadAttempt]);

  return (
    <div>
      {(label || hint) && (
        <div className="mb-2 flex items-baseline justify-between">
          <div className="label">{label}</div>
          {hint && <div className="text-[11px] text-ink-faint">{hint}</div>}
        </div>
      )}
      {error && <ErrorBanner title="Couldn't list datasets" detail={error} onRetry={retryLoad} />}
      {rows === null && !error && <LoadingState message="Loading datasets…" />}
      {rows && rows.length === 0 && (
        <EmptyState
          title="No other datasets available"
          hint="Upload another dataset to use this analysis mode."
        />
      )}
      {rows && rows.length > 0 && (
        <div className="border border-line rounded-xl divide-y divide-line max-h-72 overflow-y-auto bg-bg-soft">
          {rows.map((r) => {
            const selected = r.id === selectedId;
            return (
              <button
                key={r.id}
                type="button"
                onClick={() => onSelect(r)}
                className={clsx(
                  "w-full text-left px-4 py-3 transition-colors flex items-center justify-between gap-3",
                  selected
                    ? "bg-brand-soft border-l-2 border-brand"
                    : "hover:bg-bg-hover",
                )}
              >
                <div className="min-w-0">
                  <div className="text-sm font-medium text-ink truncate">
                    {r.original_filename}
                  </div>
                  <div className="text-[11px] text-ink-faint mt-0.5 font-mono">
                    {fmtInt(r.row_count)} rows · {fmtInt(r.column_count)} cols · {fmtRelative(r.created_at)}
                  </div>
                </div>
                {selected && (
                  <span className="text-brand text-xs font-semibold">Selected</span>
                )}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

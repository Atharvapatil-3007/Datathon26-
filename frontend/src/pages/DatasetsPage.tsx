import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import clsx from "clsx";
import { Card } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { LinkButton } from "@/components/ui/Button";
import { EmptyState, ErrorBanner, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/Badges";
import { api, ApiError } from "@/lib/api";
import { fmtBytes, fmtInt, fmtRelative } from "@/lib/format";
import { forgetDataset, rememberDataset } from "@/lib/assistantContext";
import type { DatasetStatus, DatasetSummary } from "@/lib/types";

export default function DatasetsPage() {
  const navigate = useNavigate();
  const [rows, setRows] = useState<DatasetSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const retryLoad = () => {
    setError(null);
    setLoadAttempt((n) => n + 1);
  };
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | DatasetStatus>("all");

  useEffect(() => {
    const ctrl = new AbortController();
    (async () => {
      try {
        setError(null);
        const data = await api.listDatasets(100, 0, ctrl.signal);
        setRows(data);
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        setError(err instanceof ApiError ? err.message : (err as Error).message);
      }
    })();
    return () => ctrl.abort();
  }, [loadAttempt]);

  async function deleteRow(id: string) {
    if (!confirm("Delete this dataset and its stored file?")) return;
    setDeletingId(id);
    try {
      await api.deleteDataset(id);
      forgetDataset(id);
      setRows((prev) => (prev ? prev.filter((r) => r.id !== id) : prev));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : (err as Error).message);
    } finally {
      setDeletingId(null);
    }
  }

  const total = rows?.length ?? 0;
  const validated = rows?.filter((r) => r.status === "validated").length ?? 0;
  const failed = rows?.filter((r) => r.status === "failed").length ?? 0;
  const totalRows = rows?.reduce((acc, r) => acc + (r.row_count ?? 0), 0) ?? 0;
  const totalBytes = rows?.reduce((acc, r) => acc + (r.file_size ?? 0), 0) ?? 0;

  const filtered = useMemo(() => {
    if (!rows) return null;
    const q = search.trim().toLowerCase();
    return rows.filter((r) => {
      if (statusFilter !== "all" && r.status !== statusFilter) return false;
      if (
        q &&
        !r.original_filename.toLowerCase().includes(q) &&
        !r.file_format.toLowerCase().includes(q) &&
        !r.id.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [rows, search, statusFilter]);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Workspace inventory"
        title="Datasets"
        subtitle="Every dataset you've ingested — profiled, validated, and ready for financial analysis."
        actions={
          <LinkButton to="/upload" variant="primary">
            + Upload dataset
          </LinkButton>
        }
      />

      {rows && rows.length > 0 && (
        <div className="panel-strip grid grid-cols-2 sm:grid-cols-4 divide-x divide-y sm:divide-y-0 divide-line overflow-hidden">
          <SummaryTile label="Total datasets" value={fmtInt(total)} tone="brand" />
          <SummaryTile
            label="Validated"
            value={fmtInt(validated)}
            tone="good"
            hint={failed > 0 ? `${failed} failed` : "All healthy"}
          />
          <SummaryTile label="Indexed records" value={fmtInt(totalRows)} />
          <SummaryTile label="Storage footprint" value={fmtBytes(totalBytes)} />
        </div>
      )}

      {error && <ErrorBanner title="Could not load datasets" detail={error} onRetry={retryLoad} onDismiss={() => setError(null)} />}

      <Card bodyClassName="p-0">
        {rows === null ? (
          <LoadingState message="Fetching datasets…" />
        ) : rows.length === 0 ? (
          <EmptyState
            title="No datasets yet"
            hint="Ingest your first CSV, Excel, JSON or Parquet file to unlock profiling and analysis."
            action={
              <LinkButton to="/upload" variant="primary">
                Upload a dataset
              </LinkButton>
            }
            icon={
              <svg viewBox="0 0 24 24" fill="none" className="h-6 w-6">
                <path
                  d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinejoin="round"
                />
              </svg>
            }
          />
        ) : (
          <>
            <div className="px-5 py-3.5 border-b border-line flex flex-wrap items-center justify-between gap-3">
              <input
                type="search"
                aria-label="Search datasets"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search datasets by name, format or ID…"
                className="input w-full sm:w-72 py-1.5"
              />
              <div className="flex flex-wrap items-center gap-1.5">
                {(["all", "validated", "processing", "failed"] as const).map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setStatusFilter(st)}
                    className={clsx(
                      "px-2.5 py-1 text-[11px] rounded-md border capitalize transition-colors",
                      statusFilter === st
                        ? "border-brand text-brand bg-brand-soft"
                        : "border-line text-ink-muted hover:text-ink hover:bg-bg-hover",
                    )}
                  >
                    {st}
                  </button>
                ))}
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-bg-soft/70 border-b border-line">
                  <tr className="text-left text-[11px] font-medium text-ink-faint">
                    <th className="px-5 py-2.5 font-medium">Dataset</th>
                    <th className="px-5 py-2.5 font-medium">Format</th>
                    <th className="px-5 py-2.5 font-medium text-right">Rows</th>
                    <th className="px-5 py-2.5 font-medium text-right">Cols</th>
                    <th className="px-5 py-2.5 font-medium text-right">Size</th>
                    <th className="px-5 py-2.5 font-medium">Status</th>
                    <th className="px-5 py-2.5 font-medium">Ingested</th>
                    <th className="px-5 py-2.5 text-right font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {(filtered ?? []).map((row) => (
                    <tr
                      key={row.id}
                      className="cursor-pointer transition-colors"
                      onClick={() => {
                        rememberDataset(row.id, row.original_filename);
                        navigate(`/datasets/${row.id}`);
                      }}
                    >
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-3 min-w-0">
                          <span className="h-9 w-9 rounded-lg bg-bg-soft border border-line inline-flex items-center justify-center text-brand shrink-0">
                            <IconDoc />
                          </span>
                          <div className="min-w-0">
                            <Link
                              to={`/datasets/${row.id}`}
                              onClick={(e) => {
                                e.stopPropagation();
                                rememberDataset(row.id, row.original_filename);
                              }}
                              className="block font-medium text-ink truncate max-w-[280px] rounded hover:text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/60"
                            >
                              {row.original_filename}
                            </Link>
                            <div className="text-[11px] text-ink-faint font-mono truncate max-w-[280px]">
                              {row.id}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="px-5 py-3.5">
                        <span className="badge uppercase font-mono text-[10px] tracking-wider">
                          {row.file_format}
                        </span>
                      </td>
                      <td className="px-5 py-3.5 text-ink num">{fmtInt(row.row_count)}</td>
                      <td className="px-5 py-3.5 text-ink num">{fmtInt(row.column_count)}</td>
                      <td className="px-5 py-3.5 text-ink-muted num">{fmtBytes(row.file_size)}</td>
                      <td className="px-5 py-3.5">
                        <StatusBadge value={row.status} />
                      </td>
                      <td className="px-5 py-3.5 text-ink-muted text-xs whitespace-nowrap">
                        {fmtRelative(row.created_at)}
                      </td>
                      <td className="px-5 py-3.5 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
                          <Link
                            to={`/datasets/${row.id}`}
                            onClick={() => rememberDataset(row.id, row.original_filename)}
                            className="btn-xs rounded-md border border-line bg-bg-soft text-ink-muted hover:text-ink hover:border-brand-muted transition-colors"
                          >
                            Profile
                          </Link>
                          {row.status === "validated" && (
                            <Link
                              to={`/datasets/${row.id}/analysis`}
                              onClick={() => rememberDataset(row.id, row.original_filename)}
                              className="btn-xs rounded-md border border-brand-muted/60 bg-brand-soft text-brand hover:bg-brand-muted/30 transition-colors"
                            >
                              Analyze
                            </Link>
                          )}
                          <button
                            onClick={() => deleteRow(row.id)}
                            className="text-xs text-ink-faint hover:text-bad transition-colors disabled:opacity-40 px-1.5 py-1"
                            disabled={deletingId === row.id}
                            aria-label={`Delete ${row.original_filename}`}
                          >
                            {deletingId === row.id ? "Deleting…" : "Delete"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {filtered && filtered.length === 0 && (
                <div className="p-8 text-center text-sm text-ink-muted">
                  No datasets match your search or status filter.
                </div>
              )}
            </div>
          </>
        )}
      </Card>
    </div>
  );
}

function SummaryTile({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: "brand" | "good";
}) {
  return (
    <div className="px-4 py-3.5">
      <div className="text-xs font-medium text-ink-muted">{label}</div>
      <div
        className={clsx(
          "mt-1 text-2xl font-mono font-medium tabular-nums",
          tone === "brand" ? "text-brand" : tone === "good" ? "text-good" : "text-ink",
        )}
      >
        {value}
      </div>
      {hint && <div className="mt-1 text-[11px] text-ink-faint">{hint}</div>}
    </div>
  );
}

function IconDoc() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4">
      <path
        d="M14 3v4a1 1 0 0 0 1 1h4M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

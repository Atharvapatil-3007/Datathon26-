import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Card } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { Button } from "@/components/ui/Button";
import { ErrorBanner, ProgressLoader } from "@/components/ui/States";
import { SelfAnalysisView } from "@/components/analysis/SelfAnalysisView";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { api, ApiError } from "@/lib/api";
import { rememberAnalysis, rememberDataset } from "@/lib/assistantContext";
import type {
  AnalysisResult,
  BusinessDomainDescriptor,
  ColumnMappingItem,
  DatasetSummary,
} from "@/lib/types";

export default function SelfAnalysisPage() {
  const { datasetId = "" } = useParams();
  const [dataset, setDataset] = useState<DatasetSummary | null>(null);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [phase, setPhase] = useState<"loading-dataset" | "analyzing" | "done">(
    "loading-dataset",
  );
  const [domains, setDomains] = useState<BusinessDomainDescriptor[]>([]);
  const [selectedDomain, setSelectedDomain] = useState<string>("");
  const [selectedSubcategory, setSelectedSubcategory] = useState<string>("");
  const [showMapping, setShowMapping] = useState(false);
  const [mappingDraft, setMappingDraft] = useState<Record<string, string | null>>({});
  const [availableFields, setAvailableFields] = useState<
    Array<{ field_id: string; display_name: string; data_type: string; required: boolean }>
  >([]);

  const runAnalysis = useCallback(
    async (
      dsId: string,
      displayName: string,
      opts?: {
        business_domain?: string;
        business_subcategory?: string;
        mapping_overrides?: Record<string, string | null>;
      },
      signal?: AbortSignal,
    ) => {
      setError(null);
      setPhase("analyzing");
      const analysis = await api.runSelfAnalysis(dsId, displayName, signal, opts);
      setResult(analysis);
      rememberAnalysis("self_analysis", analysis);
      if (analysis.domain_analysis?.domain) {
        setSelectedDomain(analysis.domain_analysis.domain);
        if (analysis.domain_analysis.subcategory) {
          setSelectedSubcategory(analysis.domain_analysis.subcategory);
        }
      }
      setPhase("done");
    },
    [],
  );

  useEffect(() => {
    if (!datasetId) return;
    const ctrl = new AbortController();
    (async () => {
      try {
        setError(null);
        setPhase("loading-dataset");
        const [ds, domRes] = await Promise.all([
          api.getDataset(datasetId, ctrl.signal),
          api.getDomains(ctrl.signal).catch(() => ({ domains: [] })),
        ]);
        setDataset(ds);
        setDomains(domRes.domains);
        rememberDataset(ds.id, ds.original_filename);

        const metaDomain = (ds.metadata?.business_domain as string | undefined) || "";
        const metaSub = (ds.metadata?.business_subcategory as string | undefined) || "";
        if (metaDomain) setSelectedDomain(metaDomain);
        if (metaSub) setSelectedSubcategory(metaSub);

        await runAnalysis(
          datasetId,
          ds.original_filename,
          metaDomain
            ? {
                business_domain: metaDomain,
                business_subcategory: metaSub || undefined,
              }
            : undefined,
          ctrl.signal,
        );
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        setError(err instanceof ApiError ? err.message : (err as Error).message);
      }
    })();
    return () => ctrl.abort();
  }, [datasetId, runAnalysis]);

  async function applyDomainChange(nextDomain: string, nextSub: string) {
    if (!dataset) return;
    setSelectedDomain(nextDomain);
    setSelectedSubcategory(nextSub);
    try {
      await api.updateDatasetDomain(dataset.id, nextDomain, nextSub || undefined);
      await runAnalysis(dataset.id, dataset.original_filename, {
        business_domain: nextDomain,
        business_subcategory: nextSub || undefined,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : (err as Error).message);
    }
  }

  async function openMappingEditor() {
    if (!dataset) return;
    try {
      const res = await api.getDatasetMapping(dataset.id, selectedDomain || undefined);
      setAvailableFields(res.available_fields);
      const draft: Record<string, string | null> = {};
      res.mapping.mappings.forEach((m) => {
        draft[m.source_column] = m.canonical_field;
      });
      setMappingDraft(draft);
      setShowMapping(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : (err as Error).message);
    }
  }

  async function saveMappingAndRerun() {
    if (!dataset) return;
    try {
      await api.updateDatasetMapping(dataset.id, mappingDraft, selectedDomain || undefined);
      setShowMapping(false);
      await runAnalysis(dataset.id, dataset.original_filename, {
        business_domain: selectedDomain || undefined,
        business_subcategory: selectedSubcategory || undefined,
        mapping_overrides: mappingDraft,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : (err as Error).message);
    }
  }

  const activeDom = domains.find((d) => d.domain_id === selectedDomain);
  const subs = activeDom?.subcategories ?? [];
  const mappingItems: ColumnMappingItem[] = result?.domain_analysis?.mapping?.mappings ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        crumbs={[
          { label: "Datasets", to: "/datasets" },
          {
            label: dataset?.original_filename ?? "Dataset",
            to: `/datasets/${datasetId}`,
          },
          { label: "Analysis", to: `/datasets/${datasetId}/analysis` },
          { label: "Self analysis" },
        ]}
        eyebrow="Phase 3 · Self analysis"
        title="Financial intelligence"
        subtitle={
          dataset
            ? `Standalone financial health, ratios, trends and strategic assessment for ${dataset.original_filename}.`
            : "Building your financial intelligence report."
        }
        actions={
          <Link to={`/datasets/${datasetId}/analysis`}>
            <Button size="sm">Switch mode</Button>
          </Link>
        }
      />

      {error && <ErrorBanner title="Analysis failed" detail={error} />}

      {!result && !error && (
        <Card>
          <ProgressLoader
            title="Building financial intelligence"
            done={
              phase === "analyzing"
                ? ["Dataset loaded"]
                : []
            }
            current={
              phase === "loading-dataset"
                ? "Loading dataset"
                : "Extracting metrics, computing ratios, scoring health"
            }
            upcoming={
              phase === "loading-dataset"
                ? [
                    "Extract financial metrics",
                    "Compute ratios",
                    "Score financial health",
                    "Generate insights",
                  ]
                : ["Score financial health", "Generate insights"]
            }
          />
        </Card>
      )}

      {result && (
        <>
          {/* Industry Domain & Intelligent Mapping Controls */}
          <Card eyebrow="Industry configuration" title="Business Domain & Column Mapping">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
              <label className="flex flex-col gap-1">
                <span className="label">Business Domain</span>
                <select
                  className="input text-xs"
                  value={selectedDomain}
                  onChange={(e) => void applyDomainChange(e.target.value, "")}
                >
                  {domains.map((d) => (
                    <option key={d.domain_id} value={d.domain_id}>
                      {d.display_name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex flex-col gap-1">
                <span className="label">Subcategory</span>
                <select
                  className="input text-xs"
                  value={selectedSubcategory}
                  disabled={subs.length === 0}
                  onChange={(e) => void applyDomainChange(selectedDomain, e.target.value)}
                >
                  <option value="">All / General</option>
                  {subs.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </label>

              <div className="flex items-center gap-2">
                <Button size="sm" onClick={() => void openMappingEditor()}>
                  {result.domain_analysis?.mapping?.needs_confirmation
                    ? "Review Ambiguous Mappings"
                    : "Edit Column Mapping"}
                </Button>
              </div>
            </div>

            {showMapping && mappingItems.length > 0 && (
              <div className="mt-4 pt-4 border-t border-line space-y-3">
                <div className="text-xs text-ink-muted">
                  Confirm or adjust how your uploaded columns map to {activeDom?.display_name ?? selectedDomain} financial fields:
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {mappingItems.map((m) => (
                    <div
                      key={m.source_column}
                      className="flex items-center justify-between gap-2 rounded-lg border border-line bg-bg-soft p-2.5 text-xs"
                    >
                      <div className="min-w-0">
                        <div className="font-mono text-ink truncate">{m.source_column}</div>
                        <div className="text-[10px] text-ink-faint">
                          {m.status} · {(m.confidence * 100).toFixed(0)}%
                        </div>
                      </div>
                      <select
                        className="input text-xs max-w-[210px]"
                        value={mappingDraft[m.source_column] ?? ""}
                        onChange={(e) =>
                          setMappingDraft((prev) => ({
                            ...prev,
                            [m.source_column]: e.target.value || null,
                          }))
                        }
                      >
                        <option value="">— Unmapped —</option>
                        {availableFields.map((f) => (
                          <option key={f.field_id} value={f.field_id}>
                            {f.display_name}
                          </option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
                <div className="flex items-center gap-2">
                  <Button size="sm" variant="primary" onClick={() => void saveMappingAndRerun()}>
                    Save Mappings &amp; Re-analyze
                  </Button>
                  <Button size="sm" onClick={() => setShowMapping(false)}>
                    Cancel
                  </Button>
                </div>
              </div>
            )}
          </Card>

          <SelfAnalysisView result={result} datasetId={datasetId} />

          <ChatPanel
            datasetId={datasetId}
            datasetName={dataset?.original_filename}
            analysisMode="self_analysis"
            businessDomain={selectedDomain || undefined}
          />
        </>
      )}
    </div>
  );
}

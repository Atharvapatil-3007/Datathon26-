import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Card } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { LinkButton } from "@/components/ui/Button";
import { ErrorBanner, InfoBanner, ProgressLoader } from "@/components/ui/States";
import { useDomainSave } from "@/components/analysis/useDomainSave";
import { SelfAnalysisView } from "@/components/analysis/SelfAnalysisView";
import { DomainSelectorCard } from "@/components/analysis/DomainSelectorCard";
import { AskAI } from "@/components/chat/AskAI";
import { api, ApiError } from "@/lib/api";
import { loadDomainCatalog, useDomainCatalog } from "@/lib/domainCatalog";
import { rememberAnalysis, rememberDataset } from "@/lib/assistantContext";
import { resolveInitialDomain, setStoredDomainSelection } from "@/lib/domainSelection";
import type {
  AnalysisResult,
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
  const { domains, status: domainsStatus, retry: retryDomains } = useDomainCatalog();
  const [selectedDomain, setSelectedDomain] = useState<string>("");
  const [selectedSubcategory, setSelectedSubcategory] = useState<string>("");
  const [loadAttempt, setLoadAttempt] = useState(0);
  const domainSave = useDomainSave();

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
        const sub = analysis.domain_analysis.subcategory ?? "";
        if (sub) setSelectedSubcategory(sub);
        setStoredDomainSelection(dsId, analysis.domain_analysis.domain, sub);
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
        // The domain catalog loads alongside; it never rejects (see domainCatalog.ts).
        const [ds] = await Promise.all([api.getDataset(datasetId, ctrl.signal), loadDomainCatalog()]);
        setDataset(ds);
        rememberDataset(ds.id, ds.original_filename);

        const init = resolveInitialDomain(ds);
        if (init.domain) setSelectedDomain(init.domain);
        if (init.subcategory) setSelectedSubcategory(init.subcategory);

        await runAnalysis(
          datasetId,
          ds.original_filename,
          init.domain
            ? {
                business_domain: init.domain,
                business_subcategory: init.subcategory || undefined,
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
  }, [datasetId, runAnalysis, loadAttempt]);

  /** Re-run after a failure: reload everything if the dataset never loaded. */
  function retry() {
    setError(null);
    if (!dataset) {
      setLoadAttempt((n) => n + 1);
      return;
    }
    setResult(null);
    runAnalysis(dataset.id, dataset.original_filename, {
      business_domain: selectedDomain || undefined,
      business_subcategory: selectedSubcategory || undefined,
    }).catch((err) => setError(err instanceof ApiError ? err.message : (err as Error).message));
  }

  async function applyDomainChange(nextDomain: string, nextSub: string) {
    if (!dataset) return;
    setSelectedDomain(nextDomain);
    setSelectedSubcategory(nextSub);
    setStoredDomainSelection(dataset.id, nextDomain, nextSub);
    setResult(null);
    // Saving the choice is best-effort: a failed save is reported on its own
    // and must not block (or be mistaken for) a failed analysis.
    void domainSave.save(dataset.id, nextDomain, nextSub);
    try {
      await runAnalysis(dataset.id, dataset.original_filename, {
        business_domain: nextDomain,
        business_subcategory: nextSub || undefined,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : (err as Error).message);
    }
  }

  async function handleMappingSaved(_key: string, _dsId: string, overrides: Record<string, string | null>) {
    if (!dataset) return;
    try {
      await runAnalysis(dataset.id, dataset.original_filename, {
        business_domain: selectedDomain || undefined,
        business_subcategory: selectedSubcategory || undefined,
        mapping_overrides: overrides,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : (err as Error).message);
    }
  }

  const selfDomainData =
    result?.domain_analysis && !("analysis_mode" in result.domain_analysis)
      ? result.domain_analysis
      : null;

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
          <div className="flex items-center gap-2">
            {result && (
              <AskAI
                datasetId={datasetId}
                datasetName={dataset?.original_filename}
                analysisMode="self_analysis"
                businessDomain={selectedDomain || undefined}
              />
            )}
            <LinkButton to={`/datasets/${datasetId}/analysis`} size="sm">
              Switch mode
            </LinkButton>
          </div>
        }
      />

      {domainSave.notice}
      {error && (
        <ErrorBanner
          title={dataset ? "Analysis failed" : "Couldn't load this dataset"}
          detail={error}
          onRetry={retry}
        />
      )}

      {result && phase === "analyzing" && !error && (
        <InfoBanner>
          <span role="status">Re-running the analysis with your changes… the report below updates when it's done.</span>
        </InfoBanner>
      )}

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
          <details
            className="group rounded-xl border border-line bg-bg-soft"
            open={Boolean(selfDomainData?.mapping?.needs_confirmation)}
          >
            <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 text-sm">
              <span className="text-[11px] font-medium uppercase tracking-wider text-ink-faint">Industry settings</span>
              <span className="font-medium text-ink">
                {domains.find((d) => d.domain_id === selectedDomain)?.display_name ?? "Auto-detected"}
              </span>
              {selectedSubcategory && (
                <span className="text-ink-muted">
                  · {domains.find((d) => d.domain_id === selectedDomain)?.subcategories.find((s) => s.id === selectedSubcategory)?.name ?? selectedSubcategory}
                </span>
              )}
              {selfDomainData?.mapping?.needs_confirmation && (
                <span className="rounded-full border border-warn/40 bg-warn-soft px-2 py-0.5 text-[11px] text-warn">Mapping needs review</span>
              )}
              <span className="ml-auto text-xs text-ink-muted group-open:hidden">Change industry or column mapping ›</span>
              <span className="ml-auto hidden text-xs text-ink-muted group-open:inline">Hide</span>
            </summary>
            <div className="border-t border-line p-3">
          <DomainSelectorCard
            domains={domains}
            domainsStatus={domainsStatus}
            onRetryDomains={retryDomains}
            selectedDomain={selectedDomain}
            selectedSubcategory={selectedSubcategory}
            onDomainChange={(dom, sub) => void applyDomainChange(dom, sub)}
            detectDatasetId={datasetId}
            mappingTargets={
              dataset
                ? [
                    {
                      key: "primary",
                      label: dataset.original_filename,
                      datasetId: dataset.id,
                      needsConfirmation: selfDomainData?.mapping?.needs_confirmation,
                    },
                  ]
                : []
            }
            onMappingSaved={(key, dsId, overrides) => void handleMappingSaved(key, dsId, overrides)}
          />
            </div>
          </details>

          <SelfAnalysisView result={result} datasetId={datasetId} />

        </>
      )}
    </div>
  );
}

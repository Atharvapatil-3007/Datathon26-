import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Card } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { Button } from "@/components/ui/Button";
import { ErrorBanner, ProgressLoader } from "@/components/ui/States";
import { SelfAnalysisView } from "@/components/analysis/SelfAnalysisView";
import { DomainSelectorCard } from "@/components/analysis/DomainSelectorCard";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { api, ApiError } from "@/lib/api";
import { rememberAnalysis, rememberDataset } from "@/lib/assistantContext";
import { resolveInitialDomain, setStoredDomainSelection } from "@/lib/domainSelection";
import type {
  AnalysisResult,
  BusinessDomainDescriptor,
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
        const [ds, domRes] = await Promise.all([
          api.getDataset(datasetId, ctrl.signal),
          api.getDomains(ctrl.signal).catch(() => ({ domains: [] })),
        ]);
        setDataset(ds);
        setDomains(domRes.domains);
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
  }, [datasetId, runAnalysis]);

  async function applyDomainChange(nextDomain: string, nextSub: string) {
    if (!dataset) return;
    setSelectedDomain(nextDomain);
    setSelectedSubcategory(nextSub);
    setStoredDomainSelection(dataset.id, nextDomain, nextSub);
    setResult(null);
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
          <DomainSelectorCard
            domains={domains}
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

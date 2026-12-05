import { useCallback, useEffect, useState } from "react";
import { YourCompanyCard } from "@/components/analysis/YourCompanyCard";
import { useDomainSave } from "@/components/analysis/useDomainSave";
import { useParams } from "react-router-dom";
import { Card } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { Button, LinkButton } from "@/components/ui/Button";
import { InlineDatasetInput } from "@/components/InlineDatasetInput";
import { ErrorBanner, ProgressLoader } from "@/components/ui/States";
import { DomainSelectorCard, type MappingTarget } from "@/components/analysis/DomainSelectorCard";
import { BenchmarkAnalysisView } from "@/components/analysis/BenchmarkAnalysisView";
import { AskAI } from "@/components/chat/AskAI";
import { api, ApiError } from "@/lib/api";
import { loadDomainCatalog, useDomainCatalog } from "@/lib/domainCatalog";
import { rememberAnalysis, rememberDataset } from "@/lib/assistantContext";
import { resolveInitialDomain, setStoredDomainSelection } from "@/lib/domainSelection";
import type {
  AnalysisResult,
  BenchmarkDomainAnalysisPayload,
  DatasetSummary,
} from "@/lib/types";

export default function BenchmarkAnalysisPage() {
  const { datasetId = "" } = useParams();
  const [dataset, setDataset] = useState<DatasetSummary | null>(null);
  const [competitor, setCompetitor] = useState<DatasetSummary | null>(null);
  const [extraCompetitor, setExtraCompetitor] = useState<DatasetSummary | null>(null);
  const [market, setMarket] = useState<DatasetSummary | null>(null);
  // Audit Medium: one dataset must not fill two slots (or be compared with itself).
  const slotIds = [datasetId, competitor?.id, extraCompetitor?.id, market?.id].filter(Boolean);
  const duplicateSlot = new Set(slotIds).size !== slotIds.length;
  const { domains, status: domainsStatus, retry: retryDomains } = useDomainCatalog();
  const [selectedDomain, setSelectedDomain] = useState<string>("");
  const [selectedSubcategory, setSelectedSubcategory] = useState<string>("");
  const [primaryOverrides, setPrimaryOverrides] = useState<Record<string, string | null> | undefined>(undefined);
  const [competitorOverrides, setCompetitorOverrides] = useState<Record<string, string | null> | undefined>(undefined);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const domainSave = useDomainSave();

  useEffect(() => {
    if (!datasetId) return;
    const ctrl = new AbortController();
    setLoadError(null);
    Promise.all([
      api.getDataset(datasetId, ctrl.signal),
      loadDomainCatalog().then((list) => ({ domains: list })),
    ])
      .then(([ds, domRes]) => {
        setDataset(ds);
        rememberDataset(ds.id, ds.original_filename);
        const init = resolveInitialDomain(ds);
        setSelectedDomain(init.domain || domRes.domains[0]?.domain_id || "general_business");
        setSelectedSubcategory(init.subcategory);
      })
      .catch((err) => {
        if ((err as Error).name === "AbortError") return;
        setLoadError(err instanceof ApiError ? err.message : (err as Error).message);
      });
    return () => ctrl.abort();
  }, [datasetId, loadAttempt]);

  const executeBenchmark = useCallback(
    async (
      domOverride?: string,
      subOverride?: string,
      pOver?: Record<string, string | null>,
      cOver?: Record<string, string | null>,
    ) => {
      if (!competitor) return;
      const effDom = domOverride ?? selectedDomain;
      const effSub = subOverride ?? selectedSubcategory;
      setRunning(true);
      setError(null);
      setResult(null);
      try {
        const r = await api.runBenchmarkAnalysis({
          primary_dataset_id: datasetId,
          competitor_dataset_id: competitor.id,
          market_dataset_id: market?.id,
          primary_display_name: dataset?.original_filename,
          competitor_display_name: competitor.original_filename,
          market_display_name: market?.original_filename,
          business_domain: effDom || undefined,
          business_subcategory: effSub || undefined,
          primary_mapping_overrides: pOver ?? primaryOverrides,
          competitor_mapping_overrides: cOver ?? competitorOverrides,
          additional_competitor_dataset_ids: extraCompetitor ? [extraCompetitor.id] : undefined,
        });
        setResult(r);
        rememberAnalysis("competitor_market_benchmark", r);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : (err as Error).message);
      } finally {
        setRunning(false);
      }
    },
    [datasetId, dataset, competitor, extraCompetitor, market, selectedDomain, selectedSubcategory, primaryOverrides, competitorOverrides],
  );

  function handleDomainChange(nextDom: string, nextSub: string) {
    setSelectedDomain(nextDom);
    setSelectedSubcategory(nextSub);
    setStoredDomainSelection(datasetId, nextDom, nextSub);
    setPrimaryOverrides(undefined);
    setCompetitorOverrides(undefined);
    if (datasetId && nextDom) {
      void domainSave.save(datasetId, nextDom, nextSub);
    }
    if (result && competitor) {
      void executeBenchmark(nextDom, nextSub, undefined, undefined);
    } else {
      setResult(null);
    }
  }

  function handleMappingSaved(targetKey: string, _dsId: string, overrides: Record<string, string | null>) {
    if (targetKey === "primary") {
      setPrimaryOverrides(overrides);
      if (result && competitor) void executeBenchmark(undefined, undefined, overrides, competitorOverrides);
    } else {
      setCompetitorOverrides(overrides);
      if (result && competitor) void executeBenchmark(undefined, undefined, primaryOverrides, overrides);
    }
  }

  const benchmarkDomain =
    result?.domain_analysis &&
    "analysis_mode" in result.domain_analysis &&
    result.domain_analysis.analysis_mode === "competitor_market_benchmark"
      ? (result.domain_analysis as BenchmarkDomainAnalysisPayload)
      : null;

  const mappingTargets: MappingTarget[] = [
    ...(dataset
      ? [
          {
            key: "primary",
            label: "Your Company",
            datasetId: dataset.id,
            needsConfirmation: benchmarkDomain?.mapping?.needs_confirmation,
          },
        ]
      : []),
    ...(competitor
      ? [
          {
            key: "competitor",
            label: "Competitor",
            datasetId: competitor.id,
            needsConfirmation: benchmarkDomain?.competitor_mapping?.needs_confirmation,
          },
        ]
      : []),
  ];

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
          { label: "Competitor benchmark" },
        ]}
        eyebrow="Phase 3 · Competitor & market benchmark"
        title="Competitor & market benchmarking"
        subtitle={
          dataset
            ? `Benchmark ${dataset.original_filename} against a competitor and an optional market/industry baseline.`
            : "Compare your company against a competitor and market benchmark."
        }
        actions={
          <div className="flex items-center gap-2">
            {result && (
              <AskAI
                datasetId={datasetId}
                datasetName={dataset?.original_filename}
                analysisMode="competitor_market_benchmark"
                businessDomain={selectedDomain || undefined}
                secondaryDatasetId={competitor?.id ?? result.secondary_entity?.entity_id}
                secondaryDatasetName={competitor?.original_filename ?? result.secondary_entity?.display_name}
                marketDatasetId={market?.id ?? result.market_entity?.entity_id}
                marketDatasetName={market?.original_filename ?? result.market_entity?.display_name}
              />
            )}
            <LinkButton to={`/datasets/${datasetId}/analysis`} size="sm">
              Switch mode
            </LinkButton>
          </div>
        }
      />

      {!running && (
        <DomainSelectorCard
          domains={domains}
          domainsStatus={domainsStatus}
          onRetryDomains={retryDomains}
          selectedDomain={selectedDomain}
          selectedSubcategory={selectedSubcategory}
          onDomainChange={handleDomainChange}
          detectDatasetId={datasetId}
          mappingTargets={mappingTargets}
          onMappingSaved={handleMappingSaved}
          eyebrow="Industry intelligence"
          title="Business Domain & Column Mapping (Applied to Company & Competitor Datasets)"
        />
      )}

      {!result && !running && (
        <Card
          eyebrow="Benchmark setup"
          title="Configure the comparison"
          subtitle="A competitor dataset is required. Add an optional second competitor or a market/industry benchmark dataset."
        >
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <YourCompanyCard dataset={dataset} loadError={loadError} onRetry={() => setLoadAttempt((n) => n + 1)} />
            <InlineDatasetInput
              label="Competitor Dataset"
              hint="Required"
              excludeId={datasetId}
              excludeIds={[extraCompetitor?.id, market?.id]}
              selected={competitor}
              onSelect={setCompetitor}
            />
            <InlineDatasetInput
              label="Additional Competitor Dataset"
              hint="Optional (multi-peer avg)"
              excludeId={datasetId}
              excludeIds={[competitor?.id, market?.id]}
              selected={extraCompetitor}
              onSelect={setExtraCompetitor}
              optional
            />
            <InlineDatasetInput
              label="Market / Industry Benchmark"
              hint="Optional"
              excludeId={datasetId}
              excludeIds={[competitor?.id, extraCompetitor?.id]}
              selected={market}
              onSelect={setMarket}
              optional
            />
          </div>
          <div className="mt-6 pt-4 border-t border-line flex items-center justify-end gap-2">
            {duplicateSlot && (
              <span role="alert" className="mr-auto text-xs text-bad">
                Each slot needs a different dataset. Change the duplicate before running.
              </span>
            )}
            <Button
              variant="primary"
              onClick={() => void executeBenchmark()}
              disabled={!competitor || dataset?.status !== "validated" || duplicateSlot}
              loading={running}
            >
              Run benchmark analysis →
            </Button>
          </div>
        </Card>
      )}

      {domainSave.notice}
      {error && (
        <ErrorBanner
          title="Analysis failed"
          detail={error}
          onRetry={running ? undefined : () => void executeBenchmark()}
          onDismiss={() => setError(null)}
        />
      )}

      {running && (
        <Card>
          <ProgressLoader
            title="Comparing companies"
            done={["Datasets validated", "Aligning metric definitions"]}
            current="Computing gaps and priority matrix"
            upcoming={["Identify strengths & weaknesses", "Generate action plan"]}
          />
        </Card>
      )}

      {result && (
        <>
          <BenchmarkAnalysisView result={result} onReset={() => setResult(null)} />
        </>
      )}
    </div>
  );
}

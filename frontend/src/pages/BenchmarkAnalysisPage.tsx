import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Card } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { Button } from "@/components/ui/Button";
import { InlineDatasetInput } from "@/components/InlineDatasetInput";
import { ErrorBanner, ProgressLoader } from "@/components/ui/States";
import { DomainSelectorCard, type MappingTarget } from "@/components/analysis/DomainSelectorCard";
import { BenchmarkAnalysisView } from "@/components/analysis/BenchmarkAnalysisView";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { api, ApiError } from "@/lib/api";
import { rememberAnalysis, rememberDataset } from "@/lib/assistantContext";
import { resolveInitialDomain, setStoredDomainSelection } from "@/lib/domainSelection";
import type {
  AnalysisResult,
  BenchmarkDomainAnalysisPayload,
  BusinessDomainDescriptor,
  DatasetSummary,
} from "@/lib/types";

export default function BenchmarkAnalysisPage() {
  const { datasetId = "" } = useParams();
  const [dataset, setDataset] = useState<DatasetSummary | null>(null);
  const [competitor, setCompetitor] = useState<DatasetSummary | null>(null);
  const [extraCompetitor, setExtraCompetitor] = useState<DatasetSummary | null>(null);
  const [market, setMarket] = useState<DatasetSummary | null>(null);
  const [domains, setDomains] = useState<BusinessDomainDescriptor[]>([]);
  const [selectedDomain, setSelectedDomain] = useState<string>("");
  const [selectedSubcategory, setSelectedSubcategory] = useState<string>("");
  const [primaryOverrides, setPrimaryOverrides] = useState<Record<string, string | null> | undefined>(undefined);
  const [competitorOverrides, setCompetitorOverrides] = useState<Record<string, string | null> | undefined>(undefined);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    if (!datasetId) return;
    const ctrl = new AbortController();
    Promise.all([
      api.getDataset(datasetId, ctrl.signal),
      api.getDomains(ctrl.signal).catch(() => ({ domains: [] })),
    ])
      .then(([ds, domRes]) => {
        setDataset(ds);
        setDomains(domRes.domains);
        rememberDataset(ds.id, ds.original_filename);
        const init = resolveInitialDomain(ds);
        setSelectedDomain(init.domain || domRes.domains[0]?.domain_id || "general_business");
        setSelectedSubcategory(init.subcategory);
      })
      .catch(() => undefined);
    return () => ctrl.abort();
  }, [datasetId]);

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
      void api.updateDatasetDomain(datasetId, nextDom, nextSub || undefined).catch(() => undefined);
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
          <Link to={`/datasets/${datasetId}/analysis`}>
            <Button size="sm">Switch mode</Button>
          </Link>
        }
      />

      {!running && (
        <DomainSelectorCard
          domains={domains}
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
            <YourCompanyCard dataset={dataset} />
            <InlineDatasetInput
              label="Competitor Dataset"
              hint="Required"
              excludeId={datasetId}
              selected={competitor}
              onSelect={setCompetitor}
            />
            <InlineDatasetInput
              label="Additional Competitor Dataset"
              hint="Optional (multi-peer avg)"
              excludeId={datasetId}
              selected={extraCompetitor}
              onSelect={setExtraCompetitor}
              optional
            />
            <InlineDatasetInput
              label="Market / Industry Benchmark"
              hint="Optional"
              excludeId={datasetId}
              selected={market}
              onSelect={setMarket}
              optional
            />
          </div>
          <div className="mt-6 pt-4 border-t border-line flex items-center justify-end gap-2">
            <Button
              variant="primary"
              onClick={() => void executeBenchmark()}
              disabled={!competitor}
              loading={running}
            >
              Run benchmark analysis →
            </Button>
          </div>
        </Card>
      )}

      {error && <ErrorBanner title="Analysis failed" detail={error} />}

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
          <ChatPanel
            datasetId={datasetId}
            datasetName={dataset?.original_filename}
            analysisMode="competitor_market_benchmark"
            businessDomain={selectedDomain || undefined}
            secondaryDatasetId={competitor?.id ?? result.secondary_entity?.entity_id}
            secondaryDatasetName={competitor?.original_filename ?? result.secondary_entity?.display_name}
            marketDatasetId={market?.id ?? result.market_entity?.entity_id}
            marketDatasetName={market?.original_filename ?? result.market_entity?.display_name}
          />
        </>
      )}
    </div>
  );
}

function YourCompanyCard({ dataset }: { dataset: DatasetSummary | null }) {
  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between">
        <div className="label">Your Company Dataset</div>
        <div className="text-[11px] text-good font-mono">READY</div>
      </div>
      <div className="rounded-xl border border-good/40 bg-good-soft/45 px-4 py-3.5">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-good/20 text-good text-[11px] font-semibold">
            ✓
          </span>
          <div className="text-sm font-semibold text-ink truncate">
            {dataset?.original_filename ?? "Loading…"}
          </div>
        </div>
        <div className="text-[11px] text-ink-muted mt-1.5">
          Validated and profiled through Phase 1 + Phase 2.
        </div>
      </div>
    </div>
  );
}

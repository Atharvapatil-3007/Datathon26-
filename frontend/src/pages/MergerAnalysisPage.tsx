import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import clsx from "clsx";
import { Card } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { Button } from "@/components/ui/Button";
import { InlineDatasetInput } from "@/components/InlineDatasetInput";
import { ErrorBanner, InfoBanner, ProgressLoader } from "@/components/ui/States";
import { DomainSelectorCard, type MappingTarget } from "@/components/analysis/DomainSelectorCard";
import { MergerAnalysisView } from "@/components/analysis/MergerAnalysisView";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { api, ApiError } from "@/lib/api";
import { rememberAnalysis, rememberDataset } from "@/lib/assistantContext";
import { resolveInitialDomain, setStoredDomainSelection } from "@/lib/domainSelection";
import type {
  AnalysisResult,
  BusinessDomainDescriptor,
  DatasetSummary,
  MergerDomainAnalysisPayload,
} from "@/lib/types";

const DEAL_TYPES = [
  {
    value: "merger",
    label: "Merger",
    hint: "Two organisations combine as equals",
  },
  {
    value: "acquisition",
    label: "Acquisition",
    hint: "One company absorbs another",
  },
  {
    value: "partnership",
    label: "Strategic Partnership",
    hint: "Joint operations, separate entities",
  },
] as const;

export default function MergerAnalysisPage() {
  const { datasetId = "" } = useParams();

  const [dataset, setDataset] = useState<DatasetSummary | null>(null);
  const [secondary, setSecondary] = useState<DatasetSummary | null>(null);
  const [dealType, setDealType] = useState<string>("merger");
  const [domains, setDomains] = useState<BusinessDomainDescriptor[]>([]);
  const [selectedDomain, setSelectedDomain] = useState<string>("");
  const [selectedSubcategory, setSelectedSubcategory] = useState<string>("");
  const [primaryOverrides, setPrimaryOverrides] = useState<Record<string, string | null> | undefined>(undefined);
  const [secondaryOverrides, setSecondaryOverrides] = useState<Record<string, string | null> | undefined>(undefined);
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

  const executeMerger = useCallback(
    async (
      domOverride?: string,
      subOverride?: string,
      pOver?: Record<string, string | null>,
      sOver?: Record<string, string | null>,
    ) => {
      if (!secondary) return;
      const effDom = domOverride ?? selectedDomain;
      const effSub = subOverride ?? selectedSubcategory;
      setRunning(true);
      setError(null);
      setResult(null);
      try {
        const r = await api.runMergerAnalysis({
          primary_dataset_id: datasetId,
          secondary_dataset_id: secondary.id,
          deal_type: dealType,
          primary_display_name: dataset?.original_filename,
          secondary_display_name: secondary.original_filename,
          business_domain: effDom || undefined,
          business_subcategory: effSub || undefined,
          primary_mapping_overrides: pOver ?? primaryOverrides,
          secondary_mapping_overrides: sOver ?? secondaryOverrides,
        });
        setResult(r);
        rememberAnalysis("merger_partnership_analysis", r);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : (err as Error).message);
      } finally {
        setRunning(false);
      }
    },
    [datasetId, dataset, secondary, dealType, selectedDomain, selectedSubcategory, primaryOverrides, secondaryOverrides],
  );

  function handleDomainChange(nextDom: string, nextSub: string) {
    setSelectedDomain(nextDom);
    setSelectedSubcategory(nextSub);
    setStoredDomainSelection(datasetId, nextDom, nextSub);
    // Invalidate stale mappings & cached analysis when domain changes
    setPrimaryOverrides(undefined);
    setSecondaryOverrides(undefined);
    if (datasetId && nextDom) {
      void api.updateDatasetDomain(datasetId, nextDom, nextSub || undefined).catch(() => undefined);
    }
    if (result && secondary) {
      void executeMerger(nextDom, nextSub, undefined, undefined);
    } else {
      setResult(null);
    }
  }

  function handleMappingSaved(targetKey: string, _dsId: string, overrides: Record<string, string | null>) {
    if (targetKey === "primary") {
      setPrimaryOverrides(overrides);
      if (result && secondary) void executeMerger(undefined, undefined, overrides, secondaryOverrides);
    } else {
      setSecondaryOverrides(overrides);
      if (result && secondary) void executeMerger(undefined, undefined, primaryOverrides, overrides);
    }
  }

  const mergerDomain =
    result?.domain_analysis &&
    "analysis_mode" in result.domain_analysis &&
    result.domain_analysis.analysis_mode === "merger_partnership_analysis"
      ? (result.domain_analysis as MergerDomainAnalysisPayload)
      : null;

  const mappingTargets: MappingTarget[] = [
    ...(dataset
      ? [
          {
            key: "primary",
            label: "Company A",
            datasetId: dataset.id,
            needsConfirmation: mergerDomain?.mapping?.needs_confirmation,
          },
        ]
      : []),
    ...(secondary
      ? [
          {
            key: "secondary",
            label: "Company B",
            datasetId: secondary.id,
            needsConfirmation: mergerDomain?.secondary_mapping?.needs_confirmation,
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
          { label: "Merger / partnership" },
        ]}
        eyebrow="Phase 3 · Merger analysis"
        title="Merger & partnership analysis"
        subtitle={
          dataset
            ? `${dataset.original_filename} combined with a second company — modeled as a hypothetical scenario, not a forecast.`
            : "Combine two standalone datasets into a hypothetical scenario."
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
          title="Business Domain & Column Mapping (Applied to Company A & B)"
        />
      )}

      {!result && !running && (
        <Card
          eyebrow="Scenario setup"
          title="Configure the combination"
          subtitle="Upload or select the partner company's dataset. It runs through the same validation and profiling pipeline."
        >
          <div className="space-y-6">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <YourCompanyCard dataset={dataset} />
              <InlineDatasetInput
                label="Other Company Dataset"
                hint="Required"
                excludeId={datasetId}
                selected={secondary}
                onSelect={setSecondary}
              />
            </div>
            <div>
              <div className="label mb-2">Deal structure</div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {DEAL_TYPES.map((dt) => (
                  <button
                    key={dt.value}
                    type="button"
                    onClick={() => setDealType(dt.value)}
                    className={clsx(
                      "text-left rounded-xl border px-4 py-3.5 transition-colors",
                      dealType === dt.value
                        ? "border-brand-muted bg-brand-soft shadow-insetTop"
                        : "border-line bg-bg-soft hover:border-brand-muted/40 hover:bg-bg-hover",
                    )}
                  >
                    <div className="text-sm font-semibold text-ink">{dt.label}</div>
                    <div className="text-[11px] text-ink-muted mt-1">
                      {dt.hint}
                    </div>
                  </button>
                ))}
              </div>
            </div>
            <div className="flex items-center justify-end gap-2 pt-2 border-t border-line">
              <Button
                variant="primary"
                onClick={() => void executeMerger()}
                disabled={!secondary}
                loading={running}
              >
                Run merger analysis →
              </Button>
            </div>
          </div>
        </Card>
      )}

      {error && <ErrorBanner title="Analysis failed" detail={error} />}

      {running && (
        <>
          <Card>
            <ProgressLoader
              title="Combining financials"
              done={["Datasets validated", "Metrics extracted"]}
              current="Computing synergies and combined scenario"
              upcoming={["Score financial health", "Assess risks", "Generate insights"]}
            />
          </Card>
          <InfoBanner>
            Combined values are hypothetical scenarios, not forecasts. Every
            derived metric retains its provenance tag.
          </InfoBanner>
        </>
      )}

      {result && (
        <>
          <MergerAnalysisView result={result} onReset={() => setResult(null)} />
          <ChatPanel
            datasetId={datasetId}
            datasetName={dataset?.original_filename}
            analysisMode="merger_partnership_analysis"
            businessDomain={selectedDomain || undefined}
            secondaryDatasetId={secondary?.id ?? result.secondary_entity?.entity_id}
            secondaryDatasetName={secondary?.original_filename ?? result.secondary_entity?.display_name}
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

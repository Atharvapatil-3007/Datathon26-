import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import clsx from "clsx";
import { Card } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorBanner, LoadingState } from "@/components/ui/States";
import { api, ApiError } from "@/lib/api";
import { loadDomainCatalog, useDomainCatalog } from "@/lib/domainCatalog";
import { rememberDataset } from "@/lib/assistantContext";
import { resolveInitialDomain, setStoredDomainSelection } from "@/lib/domainSelection";
import { DomainSelectorCard } from "@/components/analysis/DomainSelectorCard";
import { useDomainSave } from "@/components/analysis/useDomainSave";
import type {
  AnalysisMode,
  AnalysisOption,
  DatasetSummary,
} from "@/lib/types";

type ModeKey = "self" | "merger" | "bench";

const MODE_META: Record<
  ModeKey,
  {
    icon: React.ReactNode;
    gradient: string;
    ring: string;
    accent: string;
    highlights: string[];
    cta: string;
  }
> = {
  self: {
    icon: <IconSelf />,
    gradient: "from-brand/15 via-brand/5 to-transparent",
    ring: "hover:border-brand-muted",
    accent: "text-brand",
    highlights: ["Financial health radar", "Ratios & period trends", "SWOT & strategic insights"],
    cta: "Analyze this company",
  },
  merger: {
    icon: <IconMerger />,
    gradient: "from-info/15 via-info/5 to-transparent",
    ring: "hover:border-info/60",
    accent: "text-info",
    highlights: ["Primary vs secondary vs combined", "Quantified synergies", "Attractiveness & risks"],
    cta: "Model a combination",
  },
  bench: {
    icon: <IconBench />,
    gradient: "from-good/15 via-good/5 to-transparent",
    ring: "hover:border-good/60",
    accent: "text-good",
    highlights: ["Head-to-head variance", "Priority gap matrix", "Benchmark closing targets"],
    cta: "Benchmark performance",
  },
};

export default function AnalysisPickerPage() {
  const { datasetId = "" } = useParams();
  const navigate = useNavigate();

  const [dataset, setDataset] = useState<DatasetSummary | null>(null);
  const [options, setOptions] = useState<AnalysisOption[] | null>(null);
  const { domains, status: domainsStatus, retry: retryDomains } = useDomainCatalog();
  const [selectedDomain, setSelectedDomain] = useState<string>("");
  const [selectedSubcategory, setSelectedSubcategory] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const retryLoad = () => {
    setError(null);
    setLoadAttempt((n) => n + 1);
  };
  const domainSave = useDomainSave();

  useEffect(() => {
    if (!datasetId) return;
    const ctrl = new AbortController();
    (async () => {
      try {
        const [ds, opts, domRes] = await Promise.all([
          api.getDataset(datasetId, ctrl.signal),
          api.getAnalysisOptions(ctrl.signal),
          loadDomainCatalog().then((list) => ({ domains: list })),
        ]);
        setDataset(ds);
        rememberDataset(ds.id, ds.original_filename);
        setOptions(opts.modes);
        const init = resolveInitialDomain(ds);
        setSelectedDomain(init.domain || domRes.domains[0]?.domain_id || "general_business");
        setSelectedSubcategory(init.subcategory);
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        setError(err instanceof ApiError ? err.message : (err as Error).message);
      }
    })();
    return () => ctrl.abort();
  }, [datasetId, loadAttempt]);

  function handleDomainChange(nextDom: string, nextSub: string) {
    setSelectedDomain(nextDom);
    setSelectedSubcategory(nextSub);
    setStoredDomainSelection(datasetId, nextDom, nextSub);
    if (datasetId && nextDom) {
      void domainSave.save(datasetId, nextDom, nextSub);
    }
  }

  function pick(mode: AnalysisMode) {
    if (mode === "self_analysis") {
      navigate(`/datasets/${datasetId}/analysis/self`);
    } else if (mode === "merger_partnership_analysis") {
      navigate(`/datasets/${datasetId}/analysis/merger`);
    } else if (mode === "competitor_market_benchmark") {
      navigate(`/datasets/${datasetId}/analysis/benchmark`);
    }
  }

  return (
    <div className="analytical-canvas space-y-8">
      <PageHeader
        crumbs={[
          { label: "Datasets", to: "/datasets" },
          {
            label: dataset?.original_filename ?? "Dataset",
            to: `/datasets/${datasetId}`,
          },
          { label: "Analysis" },
        ]}
        eyebrow="Phase 3 · Financial intelligence"
        title="Choose your analysis pipeline"
        subtitle={
          dataset
            ? `Target dataset: ${dataset.original_filename}. Select a financial reasoning mode — each executes on demand with full provenance.`
            : "Select one of three analytical pipelines to run against this dataset."
        }
      />

      {domainSave.notice}
      {error && <ErrorBanner title="Couldn't load options" detail={error} onRetry={retryLoad} />}
      {!options && !error && <LoadingState message="Preparing analysis pipelines…" />}

      {options && (
        <DomainSelectorCard
          domains={domains}
          domainsStatus={domainsStatus}
          onRetryDomains={retryDomains}
          selectedDomain={selectedDomain}
          selectedSubcategory={selectedSubcategory}
          onDomainChange={handleDomainChange}
          detectDatasetId={datasetId}
          eyebrow="Step 1 · Industry Intelligence"
          title="Select Business Domain (shared across all modes)"
          compact
        />
      )}

      {options && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          {options.map((opt) => (
            <ModeCard key={opt.mode} option={opt} onClick={() => pick(opt.mode)} />
          ))}
        </div>
      )}

      {options && <TrustNotes datasetId={datasetId} />}
    </div>
  );
}

function ModeCard({
  option,
  onClick,
}: {
  option: AnalysisOption;
  onClick: () => void;
}) {
  const key: ModeKey =
    option.mode === "self_analysis"
      ? "self"
      : option.mode === "merger_partnership_analysis"
        ? "merger"
        : "bench";
  const meta = MODE_META[key];

  return (
    <button
      onClick={onClick}
      className={clsx(
        "group relative text-left rounded-2xl bg-bg-card border border-line shadow-card overflow-hidden transition-colors duration-150 flex flex-col",
        "hover:bg-bg-elev",
        meta.ring,
      )}
    >
      <div
        className={clsx(
          "absolute inset-0 opacity-70 bg-gradient-to-br pointer-events-none",
          meta.gradient,
        )}
        aria-hidden
      />

      <div className="relative p-6 flex-1 flex flex-col">
        <div className="flex items-center justify-between">
          <div
            className={clsx(
              "inline-flex h-11 w-11 items-center justify-center rounded-xl bg-bg-soft border border-line",
              meta.accent,
            )}
          >
            {meta.icon}
          </div>
          <span className="chip font-mono text-[10px]">
            {option.requires.length === 1
              ? "1 dataset"
              : `${option.requires.length} datasets`}
          </span>
        </div>

        <h3 className="mt-5 text-lg font-display font-semibold text-ink text-balance">
          {option.title}
        </h3>
        <p className="mt-2 text-sm text-ink-muted leading-relaxed">
          {option.description}
        </p>

        <div className="mt-5 space-y-1.5 flex-1">
          {meta.highlights.map((h) => (
            <div key={h} className="flex items-center gap-2 text-xs text-ink-muted">
              <span className={clsx("inline-block h-1.5 w-1.5 rounded-full bg-current", meta.accent)} />
              <span>{h}</span>
            </div>
          ))}
        </div>

        <div className="mt-6 flex items-center justify-between border-t border-line pt-4">
          <span className={clsx("text-sm font-medium", meta.accent)}>
            {meta.cta}
          </span>
          <span
            className={clsx(
              "inline-flex h-8 w-8 items-center justify-center rounded-full border border-line bg-bg-soft transition-transform",
              "group-hover:translate-x-0.5",
              meta.accent,
            )}
          >
            <IconArrow />
          </span>
        </div>
      </div>
    </button>
  );
}

function TrustNotes({ datasetId }: { datasetId: string }) {
  const items = [
    {
      title: "Provenance-first",
      body: "Every metric is labeled REPORTED, CALCULATED, ESTIMATED or SCENARIO so you always trace what came from raw data.",
    },
    {
      title: "Hypothetical scenarios",
      body: "Merger and benchmark outputs represent structured analytical comparisons — never fabricated projections.",
    },
    {
      title: "Actionable gap targets",
      body: "Benchmarking ranks gaps by priority and surfaces near-term and benchmark targets for investigation.",
    },
  ];

  return (
    <Card
      eyebrow="Methodology"
      title="Analytical guardrails"
      subtitle="Standards enforced across all three pipelines."
      bodyClassName="p-0"
    >
      <div className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-line">
        {items.map((it) => (
          <div key={it.title} className="p-5">
            <div className="text-sm font-display font-semibold text-ink">{it.title}</div>
            <p className="mt-1.5 text-xs text-ink-muted leading-relaxed">{it.body}</p>
          </div>
        ))}
      </div>
      <div className="px-5 py-3 border-t border-line bg-bg-soft/50 flex items-center justify-end">
        <Link
          to={`/datasets/${datasetId}`}
          className="text-xs text-ink-muted hover:text-ink transition-colors"
        >
          ← Back to dataset dashboard
        </Link>
      </div>
    </Card>
  );
}

function IconSelf() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-6 w-6">
      <path
        d="M4 20V4M4 20h16M8 16V9M12 16V6M16 16v-3M20 16v-5"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  );
}

function IconMerger() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-6 w-6">
      <circle cx="9" cy="12" r="5" stroke="currentColor" strokeWidth="1.5" />
      <circle cx="15" cy="12" r="5" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

function IconBench() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-6 w-6">
      <circle cx="12" cy="12" r="8" stroke="currentColor" strokeWidth="1.5" />
      <circle cx="12" cy="12" r="4" stroke="currentColor" strokeWidth="1.5" />
      <circle cx="12" cy="12" r="1.4" fill="currentColor" />
      <path d="M12 4v2M12 18v2M4 12h2M18 12h2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

function IconArrow() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4">
      <path
        d="M5 12h14m0 0-5-5m5 5-5 5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

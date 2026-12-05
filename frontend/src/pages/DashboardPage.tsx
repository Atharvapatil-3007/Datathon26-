import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { Card } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { Button, LinkButton } from "@/components/ui/Button";
import { ErrorBanner, InfoBanner, WarningBanner } from "@/components/ui/States";
import { Tabs, TabItem, TabPanel } from "@/components/ui/Tabs";
import { PageSkeleton, MetricSkeletonRow } from "@/components/ui/Skeleton";
import { GradeBadge } from "@/components/ui/Badges";
import { ScoreRing } from "@/components/ui/ScoreRing";
import { api, ApiError } from "@/lib/api";
import { fmtBytes, fmtInt, fmtPercent } from "@/lib/format";
import { rememberDataset } from "@/lib/assistantContext";
import { AskAI } from "@/components/chat/AskAI";
import type { DatasetSummary, ProfilingResult } from "@/lib/types";

import { OverviewSection } from "@/components/dashboard/OverviewSection";
import { QualitySection } from "@/components/dashboard/QualitySection";
import { ColumnProfileTable } from "@/components/dashboard/ColumnProfileTable";
import { MissingSection } from "@/components/dashboard/MissingSection";
import { DuplicatesSection } from "@/components/dashboard/DuplicatesSection";
import { CardinalitySection } from "@/components/dashboard/CardinalitySection";
import { StatisticsSection } from "@/components/dashboard/StatisticsSection";
import { DistributionsSection } from "@/components/dashboard/DistributionsSection";
import { CorrelationsSection } from "@/components/dashboard/CorrelationsSection";
import { OutliersSection } from "@/components/dashboard/OutliersSection";

type TabId =
  | "overview"
  | "quality"
  | "columns"
  | "distributions"
  | "correlations"
  | "outliers";

export default function DashboardPage() {
  const { datasetId = "" } = useParams();
  const [dataset, setDataset] = useState<DatasetSummary | null>(null);
  const [profile, setProfile] = useState<ProfilingResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const retryLoad = () => {
    setError(null);
    setLoadAttempt((n) => n + 1);
  };
  const [reprofiling, setReprofiling] = useState(false);
  const [tab, setTab] = useState<TabId>("overview");

  useEffect(() => {
    if (!datasetId) return;
    const ctrl = new AbortController();
    (async () => {
      try {
        setError(null);
        const summary = await api.getDataset(datasetId, ctrl.signal);
        setDataset(summary);
        rememberDataset(summary.id, summary.original_filename);
        if (summary.profile) {
          setProfile(summary.profile);
        } else {
          const p = await api.getProfile(datasetId, ctrl.signal);
          setProfile(p.profile);
        }
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        setError(err instanceof ApiError ? err.message : (err as Error).message);
      }
    })();
    return () => ctrl.abort();
  }, [datasetId, loadAttempt]);

  async function reprofile() {
    setReprofiling(true);
    setError(null);
    try {
      const p = await api.reprofile(datasetId);
      setProfile(p.profile);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : (err as Error).message);
    } finally {
      setReprofiling(false);
    }
  }

  const outlierColCount = useMemo(
    () =>
      profile
        ? profile.column_profiles.filter((c) => c.outliers && c.outliers.count > 0).length
        : 0,
    [profile],
  );

  const tabs = useMemo<TabItem<TabId>[]>(
    () => [
      { id: "overview", label: "Overview" },
      {
        id: "quality",
        label: "Data quality",
        hint: profile ? `${profile.quality.overall_score.toFixed(0)}` : undefined,
      },
      {
        id: "columns",
        label: "Columns",
        hint: profile ? String(profile.column_profiles.length) : undefined,
      },
      { id: "distributions", label: "Distributions" },
      {
        id: "correlations",
        label: "Correlations",
        hint: profile && profile.correlations.columns.length > 0 ? String(profile.correlations.columns.length) : undefined,
      },
      {
        id: "outliers",
        label: "Outliers",
        hint: profile && outlierColCount > 0 ? String(outlierColCount) : undefined,
      },
    ],
    [profile, outlierColCount],
  );

  if (!datasetId) return null;

  if (error) {
    return (
      <div className="space-y-4">
        <PageHeader
          crumbs={[{ label: "Datasets", to: "/datasets" }]}
          title="Dataset"
        />
        <ErrorBanner title="Could not load dashboard" detail={error} onRetry={retryLoad} />
      </div>
    );
  }

  if (!dataset) {
    return <PageSkeleton />;
  }

  return (
    <div className="dashboard-canvas space-y-6">
      <PageHeader
        crumbs={[
          { label: "Datasets", to: "/datasets" },
          { label: dataset.original_filename },
        ]}
        eyebrow="Phase 2 · Dataset intelligence"
        title={dataset.original_filename}
        subtitle="Automated structural profiling, quality telemetry, distributions, correlations and anomaly detection."
        actions={
          <>
            {profile && (
              <AskAI datasetId={datasetId} datasetName={dataset.original_filename} analysisMode="self_analysis" />
            )}
            <Button onClick={reprofile} loading={reprofiling} disabled={reprofiling}>
              {reprofiling ? "Re-profiling…" : "Re-run profiling"}
            </Button>
            {profile && (
              <LinkButton to={`/datasets/${datasetId}/analysis`} variant="primary">
                Run financial analysis →
              </LinkButton>
            )}
          </>
        }
      />

      <IntelligenceHero dataset={dataset} profile={profile} />

      {!profile ? (
        <Card>
          <InfoBanner>
            Profile is not yet available for this dataset. Click{" "}
            <em>Re-run profiling</em> to generate it now.
          </InfoBanner>
          <div className="mt-4">
            <MetricSkeletonRow />
          </div>
        </Card>
      ) : (
        <>
          {profile.warnings.length > 0 && (
            <WarningBanner>
              <div className="font-medium text-warn mb-1">
                {profile.warnings.length} profiling warning
                {profile.warnings.length > 1 ? "s" : ""}
              </div>
              <ul className="space-y-1">
                {profile.warnings.slice(0, 3).map((w) => (
                  <li key={w}>· {w}</li>
                ))}
                {profile.warnings.length > 3 && (
                  <li className="text-ink-faint">
                    + {profile.warnings.length - 3} more
                  </li>
                )}
              </ul>
            </WarningBanner>
          )}

          <Tabs items={tabs} active={tab} onChange={setTab} />

          <TabPanel id="overview" active={tab === "overview"} className="space-y-6">
            <OverviewSection profile={profile} />
          </TabPanel>

          <TabPanel id="quality" active={tab === "quality"} className="space-y-6">
            <QualitySection profile={profile} />
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <MissingSection profile={profile} />
              <DuplicatesSection profile={profile} />
            </div>
            <CardinalitySection profile={profile} />
          </TabPanel>

          <TabPanel id="columns" active={tab === "columns"}>
            <ColumnProfileTable profile={profile} />
          </TabPanel>

          <TabPanel id="distributions" active={tab === "distributions"} className="space-y-6">
            <DistributionsSection profile={profile} />
            <StatisticsSection profile={profile} />
          </TabPanel>

          <TabPanel id="correlations" active={tab === "correlations"}>
            <CorrelationsSection profile={profile} />
          </TabPanel>

          <TabPanel id="outliers" active={tab === "outliers"}>
            <OutliersSection profile={profile} />
          </TabPanel>

        </>
      )}
    </div>
  );
}

function IntelligenceHero({
  dataset,
  profile,
}: {
  dataset: DatasetSummary;
  profile: ProfilingResult | null;
}) {
  const rows = dataset.row_count ?? profile?.overview.rows ?? null;
  const cols = dataset.column_count ?? profile?.overview.columns ?? null;
  const missingRatio = profile ? profile.missing.missing_ratio : null;

  return (
    <div className="panel-strip grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-line overflow-hidden">
      <div className="lg:col-span-7 p-5 flex flex-col sm:flex-row items-start sm:items-center gap-5">
        <div className="shrink-0">
          {profile ? (
            <ScoreRing
              score={profile.quality.overall_score}
              size="sm"
              grade={profile.quality.grade}
              label="Quality"
            />
          ) : (
            <div className="h-[88px] w-[88px] rounded-full border-4 border-line flex items-center justify-center text-xs font-mono text-ink-faint">
              —
            </div>
          )}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 mb-1.5">
            <span className="eyebrow">Profiler synthesis</span>
            {profile && <GradeBadge value={profile.quality.grade} />}
            <span className="badge font-mono text-[10px] uppercase">
              {dataset.file_format ?? "—"}
            </span>
          </div>
          <p className="text-sm text-ink-muted leading-relaxed line-clamp-3">
            {profile?.summary_text ||
              "Automated summary unavailable until dataset profiling completes."}
          </p>
        </div>
      </div>

      <div className="lg:col-span-5 grid grid-cols-2 divide-x divide-y divide-line">
        <HeroStat
          label="Rows"
          value={fmtInt(rows)}
          sub={fmtBytes(dataset.file_size)}
        />
        <HeroStat
          label="Columns"
          value={fmtInt(cols)}
          sub={
            profile
              ? `${profile.overview.numerical_columns} num · ${profile.overview.categorical_columns} cat`
              : "Data unavailable"
          }
        />
        <HeroStat
          label="Cell completeness"
          value={missingRatio !== null ? fmtPercent(1 - missingRatio) : "—"}
          sub={profile ? `${fmtInt(profile.missing.columns_with_missing)} col(s) w/ nulls` : "Data unavailable"}
          barRatio={missingRatio !== null ? Math.max(0, 1 - missingRatio) : undefined}
          barTone={
            missingRatio === null
              ? undefined
              : missingRatio > 0.15
                ? "bad"
                : missingRatio > 0.02
                  ? "warn"
                  : "good"
          }
        />
        <HeroStat
          label="Engine telemetry"
          value={profile ? `${fmtInt(profile.metadata.profiling_time_ms)} ms` : "—"}
          sub={profile ? `Profiler v${profile.metadata.version}` : "Pending profile"}
        />
      </div>
    </div>
  );
}

function HeroStat({
  label,
  value,
  sub,
  barRatio,
  barTone,
}: {
  label: string;
  value: string;
  sub?: string;
  barRatio?: number;
  barTone?: "good" | "warn" | "bad" | "brand";
}) {
  const barColor =
    barTone === "good"
      ? "bg-good"
      : barTone === "bad"
        ? "bg-bad"
        : barTone === "warn"
          ? "bg-warn"
          : "bg-brand";

  return (
    <div className="px-4 py-3.5 flex flex-col justify-between">
      <div>
        <div className="label">{label}</div>
        <div className="mt-1 text-lg font-mono font-semibold text-ink tabular-nums tracking-tight">
          {value}
        </div>
      </div>
      <div className="mt-2">
        {barRatio !== undefined && (
          <div className="h-1 w-full rounded-full bg-bg-hover overflow-hidden mb-1.5">
            <div
              className={`h-full rounded-full ${barColor}`}
              style={{ width: `${Math.min(100, Math.max(0, barRatio * 100))}%` }}
            />
          </div>
        )}
        {sub && <div className="text-[11px] text-ink-faint truncate">{sub}</div>}
      </div>
    </div>
  );
}

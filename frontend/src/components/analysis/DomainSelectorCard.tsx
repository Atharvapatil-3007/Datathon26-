import { useState } from "react";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { api, ApiError } from "@/lib/api";
import type { DomainCatalogStatus } from "@/lib/domainCatalog";
import type { BusinessDomainDescriptor, ColumnMappingItem } from "@/lib/types";

export interface MappingTarget {
  key: string;
  label: string;
  datasetId: string;
  needsConfirmation?: boolean;
}

export function DomainSelectorCard({
  domains,
  selectedDomain,
  selectedSubcategory,
  onDomainChange,
  mappingTargets = [],
  onMappingSaved,
  detectDatasetId,
  eyebrow = "Industry configuration",
  title = "Business Domain & Column Mapping",
  subtitle,
  compact = false,
  domainsStatus,
  onRetryDomains,
}: {
  domains: BusinessDomainDescriptor[];
  selectedDomain: string;
  selectedSubcategory: string;
  onDomainChange: (domain: string, subcategory: string) => void;
  mappingTargets?: MappingTarget[];
  onMappingSaved?: (targetKey: string, datasetId: string, overrides: Record<string, string | null>) => void;
  detectDatasetId?: string;
  eyebrow?: string;
  title?: string;
  subtitle?: string;
  compact?: boolean;
  /** Catalog state; without it an empty list is treated as still loading. */
  domainsStatus?: DomainCatalogStatus;
  onRetryDomains?: () => void;
}) {
  const [activeTargetKey, setActiveTargetKey] = useState<string | null>(null);
  const [mappingItems, setMappingItems] = useState<ColumnMappingItem[]>([]);
  const [mappingDraft, setMappingDraft] = useState<Record<string, string | null>>({});
  const [availableFields, setAvailableFields] = useState<
    Array<{ field_id: string; display_name: string; data_type: string; required: boolean }>
  >([]);
  const [loadingMapping, setLoadingMapping] = useState(false);
  const [savingMapping, setSavingMapping] = useState(false);
  const [detecting, setDetecting] = useState(false);
  const [detectHint, setDetectHint] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const activeDom = domains.find((d) => d.domain_id === selectedDomain);
  const catalogFailed = domains.length === 0 && domainsStatus === "error";
  const subs = activeDom?.subcategories ?? [];

  async function openMapping(target: MappingTarget) {
    if (activeTargetKey === target.key) {
      setActiveTargetKey(null);
      return;
    }
    setLoadingMapping(true);
    setError(null);
    try {
      const res = await api.getDatasetMapping(target.datasetId, selectedDomain || undefined);
      setAvailableFields(res.available_fields);
      setMappingItems(res.mapping.mappings);
      const draft: Record<string, string | null> = {};
      res.mapping.mappings.forEach((m) => {
        draft[m.source_column] = m.canonical_field;
      });
      setMappingDraft(draft);
      setActiveTargetKey(target.key);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : (err as Error).message);
    } finally {
      setLoadingMapping(false);
    }
  }

  async function saveMapping(target: MappingTarget) {
    setSavingMapping(true);
    setError(null);
    try {
      await api.updateDatasetMapping(target.datasetId, mappingDraft, selectedDomain || undefined);
      setActiveTargetKey(null);
      onMappingSaved?.(target.key, target.datasetId, mappingDraft);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : (err as Error).message);
    } finally {
      setSavingMapping(false);
    }
  }

  async function runAutoDetect() {
    if (!detectDatasetId) return;
    setDetecting(true);
    setError(null);
    try {
      const res = await api.detectDomain({ dataset_id: detectDatasetId });
      setDetectHint(
        `Detected: ${res.display_name} (${(res.confidence * 100).toFixed(0)}% confidence) — ${res.reason}`,
      );
      onDomainChange(res.suggested_domain, "");
      setActiveTargetKey(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : (err as Error).message);
    } finally {
      setDetecting(false);
    }
  }

  const activeTarget = mappingTargets.find((t) => t.key === activeTargetKey) ?? null;

  return (
    <Card
      eyebrow={eyebrow}
      title={title}
      subtitle={
        subtitle ??
        (activeDom
          ? `${activeDom.description} KPIs: ${activeDom.kpi_names.slice(0, 4).join(" · ")}`
          : "Select your industry domain so FinSight applies the right KPIs, cost structures, risk rules, and recommendations.")
      }
    >
      <div className={compact ? "grid grid-cols-1 sm:grid-cols-2 gap-3 items-end" : "grid grid-cols-1 sm:grid-cols-3 gap-3 items-end"}>
        <label className="flex flex-col gap-1">
          <span className="label">Business Domain</span>
          <select
            aria-label="Business Domain"
            className="input text-xs"
            value={selectedDomain}
            onChange={(e) => {
              setActiveTargetKey(null);
              setDetectHint(null);
              onDomainChange(e.target.value, "");
            }}
          >
            {domains.length === 0 && (
              <option value={selectedDomain || "general_business"}>
                {catalogFailed ? "Domains unavailable" : "Loading domains…"}
              </option>
            )}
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
            aria-label="Business Subcategory"
            className="input text-xs"
            value={selectedSubcategory}
            disabled={subs.length === 0}
            onChange={(e) => {
              setActiveTargetKey(null);
              onDomainChange(selectedDomain, e.target.value);
            }}
          >
            <option value="">All / General</option>
            {subs.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>

        {!compact && (
          <div className="flex flex-wrap items-center gap-2">
            {detectDatasetId && (
              <Button size="sm" loading={detecting} onClick={() => void runAutoDetect()}>
                Auto-detect
              </Button>
            )}
            {mappingTargets.map((t) => (
              <Button
                key={t.key}
                size="sm"
                loading={loadingMapping && activeTargetKey === t.key}
                onClick={() => void openMapping(t)}
              >
                {t.needsConfirmation
                  ? `Review ${t.label} Mapping`
                  : mappingTargets.length > 1
                    ? `Map ${t.label}`
                    : "Edit Column Mapping"}
              </Button>
            ))}
          </div>
        )}
      </div>

      {catalogFailed && (
        <div
          role="alert"
          className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-bad/40 bg-bad-soft px-3 py-2 text-xs text-bad"
        >
          <span>Couldn't load the list of business domains. The analysis will use general business rules.</span>
          {onRetryDomains && (
            <Button size="sm" onClick={onRetryDomains}>
              Try again
            </Button>
          )}
        </div>
      )}

      {detectHint && (
        <div className="mt-3 rounded-lg border border-brand-muted/50 bg-brand-soft/40 px-3 py-2 text-xs text-ink">
          {detectHint}
        </div>
      )}

      {error && (
        <div className="mt-3 rounded-lg border border-bad/40 bg-bad-soft px-3 py-2 text-xs text-bad">
          {error}
        </div>
      )}

      {activeTarget && mappingItems.length > 0 && (
        <div className="mt-4 pt-4 border-t border-line space-y-3">
          <div className="text-xs text-ink-muted">
            Confirm or adjust how <strong className="text-ink">{activeTarget.label}</strong> columns map to{" "}
            {activeDom?.display_name ?? selectedDomain} financial fields:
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
                  aria-label={`Financial field for column ${m.source_column}`}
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
            <Button
              size="sm"
              variant="primary"
              loading={savingMapping}
              onClick={() => void saveMapping(activeTarget)}
            >
              Save {activeTarget.label} Mappings
            </Button>
            <Button size="sm" onClick={() => setActiveTargetKey(null)}>
              Cancel
            </Button>
          </div>
        </div>
      )}
    </Card>
  );
}

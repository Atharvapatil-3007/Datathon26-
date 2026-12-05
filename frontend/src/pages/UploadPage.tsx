import { ChangeEvent, DragEvent, useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import clsx from "clsx";
import { Card } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { Button } from "@/components/ui/Button";
import { ErrorBanner, InfoBanner } from "@/components/ui/States";
import { StepTracker } from "@/components/ui/StepTracker";
import { BRAND } from "@/config/brand";
import { api, ApiError } from "@/lib/api";
import { fmtBytes } from "@/lib/format";
import { rememberDataset } from "@/lib/assistantContext";
import { setStoredDomainSelection } from "@/lib/domainSelection";
import type { BusinessDomainDescriptor, HealthResponse } from "@/lib/types";

const ACCEPTED_LABELS = [
  "CSV",
  "TSV",
  "Excel",
  "JSON",
  "JSONL",
  "Parquet",
  "SQLite",
  "ZIP",
];

const ACCEPTED_EXTS = [
  ".csv",
  ".tsv",
  ".txt",
  ".xlsx",
  ".xls",
  ".json",
  ".jsonl",
  ".parquet",
  ".db",
  ".sqlite",
  ".zip",
];

const STAGES = [
  { id: "upload", label: "Uploading", hint: "Streaming to backend" },
  { id: "detect", label: "Detecting format", hint: "Auto-classify" },
  { id: "validate", label: "Validating", hint: "Schema + integrity" },
  { id: "profile", label: "Understanding", hint: "Profiling engine" },
  { id: "ready", label: "Ready", hint: "Open dashboard" },
];

export default function UploadPage() {
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);

  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [stage, setStage] = useState(0);
  const [error, setError] = useState<{ title: string; detail?: string } | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);

  const [sheetName, setSheetName] = useState("");
  const [tableName, setTableName] = useState("");
  const [delimiter, setDelimiter] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);

  const [domains, setDomains] = useState<BusinessDomainDescriptor[]>([]);
  const [businessDomain, setBusinessDomain] = useState<string>("real_estate");
  const [businessSubcategory, setBusinessSubcategory] = useState<string>("");

  useEffect(() => {
    const ctrl = new AbortController();
    api.health(ctrl.signal).then(setHealth).catch(() => setHealth(null));
    api
      .getDomains(ctrl.signal)
      .then((res) => setDomains(res.domains))
      .catch(() => setDomains([]));
    return () => ctrl.abort();
  }, []);

  useEffect(() => {
    if (!uploading) return;
    setStage(0);
    let idx = 0;
    const timer = window.setInterval(() => {
      idx = Math.min(idx + 1, STAGES.length - 2);
      setStage(idx);
    }, 700);
    return () => window.clearInterval(timer);
  }, [uploading]);

  const pickFile = useCallback((f: File | null) => {
    setError(null);
    setFile(f);
  }, []);

  const onDrop = useCallback(
    (e: DragEvent<HTMLDivElement>) => {
      e.preventDefault();
      setDragOver(false);
      if (e.dataTransfer.files.length) pickFile(e.dataTransfer.files[0]);
    },
    [pickFile],
  );

  const onInputChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files?.length) pickFile(e.target.files[0]);
  };

  async function submit() {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const result = await api.uploadDataset(file, {
        sheetName: sheetName || undefined,
        tableName: tableName || undefined,
        delimiter: delimiter || undefined,
        businessDomain: businessDomain || undefined,
        businessSubcategory: businessSubcategory || undefined,
      });
      setStage(STAGES.length - 1);
      rememberDataset(result.dataset_id, result.filename);
      if (businessDomain) {
        setStoredDomainSelection(result.dataset_id, businessDomain, businessSubcategory);
      }
      setTimeout(() => navigate(`/datasets/${result.dataset_id}`), 350);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ title: `Upload failed · ${err.code}`, detail: err.message });
      } else {
        setError({ title: "Upload failed", detail: (err as Error).message });
      }
      setUploading(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Phase 1 · Ingestion studio"
        title="Ingest a financial dataset"
        subtitle={`Drop a file — ${BRAND.name} validates it, profiles every column, and launches the intelligence dashboard automatically.`}
      />

      {health && !health.supabase_configured && (
        <InfoBanner>
          Running in <strong className="font-medium">local storage</strong> mode
          (no Supabase configured). Uploaded files are stored under{" "}
          <code className="text-brand">.local_storage/</code> in the backend.
        </InfoBanner>
      )}

      {error && (
        <ErrorBanner
          title={error.title}
          detail={error.detail}
          onDismiss={() => setError(null)}
        />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2" bodyClassName="p-0">
          {uploading ? (
            <UploadingPanel stage={stage} filename={file?.name ?? ""} />
          ) : (
            <div className="p-5 sm:p-6">
              <DropZone
                file={file}
                dragOver={dragOver}
                onSelect={() => inputRef.current?.click()}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={onDrop}
                onClear={() => pickFile(null)}
              />

              <input
                ref={inputRef}
                type="file"
                tabIndex={-1}
                aria-hidden="true"
                className="hidden"
                accept={ACCEPTED_EXTS.join(",")}
                onChange={onInputChange}
              />

              {/* Business Domain & Subcategory Selection */}
              <div className="mt-5 rounded-xl border border-line bg-bg-soft/60 p-4 space-y-3">
                <div>
                  <div className="eyebrow">Step 2 · Industry context</div>
                  <div className="text-sm font-medium text-ink mt-0.5">
                    Select your business domain before analysis
                  </div>
                  <p className="text-xs text-ink-muted mt-0.5">
                    FinSight applies industry-specific KPIs, cost structures, risk rules, and investment models tailored to your sector.
                  </p>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <label className="flex flex-col gap-1.5">
                    <span className="label">Business Domain</span>
                    <select
                      value={businessDomain}
                      onChange={(e) => {
                        setBusinessDomain(e.target.value);
                        setBusinessSubcategory("");
                      }}
                      className="input"
                    >
                      <option value="">Auto-detect from columns</option>
                      {(domains.length > 0
                        ? domains
                        : [
                            { domain_id: "real_estate", display_name: "Real Estate / Builder / Construction", subcategories: [] },
                            { domain_id: "retail", display_name: "Retail Business", subcategories: [] },
                            { domain_id: "manufacturing", display_name: "Manufacturing", subcategories: [] },
                            { domain_id: "it_services", display_name: "IT / Software Services", subcategories: [] },
                            { domain_id: "healthcare", display_name: "Healthcare", subcategories: [] },
                            { domain_id: "hospitality", display_name: "Hospitality / Hotels", subcategories: [] },
                            { domain_id: "trading", display_name: "Trading / Wholesale", subcategories: [] },
                            { domain_id: "general_business", display_name: "General Business / Other", subcategories: [] },
                          ]
                      ).map((d) => (
                        <option key={d.domain_id} value={d.domain_id}>
                          {d.display_name}
                        </option>
                      ))}
                    </select>
                  </label>

                  {(() => {
                    const active = domains.find((d) => d.domain_id === businessDomain);
                    const subs = active?.subcategories ?? [];
                    return (
                      <label className="flex flex-col gap-1.5">
                        <span className="label">Business Subcategory (optional)</span>
                        <select
                          value={businessSubcategory}
                          onChange={(e) => setBusinessSubcategory(e.target.value)}
                          disabled={subs.length === 0}
                          className="input"
                        >
                          <option value="">{subs.length > 0 ? "Select subcategory…" : "All / General"}</option>
                          {subs.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.name}
                            </option>
                          ))}
                        </select>
                      </label>
                    );
                  })()}
                </div>
              </div>

              <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
                <button
                  type="button"
                  onClick={() => setShowAdvanced((v) => !v)}
                  className="text-xs text-ink-muted hover:text-ink transition-colors inline-flex items-center gap-1.5"
                >
                  <span className={clsx("transition-transform", showAdvanced && "rotate-90")}>▶</span>
                  {showAdvanced ? "Hide" : "Show"} parser overrides
                </button>
                <div className="flex items-center gap-2">
                  {file && (
                    <Button onClick={() => pickFile(null)} size="md">
                      Clear
                    </Button>
                  )}
                  <Button
                    variant="primary"
                    onClick={submit}
                    disabled={!file}
                    size="md"
                  >
                    Ingest &amp; profile →
                  </Button>
                </div>
              </div>

              {showAdvanced && (
                <div className="mt-5 grid grid-cols-1 sm:grid-cols-3 gap-4 pt-5 border-t border-line">
                  <AdvancedInput
                    label="Excel sheet name"
                    value={sheetName}
                    onChange={setSheetName}
                    placeholder="e.g. Q1_transactions"
                  />
                  <AdvancedInput
                    label="SQLite table name"
                    value={tableName}
                    onChange={setTableName}
                    placeholder="e.g. transactions"
                  />
                  <AdvancedInput
                    label="CSV delimiter override"
                    value={delimiter}
                    onChange={setDelimiter}
                    placeholder="Auto-detected"
                  />
                </div>
              )}
            </div>
          )}
        </Card>

        <PipelineExplainer />
      </div>
    </div>
  );
}

function DropZone({
  file,
  dragOver,
  onSelect,
  onDragOver,
  onDragLeave,
  onDrop,
  onClear,
}: {
  file: File | null;
  dragOver: boolean;
  onSelect: () => void;
  onDragOver: (e: DragEvent<HTMLDivElement>) => void;
  onDragLeave: () => void;
  onDrop: (e: DragEvent<HTMLDivElement>) => void;
  onClear: () => void;
}) {
  return (
    <div
      onClick={onSelect}
      onDragOver={onDragOver}
      onDragLeave={onDragLeave}
      onDrop={onDrop}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelect();
        }
      }}
      role="button"
      tabIndex={0}
      aria-label="Upload dataset — click or drop a file"
      className={clsx(
        "group rounded-2xl border-2 border-dashed px-6 py-14 text-center cursor-pointer transition-colors",
        dragOver
          ? "border-brand bg-brand-soft"
          : file
            ? "border-brand-muted bg-brand-soft/40"
            : "border-line hover:border-brand-muted hover:bg-bg-hover/40",
      )}
    >
      {file ? (
        <div className="flex flex-col items-center gap-2">
          <div className="h-14 w-14 rounded-xl bg-brand-soft border border-brand-muted flex items-center justify-center text-brand">
            <FileIcon />
          </div>
          <p className="font-semibold text-ink text-lg">{file.name}</p>
          <p className="text-xs font-mono text-ink-muted">{fmtBytes(file.size)}</p>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onClear();
            }}
            className="text-xs text-brand hover:text-brand-strong underline underline-offset-2 mt-1"
          >
            Choose a different file
          </button>
        </div>
      ) : (
        <div className="flex flex-col items-center gap-3">
          <div className="h-14 w-14 rounded-xl bg-bg-hover border border-line flex items-center justify-center text-ink-muted group-hover:text-brand group-hover:border-brand-muted transition-colors">
            <UploadIcon />
          </div>
          <p className="text-base text-ink font-medium">
            <span className="text-brand">Click to browse</span> or drop a dataset file here
          </p>
          <p className="text-xs text-ink-muted max-w-md">
            Read-only profiling · never mutates source records · streams straight to validation.
          </p>
          <div className="mt-2 flex flex-wrap justify-center gap-1.5">
            {ACCEPTED_LABELS.map((l) => (
              <span key={l} className="chip font-mono text-[10px]">
                {l}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function UploadingPanel({ stage, filename }: { stage: number; filename: string }) {
  return (
    <div className="p-8">
      <div className="text-center max-w-md mx-auto">
        <div className="eyebrow">Running ingestion pipeline</div>
        <h3 className="mt-1.5 heading-2 truncate">{filename}</h3>
        <p className="mt-1.5 text-xs text-ink-muted">
          Validating structure, inferring column types, computing distributions and quality scores.
        </p>
      </div>
      <div className="mt-8">
        <StepTracker steps={STAGES} current={stage} />
      </div>
    </div>
  );
}

function PipelineExplainer() {
  const items = [
    {
      title: "Ingestion & validation",
      body: "Format is detected, schema is inferred, and structural integrity checks run before storage.",
    },
    {
      title: "Automated profiling",
      body: "Types, completeness, duplicates, distributions, correlations and IQR outliers are computed automatically.",
    },
    {
      title: "Financial intelligence",
      body: "Self financial health, M&A scenarios and competitive benchmarks unlock immediately after profiling.",
    },
  ];
  return (
    <Card eyebrow="Pipeline architecture" title="From raw file to intelligence">
      <ol className="space-y-4">
        {items.map((it, i) => (
          <li key={it.title} className="flex gap-3">
            <span className="flex-shrink-0 h-6 w-6 inline-flex items-center justify-center rounded-md bg-brand-soft border border-brand-muted text-brand text-[11px] font-mono font-semibold">
              {i + 1}
            </span>
            <div>
              <div className="text-sm font-medium text-ink">{it.title}</div>
              <div className="text-xs text-ink-muted mt-0.5 leading-relaxed">
                {it.body}
              </div>
            </div>
          </li>
        ))}
      </ol>
      <div className="mt-4 rounded-lg border border-line bg-bg-soft px-3.5 py-2.5 text-xs text-ink-faint leading-relaxed">
        Source files are never altered. Every derived metric explicitly tags whether it is{" "}
        <span className="text-good">reported</span>,{" "}
        <span className="text-brand">calculated</span>,{" "}
        <span className="text-warn">estimated</span> or{" "}
        <span className="text-info">scenario</span>.
      </div>
    </Card>
  );
}

function AdvancedInput({
  label,
  value,
  onChange,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="label">{label}</span>
      <input
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="input"
      />
    </label>
  );
}

function FileIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-7 w-7">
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

function UploadIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-7 w-7">
      <path
        d="M12 15V3m0 0-4 4m4-4 4 4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

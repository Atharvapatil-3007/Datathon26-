/**
 * AI Analyst briefing — the plain-language report written by the Groq agents.
 *
 * The backend runs two agents in parallel:
 *   1. Data Understanding — works out what the business is and what each field means;
 *   2. Financial Analyst  — interprets the analysis results and writes this briefing.
 * Every number is checked against the data; untraceable figures are flagged.
 *
 * The request keeps running when the reader switches sections (it is shared
 * per analysis, not tied to this component), and views call
 * ``prefetchBriefing`` as soon as the analysis arrives.
 */
import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import clsx from "clsx";
import { api, ApiError } from "@/lib/api";
import type { AIExplanation, AIStatus, AIVerdict, AnalysisPriority, AnalysisResult } from "@/lib/types";

// Survive section switches / remounts within the session.
const briefingCache = new Map<string, AIExplanation>();
const inflight = new Map<string, { started: number; promise: Promise<Outcome> }>();
let statusCache: AIStatus | null = null;

function cacheKey(result: AnalysisResult): string {
  return [
    result.mode,
    result.primary_entity?.entity_id,
    result.secondary_entity?.entity_id,
    result.market_entity?.entity_id,
    result.metadata?.generated_at,
    result.domain_analysis && "domain" in result.domain_analysis ? (result.domain_analysis as { domain?: string }).domain : "",
  ].join("|");
}

type Outcome = { kind: "disabled"; hint: string } | { kind: "ready"; data: AIExplanation };

function requestBriefing(result: AnalysisResult, refresh: boolean): { started: number; promise: Promise<Outcome> } {
  const key = cacheKey(result);
  const running = inflight.get(key);
  if (running && !refresh) return running;

  const promise = (async (): Promise<Outcome> => {
    const status = statusCache ?? (await api.aiStatus());
    if (!status?.enabled) {
      statusCache = null; // re-check next time — the key may be added meanwhile
      return { kind: "disabled", hint: status?.setup_hint ?? "Add GROQ_API_KEY to backend/.env." };
    }
    statusCache = status;
    try {
      const data = await api.aiExplain(result, refresh);
      briefingCache.set(key, data);
      return { kind: "ready", data };
    } catch (err) {
      if ((err as ApiError).code === "AI_NOT_CONFIGURED") {
        statusCache = null;
        return { kind: "disabled", hint: (err as ApiError).message };
      }
      throw err;
    }
  })();
  const entry = { started: Date.now(), promise };
  inflight.set(key, entry);
  const clear = () => {
    if (inflight.get(key) === entry) inflight.delete(key);
  };
  promise.then(clear, clear);
  return entry;
}

/** Start generating the briefing in the background (no-op if cached or running). */
export function prefetchBriefing(result: AnalysisResult | null | undefined): void {
  if (!result || briefingCache.has(cacheKey(result))) return;
  requestBriefing(result, false).promise.catch(() => undefined);
}

type State =
  | { kind: "loading"; started: number }
  | { kind: "disabled"; hint: string }
  | { kind: "error"; message: string }
  | { kind: "ready"; data: AIExplanation };

export function AnalystBriefing({ result }: { result: AnalysisResult }) {
  const key = cacheKey(result);
  const [state, setState] = useState<State>(() => {
    const hit = briefingCache.get(key);
    return hit ? { kind: "ready", data: hit } : { kind: "loading", started: Date.now() };
  });
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false; // keep the request running; just stop updating this view
    };
  }, []);

  const load = useCallback(
    (refresh: boolean) => {
      const job = requestBriefing(result, refresh);
      setState({ kind: "loading", started: job.started });
      job.promise.then(
        (outcome) => alive.current && setState(outcome),
        (err) =>
          alive.current &&
          setState({ kind: "error", message: (err as ApiError).message || "The AI analyst could not produce a briefing." }),
      );
    },
    [result],
  );

  useEffect(() => {
    if (!briefingCache.has(key)) load(false);
  }, [key, load]);

  if (state.kind === "loading") return <BriefingLoading started={state.started} />;
  if (state.kind === "disabled") return <BriefingDisabled hint={state.hint} onRetry={() => { statusCache = null; load(false); }} />;
  if (state.kind === "error") return <BriefingError message={state.message} onRetry={() => load(false)} />;
  return <BriefingReport data={state.data} onRegenerate={() => load(true)} />;
}

/* ==========================================================================
   States
   ========================================================================== */

function BriefingLoading({ started }: { started: number }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);
  const elapsed = Math.max(0, Math.round((now - started) / 1000));
  return (
    <div className="rounded-2xl border border-line bg-bg-card p-6" role="status" aria-live="polite">
      <div className="flex items-center gap-3">
        <AgentGlyph spinning />
        <div>
          <div className="text-sm font-semibold text-ink">Your AI analyst is preparing the briefing…</div>
          <div className="text-xs text-ink-muted">
            Both agents work in parallel — usually under 10 seconds.
            <span className="ml-1.5 font-mono tabular-nums text-ink-faint">{elapsed}s</span>
          </div>
        </div>
      </div>
      <ol className="mt-5 grid gap-3 sm:grid-cols-2">
        <AgentStep n={1} title="Data Understanding agent" body="Reads your columns and sample records to work out what the business is and what each field means." />
        <AgentStep n={2} title="Financial Analyst agent" body="Interprets the results, explains what is driving them, and writes recommendations." />
      </ol>
      <div className="mt-5 space-y-2">
        <div className="skeleton h-5 w-2/3 rounded" />
        <div className="skeleton h-4 w-full rounded" />
        <div className="skeleton h-4 w-5/6 rounded" />
      </div>
    </div>
  );
}

function AgentStep({ n, title, body }: { n: number; title: string; body: string }) {
  return (
    <li className="flex gap-3 rounded-xl border border-line bg-bg-soft p-3.5">
      <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full border border-brand/40 bg-brand-soft font-mono text-[11px] text-brand animate-pulseSoft">
        {n}
      </span>
      <div>
        <div className="text-[13px] font-medium text-ink">{title}</div>
        <div className="mt-0.5 text-xs leading-relaxed text-ink-muted">{body}</div>
      </div>
    </li>
  );
}

function BriefingDisabled({ hint, onRetry }: { hint: string; onRetry: () => void }) {
  return (
    <div className="rounded-2xl border border-line bg-bg-card p-6">
      <div className="flex items-start gap-3">
        <AgentGlyph />
        <div className="min-w-0">
          <h3 className="text-base font-semibold text-ink">Turn on the AI analyst</h3>
          <p className="mt-1 max-w-2xl text-sm leading-relaxed text-ink-muted">
            The AI analyst reads your data like a human analyst — it explains what the business is, what the
            numbers mean and what to do next. It runs on Groq and needs an API key.
          </p>
          <ol className="mt-4 space-y-2 text-sm text-ink-muted">
            <li>
              1. Create a free key at{" "}
              <a className="text-brand underline-offset-2 hover:underline" href="https://console.groq.com/keys" target="_blank" rel="noreferrer">
                console.groq.com/keys
              </a>
            </li>
            <li>
              2. Add it to <code className="rounded bg-bg-hover px-1.5 py-0.5 font-mono text-xs text-ink">backend/.env</code>:
              <pre className="mt-2 rounded-lg border border-line bg-bg-soft px-3 py-2 font-mono text-xs text-ink">GROQ_API_KEY=gsk_your_key_here</pre>
            </li>
            <li>3. Restart the backend, then press the button below.</li>
          </ol>
          <p className="mt-3 text-xs text-ink-faint">{hint}</p>
          <button type="button" className="btn btn-sm mt-4" onClick={onRetry}>
            I've added the key — try again
          </button>
        </div>
      </div>
    </div>
  );
}

function BriefingError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="rounded-2xl border border-bad/40 bg-bad-soft/40 p-5">
      <div className="text-sm font-semibold text-bad">The AI analyst couldn't finish the briefing</div>
      <p className="mt-1 text-sm text-ink-muted">{message}</p>
      <p className="mt-1 text-xs text-ink-faint">The rest of the report below is unaffected.</p>
      <button type="button" className="btn btn-sm mt-3" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}

/* ==========================================================================
   Report
   ========================================================================== */

const VERDICT: Record<AIVerdict, { label: string; text: string; ring: string; bg: string }> = {
  strong: { label: "Strong", text: "text-good", ring: "border-good/50", bg: "from-good/15" },
  stable: { label: "Stable", text: "text-info", ring: "border-info/50", bg: "from-info/15" },
  mixed: { label: "Mixed", text: "text-warn", ring: "border-warn/50", bg: "from-warn/15" },
  weak: { label: "Weak", text: "text-bad", ring: "border-bad/50", bg: "from-bad/10" },
  critical: { label: "Critical", text: "text-bad", ring: "border-bad/70", bg: "from-bad/20" },
};

const PRIORITY: Record<AnalysisPriority, { label: string; cls: string; stripe: string }> = {
  high: { label: "High", cls: "border-bad/40 bg-bad-soft text-bad", stripe: "border-l-bad" },
  medium: { label: "Medium", cls: "border-warn/40 bg-warn-soft text-warn", stripe: "border-l-warn" },
  low: { label: "Low", cls: "border-line-strong bg-bg-hover text-ink-muted", stripe: "border-l-line-strong" },
};

function BriefingReport({ data, onRegenerate }: { data: AIExplanation; onRegenerate: () => void }) {
  const { report, understanding, meta } = data;
  const v = VERDICT[report.verdict] ?? VERDICT.mixed;

  return (
    <div className="space-y-6">
      {/* Verdict hero */}
      <section className={clsx("overflow-hidden rounded-2xl border bg-gradient-to-br to-transparent", v.ring, v.bg)}>
        <div className="bg-bg-card/80 p-6 md:p-7">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <AgentGlyph />
              <span className="text-xs font-medium text-ink-muted">AI analyst briefing</span>
            </div>
            <span className={clsx("inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold", v.ring, v.text)}>
              <span className="h-1.5 w-1.5 rounded-full bg-current" />
              Overall: {v.label}
            </span>
          </div>
          <h3 className="mt-4 font-display text-2xl font-semibold leading-tight tracking-tight text-ink md:text-[28px] text-balance">
            {report.headline}
          </h3>
          {report.verdict_reason && <p className={clsx("mt-2 text-sm font-medium", v.text)}>{report.verdict_reason}</p>}
          <p className="mt-4 max-w-4xl text-[15px] leading-7 text-ink-muted text-pretty">{report.executive_summary}</p>
        </div>

        {report.key_numbers.length > 0 && (
          <div className="grid grid-cols-1 divide-y divide-line border-t border-line bg-bg-card sm:grid-cols-2 sm:divide-y-0 lg:grid-cols-[repeat(auto-fit,minmax(170px,1fr))] lg:divide-x">
            {report.key_numbers.map((k) => (
              <div key={k.label} className="p-4">
                <div className="text-[11px] font-medium uppercase tracking-wider text-ink-faint">{k.label}</div>
                <div className="mt-1 font-display text-xl font-semibold tabular-nums text-ink">{k.value}</div>
                <div className="mt-1 text-xs leading-snug text-ink-muted">{k.meaning}</div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* How the analyst read the data */}
      <Block icon="◎" title="How I read your data" subtitle="What the business is and how the records are structured — the context for everything below.">
        <div className="grid gap-5 lg:grid-cols-[1.3fr_1fr]">
          <div className="space-y-3 text-sm leading-relaxed text-ink">
            <p>{understanding.business_summary}</p>
            {understanding.revenue_model && <p className="text-ink-muted">{understanding.revenue_model}</p>}
            {understanding.how_to_read_totals && (
              <div className="rounded-lg border border-warn/30 bg-warn-soft/50 px-3.5 py-2.5 text-[13px] text-warn">
                <span className="font-semibold">Reading the totals: </span>
                {understanding.how_to_read_totals}
              </div>
            )}
          </div>
          <dl className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-1">
            <Fact label="Industry" value={understanding.industry} />
            <Fact label="One record is" value={understanding.what_a_row_is} />
            <Fact label="Covers" value={understanding.entities} />
            <Fact label="Time period" value={understanding.time_coverage} />
          </dl>
        </div>

        {understanding.key_fields.length > 0 && (
          <details className="group mt-5 rounded-xl border border-line bg-bg-soft">
            <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-sm font-medium text-ink">
              <span>
                Key fields explained <span className="font-mono text-xs text-ink-faint">({understanding.key_fields.length})</span>
              </span>
              <span className="text-ink-faint transition-transform group-open:rotate-90" aria-hidden>›</span>
            </summary>
            <div className="divide-y divide-line border-t border-line">
              {understanding.key_fields.map((f) => (
                <div key={f.field} className="grid gap-1 px-4 py-3 md:grid-cols-[200px_1fr_1fr] md:gap-4">
                  <code className="font-mono text-xs text-brand-strong">{f.field}</code>
                  <span className="text-[13px] text-ink">{f.meaning}</span>
                  <span className="text-[13px] text-ink-muted">{f.why_it_matters}</span>
                </div>
              ))}
            </div>
          </details>
        )}
        {understanding.data_caveats.length > 0 && (
          <ul className="mt-4 space-y-1.5 text-xs text-ink-muted">
            {understanding.data_caveats.map((c) => (
              <li key={c} className="flex gap-2">
                <span className="text-warn" aria-hidden>!</span>
                {c}
              </li>
            ))}
          </ul>
        )}
      </Block>

      {/* The story */}
      {report.story.length > 0 && (
        <Block icon="❯" title="What's happening and why" subtitle="The analyst's interpretation, connecting the numbers.">
          <ol className="grid gap-3 md:grid-cols-2">
            {report.story.map((s, i) => (
              <li key={s.title} className="rounded-xl border border-line bg-bg-soft p-4">
                <div className="flex items-center gap-2.5">
                  <span className="grid h-6 w-6 place-items-center rounded-md bg-info-soft font-mono text-[11px] text-info">{i + 1}</span>
                  <h4 className="text-sm font-semibold text-ink">{s.title}</h4>
                </div>
                <p className="mt-2 text-[13.5px] leading-relaxed text-ink-muted">{s.explanation}</p>
              </li>
            ))}
          </ol>
        </Block>
      )}

      {/* Working well vs needs attention */}
      <div className="grid gap-5 lg:grid-cols-2">
        <Block icon="▲" tone="good" title="What's working" subtitle="Strengths backed by the data.">
          {report.working_well.length === 0 ? (
            <Empty>Nothing stood out as clearly positive.</Empty>
          ) : (
            <ul className="space-y-2.5">
              {report.working_well.map((w) => (
                <li key={w.point} className="rounded-xl border border-l-2 border-line border-l-good bg-bg-soft p-3.5">
                  <div className="text-sm font-medium text-ink">{w.point}</div>
                  {w.evidence && <div className="mt-1 text-xs text-ink-muted">{w.evidence}</div>}
                </li>
              ))}
            </ul>
          )}
        </Block>
        <Block icon="▼" tone="bad" title="Needs attention" subtitle="Problems ranked by importance.">
          {report.needs_attention.length === 0 ? (
            <Empty>No pressing issues found.</Empty>
          ) : (
            <ul className="space-y-2.5">
              {report.needs_attention.map((n) => {
                const p = PRIORITY[n.severity] ?? PRIORITY.medium;
                return (
                  <li key={n.point} className={clsx("rounded-xl border border-l-2 border-line bg-bg-soft p-3.5", p.stripe)}>
                    <div className="flex items-start justify-between gap-3">
                      <div className="text-sm font-medium text-ink">{n.point}</div>
                      <Pill cls={p.cls}>{p.label}</Pill>
                    </div>
                    {n.evidence && <div className="mt-1 text-xs text-ink-muted">{n.evidence}</div>}
                    {n.why_it_matters && (
                      <div className="mt-2 text-xs text-ink">
                        <span className="text-ink-faint">Why it matters: </span>
                        {n.why_it_matters}
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Block>
      </div>

      {/* Action plan */}
      {report.actions.length > 0 && (
        <Block icon="→" tone="brand" title="What to do next" subtitle="A prioritised action plan.">
          <ol className="space-y-3">
            {report.actions.map((a, i) => {
              const p = PRIORITY[a.priority] ?? PRIORITY.medium;
              return (
                <li key={a.action} className="flex gap-4 rounded-xl border border-line bg-bg-soft p-4">
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full border border-brand/40 bg-brand-soft font-mono text-sm font-semibold text-brand">
                    {i + 1}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="text-[15px] font-medium leading-snug text-ink">{a.action}</div>
                      <div className="flex shrink-0 gap-1.5">
                        <Pill cls={p.cls}>{p.label}</Pill>
                        {a.timeframe && <Pill cls="border-line-strong bg-bg-card text-ink-muted">{a.timeframe}</Pill>}
                      </div>
                    </div>
                    <div className="mt-2 grid gap-2 text-xs sm:grid-cols-2">
                      {a.why && (
                        <div>
                          <span className="text-ink-faint">Why: </span>
                          <span className="text-ink-muted">{a.why}</span>
                        </div>
                      )}
                      {a.expected_impact && (
                        <div>
                          <span className="text-ink-faint">Expected impact: </span>
                          <span className="text-ink-muted">{a.expected_impact}</span>
                        </div>
                      )}
                    </div>
                  </div>
                </li>
              );
            })}
          </ol>
        </Block>
      )}

      {/* Questions & limitations */}
      {(report.questions_to_ask.length > 0 || report.limitations.length > 0) && (
        <div className="grid gap-5 lg:grid-cols-2">
          {report.questions_to_ask.length > 0 && (
            <Block icon="?" title="Questions worth asking" subtitle="Things the data can't answer on its own.">
              <ul className="space-y-2 text-sm text-ink-muted">
                {report.questions_to_ask.map((q) => (
                  <li key={q} className="flex gap-2.5">
                    <span className="text-info" aria-hidden>?</span>
                    {q}
                  </li>
                ))}
              </ul>
            </Block>
          )}
          {report.limitations.length > 0 && (
            <Block icon="i" title="Limits of this analysis" subtitle="Keep these in mind before acting.">
              <ul className="space-y-2 text-sm text-ink-muted">
                {report.limitations.map((l) => (
                  <li key={l} className="flex gap-2.5">
                    <span className="text-ink-faint" aria-hidden>·</span>
                    {l}
                  </li>
                ))}
              </ul>
            </Block>
          )}
        </div>
      )}

      {/* Trust footer */}
      <footer className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-bg-soft px-4 py-3 text-xs">
        <div className="min-w-0">
          {meta.grounding.grounded ? (
            <span className="text-good">
              ✓ All {meta.grounding.numbers_checked} figures in this briefing were traced back to your data.
            </span>
          ) : (
            <span className="text-warn">
              ⚠ {meta.grounding.unverified.length} figure(s) could not be traced to your data ({meta.grounding.unverified.slice(0, 4).join(", ")}) —
              verify them before relying on them.
            </span>
          )}
          <div className="mt-0.5 text-ink-faint">
            Written by AI agents on Groq ({meta.models.join(", ")}) · {new Date(meta.generated_at).toLocaleString()}
            {meta.cached ? " · cached" : ""}. AI can make mistakes — check important figures in the sections that follow.
          </div>
        </div>
        <button type="button" className="btn btn-sm" onClick={onRegenerate}>
          ↻ Regenerate
        </button>
      </footer>
    </div>
  );
}

/* ==========================================================================
   Small pieces
   ========================================================================== */

const TONE_TEXT = { neutral: "text-ink-muted", good: "text-good", bad: "text-bad", brand: "text-brand" } as const;

function Block({
  icon,
  title,
  subtitle,
  tone = "neutral",
  children,
}: {
  icon: string;
  title: string;
  subtitle?: string;
  tone?: keyof typeof TONE_TEXT;
  children: ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-line bg-bg-card p-5 md:p-6">
      <header className="mb-4 flex items-start gap-3">
        <span className={clsx("grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-line bg-bg-soft text-sm", TONE_TEXT[tone])} aria-hidden>
          {icon}
        </span>
        <div>
          <h3 className="text-base font-semibold text-ink">{title}</h3>
          {subtitle && <p className="text-xs text-ink-faint">{subtitle}</p>}
        </div>
      </header>
      {children}
    </section>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  if (!value) return null;
  return (
    <div className="rounded-lg border border-line bg-bg-soft px-3.5 py-2.5">
      <dt className="text-[11px] font-medium uppercase tracking-wider text-ink-faint">{label}</dt>
      <dd className="mt-0.5 text-[13px] leading-snug text-ink">{value}</dd>
    </div>
  );
}

function Pill({ cls, children }: { cls: string; children: ReactNode }) {
  return <span className={clsx("whitespace-nowrap rounded-full border px-2 py-0.5 text-[10.5px] font-semibold capitalize", cls)}>{children}</span>;
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="text-sm text-ink-faint">{children}</p>;
}

function AgentGlyph({ spinning = false }: { spinning?: boolean }) {
  return (
    <span className="relative grid h-9 w-9 shrink-0 place-items-center rounded-xl border border-brand/40 bg-brand-soft text-brand">
      <svg viewBox="0 0 24 24" className={clsx("h-5 w-5", spinning && "animate-spin [animation-duration:2.4s]")} fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" aria-hidden>
        <path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1" />
        <circle cx="12" cy="12" r="3.2" />
      </svg>
    </span>
  );
}

import { CSSProperties, ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { BRAND } from "@/config/brand";
import { onActivateKey } from "@/lib/a11y";
import { canUseApp, useAuth } from "@/lib/auth";
import "./landing.css";

/* ==========================================================================
   Content
   ========================================================================== */

type Feature = {
  key: string;
  title: string;
  id: string;
  label: string;
  benefit: string;
  foot: [string, string];
  visual: ReactNode;
};

const FEATURES: Feature[] = [
  {
    key: "profile",
    title: "PROFILE",
    id: "#01",
    label: "Automatic data understanding",
    benefit:
      "Drop in any file and instantly see its schema, column types, missing values, duplicates, outliers and an overall quality score — before you trust a single number.",
    foot: ["Quality", "Schema · Types"],
    visual: <ProfileVisual />,
  },
  {
    key: "health",
    title: "HEALTH",
    id: "#02",
    label: "Self analysis",
    benefit:
      "Get a financial health score, KPI trends, key ratios, forecasts, risks and opportunities for your own business — with recommendations you can act on.",
    foot: ["Health score", "Ratios · Trends"],
    visual: <HealthVisual />,
  },
  {
    key: "merge",
    title: "MERGE",
    id: "#03",
    label: "Merger & partnership analysis",
    benefit:
      "Combine your data with a target's and see a side-by-side comparison, an attractiveness score, the synergies worth pursuing and the risks to price in.",
    foot: ["Synergy", "Fit · Risk"],
    visual: <MergeVisual />,
  },
  {
    key: "bench",
    title: "BENCH",
    id: "#04",
    label: "Competitor & market benchmark",
    benefit:
      "See exactly where you lead and where you lag against a competitor or market, ranked by impact, plus a step-by-step plan to close each gap.",
    foot: ["Gap matrix", "Impact × Gap"],
    visual: <BenchVisual />,
  },
  {
    key: "ask",
    title: "ASK",
    id: "#05",
    label: "Evidence-grounded AI assistant",
    benefit:
      "Ask questions in plain English. Every answer cites the exact metrics it used and labels them Reported, Calculated, Estimated or Scenario — so nothing is a black box.",
    foot: ["Evidence", "Cited answers"],
    visual: <AskVisual />,
  },
];

const PROBLEMS = [
  {
    tag: "Scattered",
    title: "Data lives in a dozen formats",
    body: "Exports from accounting tools, spreadsheets, databases and zip archives all look different. Just getting them into one place is a project of its own.",
  },
  {
    tag: "Slow",
    title: "Cleaning eats the analysis time",
    body: "Before any insight, someone has to check types, hunt duplicates, spot missing values and decide what's an outlier — by hand, every time.",
  },
  {
    tag: "Opaque",
    title: "Answers you can't verify",
    body: "Dashboards and AI tools give confident numbers without showing where they came from. When a decision is on the line, that's not good enough.",
  },
];

const STEPS = [
  {
    n: "01",
    title: "Upload anything",
    body: "CSV, TSV, Excel, JSON, JSONL, Parquet, SQLite, an external SQL source or a ZIP of files. FinSight detects the format and validates it for you.",
    chips: ["CSV", "Excel", "JSON", "Parquet", "SQL", "ZIP"],
  },
  {
    n: "02",
    title: "Understand it automatically",
    body: "Every column is profiled: types, cardinality, distributions, statistics, correlations, missing values and duplicates — rolled up into one quality score.",
    chips: ["Schema", "Quality score", "Correlations", "Outliers"],
  },
  {
    n: "03",
    title: "Run financial intelligence",
    body: "Pick self analysis, merger / partnership, or competitor benchmark. FinSight detects your industry and applies the metrics that matter for it, including forecasts.",
    chips: ["Self", "Merger", "Benchmark", "Forecast"],
  },
  {
    n: "04",
    title: "Ask, verify, decide",
    body: "Talk to the AI assistant about your results. Each answer comes with an evidence card showing the exact values behind it, so you can defend the decision.",
    chips: ["Evidence cards", "Status labels", "Plain English"],
  },
];

const MODES = [
  {
    title: "Self analysis",
    q: "How healthy is my business?",
    points: ["KPI hero row & trend charts", "Financial health score", "Ratios, risks & opportunities", "Prioritised recommendations"],
    icon: (
      <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M3 17l5-5 4 3 8-9" />
        <path d="M15 6h5v5" />
      </svg>
    ),
  },
  {
    title: "Merger / partnership",
    q: "Should we combine with them?",
    points: ["Side-by-side comparison table", "Attractiveness score", "Synergies to capture", "Integration risks to price in"],
    icon: (
      <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8">
        <circle cx="9" cy="12" r="6" />
        <circle cx="15" cy="12" r="6" />
      </svg>
    ),
  },
  {
    title: "Competitor & market benchmark",
    q: "Where do we stand against the market?",
    points: ["Head-to-head comparison", "Priority gap matrix (impact × gap)", "Where you lead vs lag", "Reach-the-benchmark action plan"],
    icon: (
      <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
        <path d="M5 20V10M12 20V4M19 20v-7" />
      </svg>
    ),
  },
];

const INDUSTRIES = [
  "General business",
  "Retail",
  "Manufacturing",
  "Healthcare",
  "Hospitality",
  "IT services",
  "Real estate",
  "Trading",
];

const OUTCOMES = [
  { title: "Hours back every week", body: "Profiling and quality checks that used to be manual happen the moment a file lands." },
  { title: "Decisions you can defend", body: "Every metric is traced to its source and labelled by how it was derived." },
  { title: "Industry-aware insight", body: "Metrics and benchmarks adapt to your sector instead of one generic template." },
  { title: "One place for the whole flow", body: "Upload, understand, analyse and ask — without stitching tools together." },
  { title: "Spot risk early", body: "Outliers, weak ratios and negative trends are surfaced before they become surprises." },
  { title: "No analyst bottleneck", body: "Anyone on the team can ask questions in plain English and get grounded answers." },
];

const STATUS_PILLS = [
  { label: "REPORTED", color: "#34d399" },
  { label: "CALCULATED", color: "#2dd4bf" },
  { label: "ESTIMATED", color: "#eab308" },
  { label: "SCENARIO", color: "#a78bfa" },
];

/* ==========================================================================
   Page
   ========================================================================== */

export default function LandingPage() {
  const authenticated = canUseApp(useAuth());
  const startHref = authenticated ? "/datasets" : "/login";
  // Sent here from a protected page while signed out: carry that page on to
  // the login form so signing in returns to it.
  const from = (useLocation().state as { from?: string } | null)?.from;
  const loginState = !authenticated && from ? { from } : undefined;

  const rootRef = useRef<HTMLDivElement>(null);
  const heroRef = useRef<HTMLElement>(null);
  const stepsRef = useRef<HTMLDivElement>(null);
  const [activeStep, setActiveStep] = useState(0);

  useScrollReveal(rootRef);

  // Smooth in-page anchor scrolling, only while the landing page is mounted.
  useEffect(() => {
    const html = document.documentElement;
    const prev = html.style.scrollBehavior;
    html.style.scrollBehavior = "smooth";
    return () => {
      html.style.scrollBehavior = prev;
    };
  }, []);

  // Scroll-linked values, written straight to CSS variables (no re-render per frame).
  useEffect(() => {
    let frame = 0;
    const update = () => {
      frame = 0;
      const hero = heroRef.current;
      const root = rootRef.current;
      if (hero && root) {
        const h = hero.offsetHeight || 1;
        const p = clamp(window.scrollY / h, 0, 1);
        root.style.setProperty("--hero-p", p.toFixed(4));
      }
      const steps = stepsRef.current;
      if (steps) {
        const r = steps.getBoundingClientRect();
        const vh = window.innerHeight;
        const p = clamp((vh * 0.6 - r.top) / (r.height - vh * 0.3), 0, 1);
        steps.style.setProperty("--steps-p", p.toFixed(4));
        setActiveStep(Math.min(STEPS.length - 1, Math.floor(p * STEPS.length * 0.999)));
      }
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      if (frame) cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <div ref={rootRef} className="lp min-h-screen">
      <Nav startHref={startHref} loginState={loginState} authenticated={authenticated} />

      <div className="lp-frame">
        <Hero heroRef={heroRef} startHref={startHref} loginState={loginState} />

        {/* ------------------------------------------------ The problem */}
        <section id="problem" className="lp-section">
          <div className="max-w-3xl">
            <div className="lp-eyebrow" data-reveal>
              The problem
            </div>
            <h2 className="lp-h2 mt-4" data-reveal style={delay(80)}>
              Financial data is everywhere.
              <br />
              <span className="text-ink-faint">Clear, trustworthy answers aren't.</span>
            </h2>
            <p className="lp-lead mt-5 max-w-2xl" data-reveal style={delay(160)}>
              Teams spend most of their time wrangling files and second-guessing numbers instead of making decisions.
              FinSight was built to remove that gap.
            </p>
          </div>

          <div className="mt-14 grid gap-5 md:grid-cols-3">
            {PROBLEMS.map((p, i) => (
              <article key={p.title} className="lp-panel lp-panel-hover p-6" data-reveal style={delay(i * 120)}>
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[11px] tracking-wider text-bad/90">0{i + 1} · {p.tag.toUpperCase()}</span>
                  <span className="h-1.5 w-1.5 rounded-full bg-bad/80" />
                </div>
                <h3 className="mt-4 text-lg font-semibold text-ink">{p.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-ink-muted">{p.body}</p>
              </article>
            ))}
          </div>

          <div className="mt-16 grid items-center gap-8 md:grid-cols-[1fr_auto_1fr]" data-reveal="scale">
            <div className="text-center md:text-right">
              <div className="font-mono text-[11px] text-ink-faint">BEFORE</div>
              <p className="mt-2 text-xl font-display font-semibold">
                <span className="lp-strike">Clean it. Check it. Hope it's right.</span>
              </p>
            </div>
            <div className="mx-auto grid h-12 w-12 place-items-center rounded-full border border-line-strong text-brand-strong">
              →
            </div>
            <div className="text-center md:text-left">
              <div className="font-mono text-[11px] text-brand-strong">WITH {BRAND.name.toUpperCase()}</div>
              <p className="mt-2 text-xl font-display font-semibold text-ink">Upload. Understand. Decide — with evidence.</p>
            </div>
          </div>
        </section>

        {/* ------------------------------------------------ How it works */}
        <section id="how" className="lp-section">
          <div className="grid gap-14 lg:grid-cols-[0.85fr_1.15fr]">
            <div className="lg:sticky lg:top-28 lg:self-start">
              <div className="lp-eyebrow" data-reveal>
                How it works
              </div>
              <h2 className="lp-h2 mt-4" data-reveal style={delay(80)}>
                From raw file to a decision in four steps.
              </h2>
              <p className="lp-lead mt-5" data-reveal style={delay(160)}>
                No setup, no data engineering. Scroll through the flow you'll use inside the workspace.
              </p>
              <div className="mt-8 hidden lg:block" data-reveal style={delay(240)}>
                <StepPreview index={activeStep} />
              </div>
            </div>

            <div ref={stepsRef} className="lp-steps relative">
              <div className="lp-rail" aria-hidden />
              <ol className="space-y-16 lg:space-y-28 lg:py-10">
                {STEPS.map((s, i) => (
                  <li key={s.n} className={`lp-step flex gap-6 ${i <= activeStep ? "is-active" : ""}`}>
                    <span className="lp-step-dot">{s.n}</span>
                    <div className="pt-1.5">
                      <h3 className="text-xl font-display font-semibold text-ink">{s.title}</h3>
                      <p className="mt-2 max-w-lg text-[15px] leading-relaxed text-ink-muted">{s.body}</p>
                      <div className="mt-4 flex flex-wrap gap-2">
                        {s.chips.map((c) => (
                          <span key={c} className="rounded-md border border-line-strong bg-bg-soft px-2.5 py-1 font-mono text-[11px] text-ink-muted">
                            {c}
                          </span>
                        ))}
                      </div>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        {/* ------------------------------------------------ Analysis modes */}
        <section id="analyses" className="lp-section">
          <div className="mx-auto max-w-2xl text-center">
            <div className="lp-eyebrow" data-reveal>
              Three ways to analyse
            </div>
            <h2 className="lp-h2 mt-4" data-reveal style={delay(80)}>
              One dataset. Three questions every business asks.
            </h2>
          </div>

          <div className="mt-14 grid gap-5 lg:grid-cols-3">
            {MODES.map((m, i) => (
              <article key={m.title} className="lp-panel lp-panel-hover flex flex-col p-7" data-reveal style={delay(i * 130)}>
                <span className="lp-mode-icon">{m.icon}</span>
                <h3 className="mt-5 text-lg font-semibold text-ink">{m.title}</h3>
                <p className="mt-1 text-sm italic text-ink-faint">“{m.q}”</p>
                <ul className="mt-5 space-y-2.5 text-sm text-ink-muted">
                  {m.points.map((pt) => (
                    <li key={pt} className="flex gap-2.5">
                      <svg viewBox="0 0 16 16" className="mt-0.5 h-4 w-4 shrink-0 text-brand" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M3.5 8.5l3 3 6-7" />
                      </svg>
                      {pt}
                    </li>
                  ))}
                </ul>
              </article>
            ))}
          </div>

          <div className="mt-16" data-reveal>
            <p className="mb-5 text-center font-mono text-[11px] tracking-wider text-ink-faint">
              INDUSTRY-AWARE · METRICS ADAPT TO YOUR SECTOR
            </p>
            <div className="lp-marquee">
              {[0, 1].map((dup) => (
                <div key={dup} className="lp-marquee-track" aria-hidden={dup === 1}>
                  {INDUSTRIES.map((d) => (
                    <span key={d} className="rounded-full border border-line-strong bg-bg-soft px-4 py-2 text-sm text-ink-muted whitespace-nowrap">
                      {d}
                    </span>
                  ))}
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* ------------------------------------------------ Assistant */}
        <section id="assistant" className="lp-section">
          <div className="grid items-center gap-14 lg:grid-cols-2">
            <div>
              <div className="lp-eyebrow" data-reveal>
                Evidence-grounded AI
              </div>
              <h2 className="lp-h2 mt-4" data-reveal style={delay(80)}>
                An assistant that shows its work.
              </h2>
              <p className="lp-lead mt-5" data-reveal style={delay(160)}>
                Ask anything about your analysis. The assistant answers only from your data and attaches an evidence card
                to every claim, so you always know which numbers were reported, which were calculated, and which are
                estimates or scenarios.
              </p>
              <div className="mt-7 flex flex-wrap gap-2" data-reveal style={delay(240)}>
                {STATUS_PILLS.map((s) => (
                  <span key={s.label} className="lp-pill" style={{ color: s.color, borderColor: `${s.color}55`, background: `${s.color}12` }}>
                    <span className="h-1.5 w-1.5 rounded-full" style={{ background: s.color }} />
                    {s.label}
                  </span>
                ))}
              </div>
            </div>

            <div className="lp-panel p-5" data-reveal="right">
              <div className="flex items-center justify-between border-b border-line pb-3">
                <span className="text-sm font-medium text-ink">AI Assistant</span>
                <span className="font-mono text-[10.5px] text-ink-faint">Grounded on: sample_financials.csv</span>
              </div>
              <div className="mt-5 flex justify-end">
                <div className="max-w-[80%] rounded-xl rounded-br-sm bg-brand/15 px-4 py-2.5 text-sm text-ink">
                  Why did our net margin drop last quarter?
                </div>
              </div>
              <div className="mt-4 max-w-[92%] rounded-xl rounded-bl-sm border border-line bg-bg-soft px-4 py-3 text-sm leading-relaxed text-ink-muted">
                Revenue held steady, but <span className="text-ink">operating expenses grew faster than revenue</span>,
                which compressed the margin. The largest contributor was cost of goods sold.
                <div className="mt-3 rounded-lg border border-line-strong bg-bg-card p-3">
                  <div className="flex items-center justify-between font-mono text-[10.5px] text-ink-faint">
                    <span>EVIDENCE</span>
                    <span className="lp-pill" style={{ color: "#2dd4bf", borderColor: "#2dd4bf55", background: "#2dd4bf12" }}>
                      CALCULATED
                    </span>
                  </div>
                  <div className="mt-2 grid grid-cols-3 gap-2 font-mono text-[11px]">
                    <Evidence k="net_margin" v="▼ trend" tone="bad" />
                    <Evidence k="opex_growth" v="> rev" tone="warn" />
                    <Evidence k="cogs_share" v="largest" tone="ink" />
                  </div>
                </div>
              </div>
              <div className="mt-4 flex items-center gap-2 text-xs text-ink-faint">
                <span className="lp-typing">
                  <span />
                  <span />
                  <span />
                </span>
                Illustrative example
              </div>
            </div>
          </div>
        </section>

        {/* ------------------------------------------------ Outcomes */}
        <section id="benefits" className="lp-section">
          <div className="max-w-2xl">
            <div className="lp-eyebrow" data-reveal>
              What you get
            </div>
            <h2 className="lp-h2 mt-4" data-reveal style={delay(80)}>
              Less time preparing data. More time deciding.
            </h2>
          </div>
          <div className="mt-14 grid gap-px overflow-hidden rounded-2xl border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
            {OUTCOMES.map((o, i) => (
              <div key={o.title} className="bg-[#101215] p-7 transition-colors hover:bg-[#14171b]" data-reveal style={delay((i % 3) * 110)}>
                <span className="font-mono text-[11px] text-brand-strong">0{i + 1}</span>
                <h3 className="mt-3 text-base font-semibold text-ink">{o.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-ink-muted">{o.body}</p>
              </div>
            ))}
          </div>
        </section>

        {/* ------------------------------------------------ Final CTA */}
        <section className="lp-section overflow-hidden text-center">
          <div
            aria-hidden
            className="pointer-events-none absolute inset-0"
            style={{ background: "radial-gradient(50% 60% at 50% 100%, rgba(16,185,129,0.14), transparent 70%)" }}
          />
          <div className="relative" data-reveal="scale">
            <h2 className="lp-h2 mx-auto max-w-3xl">Bring a dataset. Leave with a decision.</h2>
            <p className="lp-lead mx-auto mt-5 max-w-xl">
              Upload your first file and see its full profile in moments — then run the analysis that answers your
              question.
            </p>
            <div className="mt-9 flex flex-wrap justify-center gap-3">
              <Link to={startHref} state={loginState} className="lp-btn lp-btn-primary">
                {authenticated ? "Open workspace" : "Get started"} <span aria-hidden>→</span>
              </Link>
              <a href="#how" className="lp-btn lp-btn-ghost">
                Revisit how it works
              </a>
            </div>
          </div>
        </section>

        <footer className="flex flex-col items-center justify-between gap-3 border-t border-line-soft px-10 py-7 text-xs text-ink-faint sm:flex-row">
          <span className="flex items-center gap-2">
            <Logo className="h-4 w-4 text-brand" /> {BRAND.name} · {BRAND.tagline}
          </span>
          <span>{BRAND.footer}</span>
        </footer>
      </div>
    </div>
  );
}

/* ==========================================================================
   Nav + Hero
   ========================================================================== */

function Nav({
  startHref,
  loginState,
  authenticated,
}: {
  startHref: string;
  loginState?: { from: string };
  authenticated: boolean;
}) {
  return (
    <header className="lp-nav">
      <div className="mx-auto grid max-w-[1240px] grid-cols-[1fr_auto_1fr] items-center px-6 py-3.5 md:px-10">
        <nav className="hidden items-center gap-7 md:flex">
          <a href="#problem" className="lp-nav-link">Problem</a>
          <a href="#how" className="lp-nav-link">How it works</a>
          <a href="#analyses" className="lp-nav-link">Analyses</a>
          <a href="#assistant" className="lp-nav-link">AI Assistant</a>
        </nav>
        <a href="#top" className="flex items-center gap-2.5 justify-self-start md:justify-self-center" aria-label={`${BRAND.name} home`}>
          <Logo className="h-7 w-7 text-brand" />
          <span className="font-display text-[15px] font-semibold tracking-tight">{BRAND.name}</span>
        </a>
        <div className="flex items-center justify-end gap-3">
          {!authenticated && (
            <Link to="/login" state={loginState} className="lp-nav-link hidden sm:inline">
              Sign in
            </Link>
          )}
          <Link to={startHref} state={loginState} className="lp-btn lp-btn-ghost !py-2 !text-[13px]">
            {authenticated ? "Open workspace" : "Get started"} <span aria-hidden>»</span>
          </Link>
        </div>
      </div>
    </header>
  );
}

const SLOT_STYLE: Record<number, { x: number; y: number; rz: number; ry: number; s: number; z: number }> = {
  [-2]: { x: -300, y: 34, rz: -9, ry: 18, s: 0.82, z: 1 },
  [-1]: { x: -165, y: 12, rz: -4.5, ry: 10, s: 0.92, z: 2 },
  0: { x: 0, y: -6, rz: 0, ry: 0, s: 1.08, z: 5 },
  1: { x: 165, y: 12, rz: 4.5, ry: -10, s: 0.92, z: 2 },
  2: { x: 300, y: 34, rz: 9, ry: -18, s: 0.82, z: 1 },
};

function Hero({
  heroRef,
  startHref,
  loginState,
}: {
  heroRef: React.RefObject<HTMLElement>;
  startHref: string;
  loginState?: { from: string };
}) {
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);
  const n = FEATURES.length;

  useEffect(() => {
    if (paused) return;
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reduce) return;
    const t = window.setInterval(() => setActive((a) => (a + 1) % n), 3600);
    return () => window.clearInterval(t);
  }, [paused, n]);

  const go = useCallback((i: number) => setActive(((i % n) + n) % n), [n]);
  const current = FEATURES[active];

  return (
    <section id="top" ref={heroRef} className="lp-hero">
      <div className="lp-grid-bg" aria-hidden />
      <span className="lp-tick" style={{ left: -5, top: 20 }} aria-hidden />
      <span className="lp-tick" style={{ right: -5, top: 20 }} aria-hidden />

      <div
        className="lp-fan"
        onMouseEnter={() => setPaused(true)}
        onMouseLeave={() => setPaused(false)}
        role="group"
        aria-roledescription="carousel"
        aria-label="What FinSight delivers"
      >
        {FEATURES.map((f, i) => {
          let slot = i - active;
          if (slot > 2) slot -= n;
          if (slot < -2) slot += n;
          const st = SLOT_STYLE[slot];
          const style: CSSProperties = {
            zIndex: st.z,
            transform: `translate3d(calc(${st.x}px * var(--fan-k) * (1 + var(--hero-p) * 0.55)), calc(${st.y}px + var(--hero-p) * ${Math.abs(slot) * 26}px), 0) rotateZ(calc(${st.rz}deg * (1 + var(--hero-p)))) rotateY(${st.ry}deg) scale(${st.s})`,
          };
          return (
            <div
              key={f.key}
              className="lp-card"
              data-slot={slot}
              style={style}
              onClick={() => go(i)}
              onKeyDown={onActivateKey(() => go(i))}
              role="button"
              tabIndex={slot === 0 ? -1 : 0}
              aria-label={slot === 0 ? f.label : `Show ${f.label}`}
              aria-current={slot === 0}
            >
              <div className="flex items-start justify-between">
                <span className="lp-card-title">{f.title}</span>
                <span className="lp-card-id">{f.id}</span>
              </div>
              <div className="lp-card-visual" key={slot === 0 ? `on-${active}` : "off"}>
                {f.visual}
              </div>
              <div className="lp-card-foot">
                <span>{f.foot[0]}</span>
                <span>{f.foot[1]}</span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Caption explaining the active card */}
      <div className="lp-caption mt-6" aria-live="polite">
        <div key={current.key} className="lp-caption-inner">
          <div className="font-mono text-[11px] tracking-wider text-brand-strong">
            {current.id} · {current.label.toUpperCase()}
          </div>
          <p className="mt-1.5 text-[13.5px] leading-relaxed text-ink-muted">{current.benefit}</p>
        </div>
      </div>
      <div className="lp-dots mt-3 flex gap-1.5">
        {FEATURES.map((f, i) => (
          <button key={f.key} type="button" aria-label={`Show ${f.label}`} aria-current={i === active} onClick={() => go(i)} />
        ))}
      </div>

      <h1 className="lp-headline mt-9">
        Turn raw data into
        <br />
        confident decisions
      </h1>
      <p className="mt-5 max-w-xl text-center text-[15px] leading-relaxed text-ink-muted">
        {BRAND.name} ingests any financial dataset, understands it automatically, and delivers self, merger and benchmark
        analysis — with an AI assistant that cites the evidence behind every answer.
      </p>
      <div className="mt-8 flex flex-wrap justify-center gap-3">
        <Link to={startHref} state={loginState} className="lp-btn lp-btn-primary">
          <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="currentColor" aria-hidden>
            <path d="M2 14V9h2v3h8V4H9V2h5v12H2zm5.3-5.3L5.9 7.3 10.2 3H7V1h6v6h-2V3.8L7.3 8.7z" />
          </svg>
          Launch workspace
        </Link>
        <a href="#how" className="lp-btn lp-btn-ghost">
          See how it works
        </a>
      </div>

      <div className="mt-auto flex w-full max-w-[1160px] items-end justify-between gap-6 pt-12 text-[11.5px] text-ink-faint">
        <div className="hidden items-center gap-3 sm:flex">
          <span>Works with:</span>
          {["CSV", "Excel", "JSON", "Parquet", "SQL"].map((f) => (
            <span key={f} className="font-mono text-ink-muted">{f}</span>
          ))}
        </div>
        <a href="#problem" className="mx-auto flex flex-col items-center gap-2 sm:mx-0" aria-label="Scroll to learn more">
          <span className="lp-scroll-cue" />
        </a>
        <span className="hidden sm:inline">Scroll to explore</span>
      </div>
    </section>
  );
}

/* ==========================================================================
   Step preview (sticky panel that changes as you scroll the steps)
   ========================================================================== */

function StepPreview({ index }: { index: number }) {
  const previews = [<ProfileVisual key="0" />, <ProfileVisual key="1" quality />, <HealthVisual key="2" />, <AskVisual key="3" />];
  const labels = ["Upload → Detect → Validate", "Understand · Quality score", "Analyse · Health & trends", "Ask · Evidence"];
  return (
    <div className="lp-panel p-4">
      <div className="mb-3 flex items-center justify-between font-mono text-[11px] text-ink-faint">
        <span>Step {STEPS[index].n}</span>
        <span className="text-brand-strong">{labels[index]}</span>
      </div>
      <div key={index} className="lp-card-visual lp-caption-inner h-48 !m-0">
        {previews[index]}
      </div>
    </div>
  );
}

/* ==========================================================================
   Card visuals — small, professional, illustrative product glimpses
   ========================================================================== */

function ProfileVisual({ quality = false }: { quality?: boolean }) {
  const cols = [0.9, 0.62, 1, 0.48, 0.8, 0.7, 0.95];
  return (
    <svg viewBox="0 0 160 140" className="h-full w-full" aria-hidden>
      {cols.map((v, i) => (
        <g key={i}>
          <rect x={14 + i * 19} y={20} width={12} height={84} rx={2} fill="#1d2127" />
          <rect
            className="lp-bar"
            style={{ animationDelay: `${i * 70}ms` }}
            x={14 + i * 19}
            y={20 + 84 * (1 - v)}
            width={12}
            height={84 * v}
            rx={2}
            fill={v < 0.55 ? "#eab308" : "#10b981"}
            opacity={0.85}
          />
        </g>
      ))}
      <line x1="10" y1="112" x2="150" y2="112" stroke="#2a2e36" />
      <text x="14" y="128" fill="#8b929c" fontSize="8.5" fontFamily="IBM Plex Mono">
        {quality ? "fill rate / col" : "7 cols · typed"}
      </text>
      <rect x="104" y="120" width="44" height="14" rx="7" fill="#0f241e" stroke="#10b98166" />
      <text x="126" y="130" fill="#34d399" fontSize="8" textAnchor="middle" fontFamily="IBM Plex Mono">
        Q 94
      </text>
    </svg>
  );
}

function HealthVisual() {
  const r = 30;
  const c = 2 * Math.PI * r;
  return (
    <svg viewBox="0 0 160 140" className="h-full w-full" aria-hidden>
      <circle cx="50" cy="56" r={r} fill="none" stroke="#1f2329" strokeWidth="7" />
      <circle
        cx="50"
        cy="56"
        r={r}
        fill="none"
        stroke="#10b981"
        strokeWidth="7"
        strokeLinecap="round"
        strokeDasharray={c}
        strokeDashoffset={c * 0.18}
        style={{ ["--c" as string]: c } as CSSProperties}
        transform="rotate(-90 50 56)"
        className="lp-ring"
      />
      <text x="50" y="60" fill="#f3f4f6" fontSize="16" fontWeight="700" textAnchor="middle" fontFamily="Manrope">
        82
      </text>
      <text x="50" y="102" fill="#8b929c" fontSize="8" textAnchor="middle" fontFamily="IBM Plex Mono">
        health
      </text>
      <path d="M92 86 L104 78 L114 82 L126 64 L138 68 L150 46" fill="none" stroke="#2dd4bf" strokeWidth="2" strokeLinecap="round" className="lp-draw" />
      <path d="M150 46 L158 36" fill="none" stroke="#2dd4bf" strokeDasharray="3 3" strokeWidth="1.5" opacity="0.6" />
      <text x="92" y="102" fill="#8b929c" fontSize="8" fontFamily="IBM Plex Mono">
        trend + forecast
      </text>
      <rect x="14" y="116" width="132" height="14" rx="3" fill="#15181c" />
      <text x="20" y="126" fill="#9ca3af" fontSize="7.5" fontFamily="IBM Plex Mono">
        margin · liquidity · growth
      </text>
    </svg>
  );
}

function MergeVisual() {
  return (
    <svg viewBox="0 0 160 140" className="h-full w-full" aria-hidden>
      <circle cx="62" cy="62" r="34" fill="#10b98118" stroke="#10b981" strokeWidth="1.5" />
      <circle cx="98" cy="62" r="34" fill="#2dd4bf14" stroke="#2dd4bf" strokeWidth="1.5" />
      <path d="M80 33.5 A34 34 0 0 1 80 90.5 A34 34 0 0 1 80 33.5" fill="#34d39955" />
      <text x="46" y="65" fill="#d1d5db" fontSize="9" textAnchor="middle" fontFamily="IBM Plex Mono">You</text>
      <text x="114" y="65" fill="#d1d5db" fontSize="9" textAnchor="middle" fontFamily="IBM Plex Mono">Target</text>
      <text x="80" y="114" fill="#8b929c" fontSize="8" textAnchor="middle" fontFamily="IBM Plex Mono">
        synergy overlap
      </text>
      <rect x="44" y="120" width="72" height="14" rx="7" fill="#0f241e" stroke="#10b98166" />
      <text x="80" y="130" fill="#34d399" fontSize="8" textAnchor="middle" fontFamily="IBM Plex Mono">
        fit: attractive
      </text>
    </svg>
  );
}

function BenchVisual() {
  const rows = [
    { k: "margin", you: 0.72, mkt: 0.6 },
    { k: "growth", you: 0.45, mkt: 0.68 },
    { k: "opex", you: 0.58, mkt: 0.52 },
    { k: "cash", you: 0.38, mkt: 0.62 },
  ];
  return (
    <svg viewBox="0 0 160 140" className="h-full w-full" aria-hidden>
      {rows.map((r, i) => {
        const y = 18 + i * 26;
        const lag = r.you < r.mkt;
        return (
          <g key={r.k}>
            <text x="12" y={y + 8} fill="#8b929c" fontSize="8" fontFamily="IBM Plex Mono">{r.k}</text>
            <rect x="50" y={y} width="98" height="10" rx="2" fill="#1d2127" />
            <rect className="lp-bar-x" style={{ animationDelay: `${i * 90}ms` }} x="50" y={y} width={98 * r.you} height="10" rx="2" fill={lag ? "#eab308" : "#10b981"} opacity="0.85" />
            <line x1={50 + 98 * r.mkt} x2={50 + 98 * r.mkt} y1={y - 3} y2={y + 13} stroke="#f3f4f6" strokeWidth="1.5" />
          </g>
        );
      })}
      <text x="12" y="130" fill="#8b929c" fontSize="7.5" fontFamily="IBM Plex Mono">bar = you · line = market</text>
    </svg>
  );
}

function AskVisual() {
  return (
    <svg viewBox="0 0 160 140" className="h-full w-full" aria-hidden>
      <rect x="62" y="14" width="86" height="22" rx="8" fill="#10b98126" />
      <text x="70" y="28" fill="#e5e7eb" fontSize="8" fontFamily="Inter">Why did margin drop?</text>
      <rect x="12" y="44" width="122" height="54" rx="8" fill="#171a1f" stroke="#2a2e36" />
      <rect x="20" y="52" width="92" height="5" rx="2.5" fill="#3a3f48" />
      <rect x="20" y="62" width="74" height="5" rx="2.5" fill="#3a3f48" />
      <rect x="20" y="74" width="106" height="18" rx="4" fill="#0e2222" stroke="#2dd4bf55" />
      <text x="26" y="86" fill="#2dd4bf" fontSize="7.5" fontFamily="IBM Plex Mono">EVIDENCE · CALCULATED</text>
      <g fontFamily="IBM Plex Mono" fontSize="6.5">
        <rect x="12" y="108" width="40" height="12" rx="6" fill="none" stroke="#34d39966" />
        <text x="32" y="116.5" fill="#34d399" textAnchor="middle">REPORTED</text>
        <rect x="56" y="108" width="44" height="12" rx="6" fill="none" stroke="#eab30866" />
        <text x="78" y="116.5" fill="#eab308" textAnchor="middle">ESTIMATED</text>
        <rect x="104" y="108" width="44" height="12" rx="6" fill="none" stroke="#a78bfa66" />
        <text x="126" y="116.5" fill="#a78bfa" textAnchor="middle">SCENARIO</text>
      </g>
    </svg>
  );
}

/* ==========================================================================
   Small helpers
   ========================================================================== */

function Evidence({ k, v, tone }: { k: string; v: string; tone: "bad" | "warn" | "ink" }) {
  const color = tone === "bad" ? "text-bad" : tone === "warn" ? "text-warn" : "text-ink";
  return (
    <div className="rounded border border-line bg-bg-soft px-2 py-1.5">
      <div className="truncate text-ink-faint">{k}</div>
      <div className={`mt-0.5 ${color}`}>{v}</div>
    </div>
  );
}

function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <circle cx="16" cy="16" r="12" fill="none" stroke="currentColor" strokeWidth="1.6" opacity="0.45" />
      <path d="M10 21 14 16l3.2 2.4L22.5 11" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="22.5" cy="11" r="2.2" fill="currentColor" />
    </svg>
  );
}

function delay(ms: number): CSSProperties {
  return { ["--d" as string]: `${ms}ms` } as CSSProperties;
}

function clamp(v: number, lo: number, hi: number) {
  return Math.min(hi, Math.max(lo, v));
}

/** Adds `.is-in` to every [data-reveal] element as it enters the viewport. */
function useScrollReveal(rootRef: React.RefObject<HTMLElement>) {
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const els = Array.from(root.querySelectorAll<HTMLElement>("[data-reveal]"));
    if (typeof IntersectionObserver === "undefined") {
      els.forEach((el) => el.classList.add("is-in"));
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            e.target.classList.add("is-in");
            io.unobserve(e.target);
          }
        }
      },
      { threshold: 0.15, rootMargin: "0px 0px -8% 0px" },
    );
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, [rootRef]);
}

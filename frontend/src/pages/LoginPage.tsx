import { FormEvent, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { BRAND } from "@/config/brand";

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!email.trim() || !password.trim()) {
      setError("Enter your email and password to continue.");
      return;
    }
    window.localStorage.setItem("finsight.authenticated", "true");
    const destination = (location.state as { from?: string } | null)?.from ?? "/datasets";
    navigate(destination, { replace: true });
  }

  return (
    <main className="login-page min-h-screen px-4 py-8 md:px-10 flex items-center justify-center">
      <div className="w-full max-w-6xl overflow-hidden rounded-xl border border-line-strong bg-bg-card shadow-elev grid md:grid-cols-[1.15fr_0.85fr]">
        {/* Left graphite preview panel */}
        <section className="login-visual relative hidden min-h-[580px] flex-col justify-between overflow-hidden p-10 md:flex border-r border-line">
          <div className="relative z-10 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="brand-mark">
                <BrandLogo />
              </span>
              <div>
                <div className="text-sm font-display font-semibold text-ink">{BRAND.name}</div>
                <div className="text-[11px] text-ink-faint">
                  {BRAND.tagline}
                </div>
              </div>
            </div>
            <span className="chip font-mono text-[11px] text-good border-good/30 bg-good-soft/60">
              <span className="h-1.5 w-1.5 rounded-full bg-good" />
              Terminal ready
            </span>
          </div>

          <div className="relative z-10 space-y-6 max-w-lg">
            <div>
              <div className="eyebrow mb-2.5">Financial decision intelligence</div>
              <h1 className="text-3xl lg:text-4xl font-display font-semibold leading-tight tracking-tight text-ink">
                Turn raw financial datasets into verifiable decisions.
              </h1>
              <p className="mt-4 text-sm leading-relaxed text-ink-muted">
                Automated schema profiling, multi-dimensional quality scoring, M&amp;A scenario modeling, and evidence-grounded AI Q&amp;A.
              </p>
            </div>

            <div className="panel-strip p-4">
              <div className="flex items-center justify-between text-[11px] font-mono text-ink-faint mb-3">
                <span>Pipeline architecture</span>
                <span className="text-brand">Phase 1 → Phase 3</span>
              </div>
              <svg viewBox="0 0 360 72" className="w-full h-16" aria-hidden>
                <defs>
                  <linearGradient id="loginSpark" x1="0" y1="0" x2="360" y2="0" gradientUnits="userSpaceOnUse">
                    <stop offset="0" stopColor="#10b981" />
                    <stop offset="0.5" stopColor="#14b8a6" />
                    <stop offset="1" stopColor="#34d399" />
                  </linearGradient>
                </defs>
                <path
                  d="M 8 56 L 56 44 L 104 49 L 152 31 L 200 35 L 248 20 L 296 24 L 352 10"
                  fill="none"
                  stroke="url(#loginSpark)"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                {[
                  [8, 56],
                  [104, 49],
                  [200, 35],
                  [296, 24],
                  [352, 10],
                ].map(([cx, cy], idx) => (
                  <circle
                    key={idx}
                    cx={cx}
                    cy={cy}
                    r="3.2"
                    fill="#131518"
                    stroke="#10b981"
                    strokeWidth="2"
                  />
                ))}
              </svg>
            </div>
          </div>

          <div className="relative z-10 panel-strip grid grid-cols-3 divide-x divide-line text-xs text-ink-muted">
            <div className="p-3.5">
              <div className="text-[11px] font-mono text-ink-faint">01 · Ingest</div>
              <div className="mt-1 font-medium text-ink">Profile &amp; Quality</div>
            </div>
            <div className="p-3.5">
              <div className="text-[11px] font-mono text-ink-faint">02 · Model</div>
              <div className="mt-1 font-medium text-ink">Self · M&amp;A · Bench</div>
            </div>
            <div className="p-3.5">
              <div className="text-[11px] font-mono text-ink-faint">03 · Verify</div>
              <div className="mt-1 font-medium text-ink">Evidence AI</div>
            </div>
          </div>
        </section>

        {/* Right sign-in form */}
        <section className="flex items-center p-7 sm:p-11 bg-bg-card">
          <form className="w-full max-w-sm mx-auto" onSubmit={submit}>
            <div className="mb-8 md:hidden flex items-center gap-3">
              <span className="brand-mark">
                <BrandLogo />
              </span>
              <div>
                <div className="text-sm font-semibold text-ink">{BRAND.name}</div>
                <div className="text-[10px] uppercase tracking-[0.14em] text-ink-faint">
                  {BRAND.tagline}
                </div>
              </div>
            </div>

            <div className="eyebrow">Workspace access</div>
            <h2 className="mt-2 text-2xl sm:text-3xl font-semibold tracking-tight text-ink">
              Sign in to {BRAND.name}
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-ink-muted">
              Enter your analyst credentials to open your datasets and financial intelligence terminal.
            </p>

            <div className="mt-8 space-y-4">
              <div>
                <label className="block text-xs font-medium text-ink-muted mb-1.5" htmlFor="email">
                  Work email
                </label>
                <input
                  id="email"
                  className="input w-full"
                  type="email"
                  autoComplete="email"
                  placeholder="analyst@company.com"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-ink-muted mb-1.5" htmlFor="password">
                  Password
                </label>
                <input
                  id="password"
                  className="input w-full"
                  type="password"
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
              </div>
            </div>

            {error && (
              <p className="mt-3 rounded-lg border border-bad/40 bg-bad-soft px-3 py-2 text-xs text-bad" role="alert">
                {error}
              </p>
            )}

            <button className="btn-primary mt-6 w-full justify-center py-2.5" type="submit">
              Enter workspace <span aria-hidden>→</span>
            </button>

            <p className="mt-6 text-center text-[11px] text-ink-faint">
              Provenance-first financial intelligence · All metrics strictly traced.
            </p>
          </form>
        </section>
      </div>
    </main>
  );
}

function BrandLogo() {
  return (
    <svg viewBox="0 0 32 32" aria-hidden className="h-5 w-5">
      <circle cx="16" cy="16" r="11" fill="none" stroke="currentColor" strokeWidth="1.5" opacity="0.45" />
      <path d="M10.5 20.5 14.2 16l3 2.2 5-7" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="22.2" cy="11.2" r="2.1" fill="currentColor" />
    </svg>
  );
}

# Accuracy Audit — numbers, suggestions, solutions and AI output

**Date:** 2026-12-06 · **Scope:** can a business owner rely on what the app tells them? · **Separate from** the code/security audit in `AUDIT-2026-12-05.md`.

## Verdict

**Not yet reliable enough to act on without checking.**

**What you can trust.** The headline arithmetic is right in every case tested:
- Totals, margins and growth.
- NPV/IRR.
- The profit maths inside each proposed solution.

**What you can't trust yet.** Four kinds of output are wrong or misleading in ways a user cannot see:
- **Return and turnover ratios:** ROA, ROE, asset turnover and inventory turnover are overstated about 2×. ROE even shows +592% for a loss-making company.
- **Forecasts:** the "per year" figure is actually one month's value, about 10× too low.
- **The what-if scenario:** its profit change comes from mixing two definitions of cost.
- **Silently dropped columns:** whole-number columns that rarely change are thrown away, so liquidity and leverage disappear from the score and the chat.

**Advice quality is uneven:**
- **The Groq briefing** is the best advice in the product. On a near-insolvent retailer it correctly said "critical", flagged negative equity and the cash crisis, and asked for financing.
- **The rule-based recommendations, Solutions planner and chat** for the same company focused on trimming margins. They never mentioned that the company had **under one month of cash**.

| Area | Accuracy | Reliable today? |
|---|---|---|
| Totals, margins, growth % | Exact match on 3 datasets | ✅ Yes |
| NPV / IRR | Exact match (NPV 137,236.03, IRR 15.24%) | ✅ Yes |
| Solutions planner: per-option profit maths | Exact match | ✅ Yes |
| Current ratio, liquidity | Correct **only if** the columns survive profiling (A1) | ⚠️ Sometimes |
| Debt-to-equity / leverage score | Never computed from `total_liabilities` (A2) | ❌ No |
| ROA, ROE, asset & inventory turnover | 2-year totals over a single month-end balance; sign wrong for negative equity (A3) | ❌ No |
| Health score / grade | Grade "A" given with 2 of 5 dimensions missing (A7) | ⚠️ Overstated |
| Revenue forecast | Monthly value labelled as a year; broken back-test (A4) | ❌ No |
| What-if scenario | Profit change comes from mixed definitions (A5) | ❌ No |
| Recommendations / Solutions for a distressed firm | Arithmetic right, priorities wrong (S1–S4) | ❌ Not for turnarounds |
| Groq analyst briefing | Good judgement, inherits upstream errors (G1–G6) | ⚠️ Best part, needs A1–A3 fixed |
| Chat assistant | Correct on single figures; can't answer period, runway or forecast questions (C1–C5) | ⚠️ Partially |

---

## 1. How this was tested

I built synthetic datasets where every correct answer is known in advance, ran them through the real API, and compared each output with a hand calculation. The app ran in local mode; Groq was enabled only for the AI tests.

| Dataset | Shape | What it stresses |
|---|---|---|
| **D1 IT services** | 24 months; revenue +2%/month; COGS 55%; opex flat at 30,000; liabilities flat; growing assets | A healthy company with some constant columns |
| **D2 distressed retailer** | 24 months; revenue −2%/month; GM 28%; rising opex and interest; cash 300K → 5K; current ratio 0.42; **equity −305K**; inventory +35% while sales fall | Does the app spot a near-insolvent business and give the right advice? |
| **D3 quarterly manufacturer** | 8 quarters; +3%/quarter; current ratio 2.0; D/E 0.6 | A short history with decimal values |

Endpoints exercised:
- `/analysis/self` and `/analysis/solutions`.
- `/analysis/scenario` and `/analysis/investment`.
- `/ai/explain` (Groq).
- `/chat/query`, with 9 questions per dataset.
- The forecasting engine, called directly.

---

## 2. What is accurate (verified against hand calculations)

| Check | Expected | App | |
|---|---|---|---|
| D1 total revenue | 3,042,186.25 | 3,042,186.25 | ✅ |
| D1 net profit / net margin | 486,737.85 / 16.0% | 486,737.85 / 16.0% | ✅ |
| D1 gross margin, growth | 45% / +57.7% | 45% / +57.7% | ✅ |
| D2 revenue / net / net margin | 9,605,491.59 / −1,804,462 / −18.79% | same | ✅ |
| D2 operating margin | −12.35% | −12.35% | ✅ |
| D2 current ratio (latest) | 0.419 | 0.419 | ✅ |
| D3 net margin / contribution margin / current ratio | 16.51% / 40% / 2.0 | same | ✅ |
| Investment: NPV @10%, IRR (−1M then 5 × 300K) | 137,236.03 / 15.238% | 137,236.03 / 15.238% | ✅ |
| Investment decision for D2 | Decline: no cash, losses | "NOT RECOMMENDED", cites cash 5,000 and losses | ✅ |
| Solutions: annualised baseline | revenue 4,802,746 (9.6M / 2) | 4,802,745.80 | ✅ |
| Solutions: "cut overheads 8%" | +155,040 / yr | +155,040 | ✅ |
| Solutions: "raise prices 4%, lose 2% volume" | revenue 4,894,958, +161,372 | same | ✅ |
| Distressed firm flagged as distressed | Grade F, high risk | Grade F, 0/100, risk HIGH | ✅ |
| Groq numeric grounding | No invented numbers | 25 and 36 numbers checked, 0 unverified | ✅ |

---

## 3. Calculation accuracy problems

### A1 — Whole-number columns that rarely change are silently dropped (critical)

**Cause:** [`schema.py:149-153`](backend/app/ingestion/schema.py#L149-L153) classes any **integer** column with ≤10 distinct values (and ≤50% unique) as *categorical*. [`metric_extractor.py:82`](backend/app/analysis/metric_extractor.py#L82) uses only *numerical* columns, so these columns never reach any calculation.

**Evidence (D1):** `operating_expenses`, `total_liabilities`, `current_liabilities` and `employees` (whole numbers, constant over 24 months) were all dropped. As a result:
- **Current ratio:** "Unavailable". The true value is **2.58**.
- **D/E:** "Unavailable". The true value is **0.54**.
- **Operating margin:** missing. The true value is **21.3%**.
- **Health score:** liquidity and leverage were not scored.
- **Chat:** to "What is my current ratio?" it answered *"can't be calculated … missing current liabilities"*, although the column is in the file.
- **Groq briefing:** it raised a false **high-severity "thin cash reserves"** alarm on a company that is actually very liquid. It also told the user some fields "are stored as strings", which is false.
- **Chat:** to "What should I do first?" it answered that there are *"no figures for operating expenses"*.

**Who is affected:** any company whose rent, salaries, loans or headcount stay the same for several periods and are typed without decimals. That is very common. D3 escaped only because its values had `.0`.

**Fix:** don't treat an integer column as categorical if its name maps to a financial field, or if its values are large (for example `abs(median) > 1000`). Add a regression test with constant integer financial columns.

### A2 — Debt-to-equity is never computed from total liabilities (high)

**Cause:** the ratio is defined only as `DEBT / EQUITY` ([`ratio_engine.py:106`](backend/app/analysis/ratio_engine.py#L106)). A `total_liabilities` column maps to `LIABILITIES`, not `DEBT`.

**Evidence:** D3 has liabilities of 3.0M and equity of 5.0M, so D/E should be **0.60**; the app shows none. D2 has negative equity, so D/E is meaningless and should be flagged as a solvency red flag; the app shows nothing.

**Consequences:**
- The leverage dimension of the health score is skipped on every dataset tested.
- Chat says *"the dataset does not include any debt figures"*.

**Fix:** fall back to `LIABILITIES / EQUITY` labelled "Liabilities-to-equity". When equity ≤ 0, show "Negative equity: balance-sheet insolvent" instead of a ratio.

### A3 — Return and turnover ratios use 2-year totals over one month-end balance (high)

The app divides the **sum of all periods** of profit or revenue by the **latest** balance. With 24 months of data, the results are inflated about 2×.

| Ratio | App | Correct (last 12 months / average balance) |
|---|---|---|
| D1 ROA | 34.0% | **≈22.1%** |
| D1 ROE | 52.3% | **≈34.8%** |
| D1 asset turnover | 2.13× | **≈1.24×** |
| D2 inventory turnover | 12.85× | **≈6.0×** |
| D2 stock age | 28 days | **≈61 days** |
| D2 ROE | **+591.6%** | **Not meaningful** (loss ÷ negative equity) |

**Consequences:**
- The D2 ROE shows a large *positive* return for a company losing 1.8M.
- The overstated inventory turnover led Groq to praise "inventory turnover is healthy" for a retailer whose stock grew 35% while sales fell 37%.

**Fix:**
- Use a trailing 12 months for flows when the data has periods; annualise otherwise.
- Use average balances.
- Suppress ROE when equity ≤ 0.
- State the period used next to each ratio.

### A4 — Revenue forecast shows one month as a year; the back-test is self-inflicted (high)

[`forecasting_engine.py`](backend/app/analysis/forecasting_engine.py) applies an annual growth rate (+26.8%, correct for 2%/month) to the **last month's** revenue and labels the result "2025".

| | App | Truth |
|---|---|---|
| "2025" base revenue | **199,961** | **2,157,250** (sum of 2025 months) |
| Back-test error | 24.3% | ≈2% with a 1-month step; the 24% comes from applying a year of growth to a one-month step |

There are two further gaps:
- Self-analysis returns `forecasting: {}` and never calls the engine; only Merger and Benchmark do.
- Chat answers "Forecast my revenue for next year" with the *historical total*.

**Fix:** forecast at the data's own frequency and sum to calendar years. Back-test with the same step as the data. Call the engine from Self-analysis and give chat a forecast intent.

### A5 — The what-if scenario mixes two profit definitions (high)

For D2 with price +5% and volume −10%:
- **Baseline profit** is the *reported* net profit, −1,804,462, which includes 618,000 of interest.
- **Projected profit** is revenue − `total_expenditure`, and that expenditure (10,791,954 = COGS + opex) excludes interest.

| | App | Correct |
|---|---|---|
| Projected net profit | −1,714,764 | **−1,641,168** (COGS falls with volume; interest kept) |
| Profit change | +89,698 | **+163,294** |
| Total expenditure change | 0 | **−691,595** (COGS should fall with volume) |
| Break-even revenue | rises 13.8M → 16.3M while the loss *shrinks* | contradicts itself |

**Fix:** compute baseline and projection with the same formula, treat COGS as variable with volume, and keep interest and tax.

### A6 — Percentage change on a negative base

"Net profit trending down (−288.4%)" is a % change from −30K to −116.5K, which is meaningless.

**Fix:** report the absolute change ("loss widened from 30K to 117K a month") when the base is ≤ 0.

### A7 — Health grade overstated when dimensions are missing

D1 is graded **A (96.7)** while liquidity and leverage were not scored.

**Fix:** when fewer than 3 of 5 dimensions are scored, cap the grade or show "Partial score (2/5 dimensions)" prominently.

### A8 — False "ambiguous mapping" warnings

"Ambiguous column mapping detected for: date, cost_of_revenue" appears on standard, clean column names. Users learn to ignore warnings, including the real ones.

---

## 4. Are the suggestions and solutions valid? Do they help?

Test case: **D2**, a retailer with 5,000 cash, losing about 117K a month, negative equity and a current ratio of 0.42. A competent adviser would say:
1. You have **under one month of cash**; secure financing or a capital injection now.
2. You are **balance-sheet insolvent** (equity −305K); talk to lenders.
3. Inventory is up 35% while sales are down 37%; **liquidate excess stock** to raise cash.
4. Close loss-making stores.
5. Only then fine-tune margins.

| What the app said | Valid? | Problem |
|---|---|---|
| Rule recommendations: "Margin recovery program", "Break down operating expenses…", "Review working capital…" | Partly | Generic; the same text appears for healthy D1; no cash, runway or insolvency action |
| "Capital allocation stance: NOT RECOMMENDED … cost overruns on current projects" | Partly | Right call; wording leaks from the real-estate template ("projects", "land cost") into retail, IT and manufacturing |
| **Solutions planner** | Arithmetic ✅, advice ❌ | See S1–S4 |
| **Groq briefing** | ✅ Mostly right | Verdict "critical", negative equity, "cash preservation plan", "short-term financing or equity injection" |
| **Chat "What should I do first?"** | ❌ | "Audit your biggest cost categories and check pricing" — ignores the cash crisis |

**S1 — The plan never says it isn't enough.** The best combined plan (reprice + cut overheads) moves net margin from −18.8% to **−12.0%**. That is still a loss of about 586K a year. The app presents it as the recommended fix and doesn't say it won't reach break-even, how big the gap is, or that restructuring or financing is needed.

**S2 — The same problem is repeated five times.** 9 issues are listed, and 5 of them (negative profitability, net loss, negative margin, grade F and profit trending down) are the same net-margin problem with the **same three options**. `duplicate_of` is set on only one pair.

**S3 — Recommends actions the data can't support.** "Collect overdue receivables" is the top liquidity fix, although the dataset has **no receivables column**; the 0.42 → 0.49 improvement is an assumption shown as a projection.

**S4 — Missing solution types.** There are no options for:
- Cash runway or survival.
- Insolvency or negative equity.
- Inventory liquidation, although inventory rose 35% as sales fell.
- Store closures, although a `store_count` column is present.
- Debt restructuring, although interest coverage is −1.9×.

**For the healthy company (D1):** the only recommendation was "INVEST WITH CAUTION: supply missing project capex, land cost…", which is real-estate wording, and strengths were listed twice ("Positive revenue growth" and "Revenue trending up").

**Fix priorities for advice:**
1. Add a survival check that runs before everything else: runway = cash ÷ monthly loss, and negative equity. When it fires, those issues come first.
2. Merge issues that share the same KPI.
3. Show "closes X% of the gap; Y still needed".
4. Hide options whose inputs are missing (no receivables means no "collect receivables").
5. Make recommendation wording domain-aware.

---

## 5. Groq (AI analyst): where it is correct and where it lags

### Where Groq gives proper output ✅

| # | Evidence |
|---|---|
| G+1 | **Distressed company judged correctly.** Verdict "critical: sustained losses and severe liquidity shortfall threaten solvency"; it catches negative equity (−305K), cash 5,000 and the current ratio of 0.42. This is better than every rule-based output. |
| G+2 | **Right priorities.** "Implement a cash preservation plan" (now) and "Explore short-term financing or equity injection" (high). These are the actions a turnaround adviser would put first. |
| G+3 | **No invented numbers.** The grounding check verified 25 (D1) and 36 (D2) numbers with 0 unverified. Story figures (500K → 314K per month, −37.2%) are correct. |
| G+4 | **Honest when data is missing.** It says "can't be calculated" instead of guessing (current ratio and D/E in D1); the cause is upstream (A1, A2), not the model. |
| G+5 | **Good data understanding.** It correctly described the row grain ("one month for one company") and the time span, and warned not to sum balance-sheet fields across months. |
| G+6 | **Fast and stable.** Briefing in 6–7 s, chat 1–8 s, 0 failures in 20 calls. It uses a model fallback chain (`gpt-oss-120b` / `gpt-oss-20b` / `llama-3.3-70b`). |

### Where Groq lags ❌

| # | Problem | Evidence | Fix |
|---|---|---|---|
| G1 | **Wrong wording that the grounding check misses** | D1: "The company has **doubled revenue**" (actual +57.7%). The check verifies numbers, not words like "doubled" or "tripled" | Extend grounding to multiplier words (doubled, tripled, halved) and compare them with the computed ratio |
| G2 | **Repeats upstream ratio errors as advice** | D2: lists "Inventory turnover is healthy (12.85×)" under *working well*, while stock grew 35% and sales fell 37% (A3) | Fix A3; pass trend context such as the inventory change % in the prompt |
| G3 | **False alarm caused by dropped columns** | D1: "Thin cash reserves", **high** severity, on a company with a current ratio of 2.58 (A1) | Fix A1 |
| G4 | **Under-rates severity** | D2: negative equity given **medium** severity; it should be high or critical | Add a rule: equity ≤ 0 is always high severity in the prompt and validation |
| G5 | **False data caveats** | "Data types for some numeric fields are stored as strings" (D1) and "Store count is stored as text" (D2). Both are artefacts of A1 | Fix A1 |
| G6 | **Smaller model on the healthy case** | D1 was served by `gpt-oss-20b` and D2 by `gpt-oss-120b`; the D1 errors (G1) came from the smaller model | Prefer the 120b model for briefings; use 20b only as a fallback, and log which one answered |

---

## 6. Where the chat agent lags behind

| # | Question | Correct answer | Agent's answer | Cause |
|---|---|---|---|---|
| C1 | "Which month had the highest revenue?" | Dec 2024 (D1), Jan 2023 (D2) | "Data only gives the total … can't tell" | Chat sees only aggregated metrics, not period series |
| C2 | "How many months of cash runway do I have?" | D2: **under 0.1 month** (5K cash, about 117K monthly loss) | "Monthly burn not provided" | No runway calculation, although net profit by month exists |
| C3 | "Forecast my revenue for next year" | About 2.16M (D1) | D1: returned the **historical total** as if it were the answer; D2: "no trend information" | No forecast intent; misrouted to `metric_lookup` |
| C4 | "What is my debt-to-equity ratio?" | 0.54 (D1), negative equity (D2) | "No debt figures" | A2 |
| C5 | "What should I do first?" | D2: secure cash and financing | Margin audit | Reuses rule recommendations, not the Groq briefing's priorities |
| ✅ | Revenue, net margin, D2 current ratio, "Is my company solvent?" | — | All correct, with evidence and period cited; D2 solvency answer was clear and correct | — |

---

## 7. Fix plan (in priority order)

| Pri | Item | Why first | Size |
|---|---|---|---|
| **P0** | A1: stop dropping whole-number financial columns | Breaks liquidity, leverage, opex, chat and Groq at once | S |
| **P0** | Survival check (runway + negative equity) at the top of recommendations, Solutions and chat (S4, C2, C5) | Prevents the most harmful advice: margin tuning for a company about to run out of cash | M |
| **P0** | A3: trailing-12-month or annualised ratios; ROE hidden when equity ≤ 0 | Return and turnover figures are about 2× wrong, and ROE has the wrong sign | M |
| **P1** | A4: forecast at the data's frequency, summed to years; back-test fixed; wired into Self-analysis and chat (C3) | The forecast is about 10× wrong | M |
| **P1** | A5: one consistent scenario formula, variable COGS | The what-if result is misleading | S |
| **P1** | A2: liabilities-to-equity fallback | Leverage is never scored | S |
| **P1** | S1–S3: merge duplicate issues, show the remaining gap, hide options without data | The Solutions page reads as padded and over-confident | M |
| **P2** | G1, G4, G6: wording check in grounding, severity rules, prefer 120b for briefings | AI polish | S |
| **P2** | C1: give chat access to period series (max/min month, trend) | A common user question | M |
| **P2** | A6, A7, A8: negative-base % change, partial grade, false ambiguity warning | Trust and readability | S |

After the P0 items, re-run this audit; the harness and datasets are described in section 1.

## 8. Not covered

- Multi-company (long-format) files and the real-estate domain KPIs.
- Merger and Benchmark comparisons. Their forecasts use the same engine, so A4 applies.
- Real-world data with missing months or mixed currencies.
- Groq output varies from run to run; the findings above come from one run per dataset.

## 9. Fix status (updated 2026-12-06)

All P0, P1 and P2 items are fixed. Each fix has a test in `backend/tests/test_accuracy_fixes.py`, with chat and AI tests in the existing suites. Backend: 535 passed. Frontend: lint passed, 50 tests passed.

| ID | Status | What changed | Re-measured |
|---|---|---|---|
| A1 | ✅ Fixed | Numbers are treated as category codes only when they are small whole numbers (0–10) and the column name isn't a financial word (`profiling/type_detector.py`) | D1 current ratio missing → 2.58; operating margin → 21.3% |
| A2 | ✅ Fixed | D/E falls back to total liabilities. Equity ≤ 0 → D/E shows "insolvent", ROE is unavailable, and the leverage score is 0 | D1 D/E → 0.54; D2 ROE 591% → unavailable |
| A3 | ✅ Fixed | Flow = last 12 months (or scaled up to 12 months); balance = average over the same window (`analysis/annualize.py`). Used in the ratio engine and the domain analysers | D1 ROE 52.3% → 34.75%; D2 stock age 28 → 60.6 days |
| A4 / C3 | ✅ Fixed | Growth fitted per period and summed into 12-month totals; back-test holds out the last 12 months; added to Self-analysis and chat | D1 2025 revenue 199,961 → 2,157,250 (true value 2,157,250); back-test error 24% → 0% |
| A5 | ✅ Fixed | One cost model: direct costs move with volume (except real estate); interest and tax are held fixed | Matches the hand result of −1,641,168 |
| A6 | ✅ Fixed | Shrinking profits are described in words ("Net loss widened from 30.0K to 116.5K"), not as a % change from a negative base | — |
| A7 | ✅ Fixed | A grade of A is capped at B, with a note, when fewer than 3 dimensions are scored | — |
| A8 | ✅ Fixed | A column match is flagged as uncertain only when its score is low or close to the runner-up | — |
| S1 | ✅ Fixed | Every plan carries an `outlook`. When it doesn't reach break-even or a healthy level, it says so and names the gap | — |
| S2 | ✅ Fixed | Issues with the same KPI and the same set of options are grouped | D2: 14 issues → 5 visible plans |
| S3 | ✅ Fixed | Options that need missing data (receivables, inventory) are removed and listed in `data_caveats` | — |
| S4 / C2 / C5 | ✅ Fixed | New survival check (`analysis/survival.py`): runway, negative equity, and stock building up while sales fall. Placed first in risks, recommendations and Solutions (new runway and solvency plans with bridge loan, equity injection, debt swap and turnaround options), and in chat (cash runway intent) | D2 runway ≈ 1 day; burn 111K a month |
| C1 | ✅ Fixed | New chat intent for the best or worst period | D1 peak month: Dec 2024 |
| C4 | ✅ Fixed (via A1/A2) | — | — |
| G1 | ✅ Fixed | Grounding checks words like "doubled", "tripled" and "halved" against the actual growth figures (`wording_issues`) | — |
| G3 / G5 | ✅ Fixed (via A1) | — | Live re-run: no false "thin cash" alarm or "stored as text" caveats |
| G4 | ✅ Fixed | Survival risks are always forced to high severity after the model answers | Live re-run: negative equity and runway both rated high |
| G6 | ✅ Fixed | Meta reports `analyst_model` and `analyst_fallback` | — |
| — | ✅ Fixed | Broken model arrays (`"{"`, `"point"`, `":"`) are no longer shown as bullet points | Found in the live re-run |
| G2 | ⚠️ Partial | Ratios corrected (A3) and a prompt rule added. In the live re-run, the fallback 20b model still called inventory turnover "healthy" for D2 | — |

**Still open**
- The forecast and survival blocks are in the API, but the frontend has no dedicated card for them. Survival risks do show in the existing lists.
- Combined-company ratios in merger scenarios are not yet on a 12-month basis.
- G2 needs a post-check that blocks "healthy" claims on inventory or turnover when stock is rising while sales fall.

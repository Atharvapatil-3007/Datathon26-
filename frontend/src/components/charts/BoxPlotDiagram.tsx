import { fmtDecimal, fmtInt } from "@/lib/format";

export interface BoxPlotProps {
  label?: string;
  min: number;
  q1: number;
  median?: number | null;
  mean?: number | null;
  q3: number;
  max: number;
  lowerFence?: number | null;
  upperFence?: number | null;
  outliersCount?: number;
  decimals?: number;
}

/**
 * Precision SVG box-and-whisker diagram with Tukey fences and extreme excursion markers.
 * Uses only observed min/q1/median/mean/q3/max/fence values—never fabricates data points.
 */
export function BoxPlotDiagram({
  min,
  q1,
  median,
  mean,
  q3,
  max,
  lowerFence,
  upperFence,
  outliersCount,
  decimals = 2,
}: BoxPlotProps) {
  const candidates = [min, q1, q3, max];
  if (typeof lowerFence === "number" && Number.isFinite(lowerFence)) candidates.push(lowerFence);
  if (typeof upperFence === "number" && Number.isFinite(upperFence)) candidates.push(upperFence);
  const scaleMin = Math.min(...candidates);
  const scaleMax = Math.max(...candidates);
  const span = scaleMax - scaleMin || 1;

  const xOf = (val: number) => 28 + ((val - scaleMin) / span) * 544;

  const whiskerLeft =
    typeof lowerFence === "number" && Number.isFinite(lowerFence)
      ? Math.max(min, lowerFence)
      : min;
  const whiskerRight =
    typeof upperFence === "number" && Number.isFinite(upperFence)
      ? Math.min(max, upperFence)
      : max;

  const hasLowExcursion =
    typeof lowerFence === "number" && Number.isFinite(lowerFence) && min < lowerFence;
  const hasHighExcursion =
    typeof upperFence === "number" && Number.isFinite(upperFence) && max > upperFence;

  const xMin = xOf(min);
  const xMax = xOf(max);
  const xWhiskerL = xOf(whiskerLeft);
  const xWhiskerR = xOf(whiskerRight);
  const xQ1 = xOf(q1);
  const xQ3 = xOf(q3);
  const xMed = typeof median === "number" && Number.isFinite(median) ? xOf(median) : null;
  const xMean = typeof mean === "number" && Number.isFinite(mean) ? xOf(mean) : null;
  const xFenceL =
    typeof lowerFence === "number" && Number.isFinite(lowerFence) ? xOf(lowerFence) : null;
  const xFenceR =
    typeof upperFence === "number" && Number.isFinite(upperFence) ? xOf(upperFence) : null;

  return (
    <div className="space-y-2.5">
      <svg
        viewBox="0 0 600 96"
        className="w-full h-24 overflow-visible"
        role="img"
        aria-label="Box plot dispersion with IQR, median, and outlier fences"
      >
        {/* Horizontal axis baseline */}
        <line x1={28} x2={572} y1={72} y2={72} stroke="#272a30" strokeWidth={1} />

        {/* Tukey fence vertical guides */}
        {xFenceL !== null && (
          <g>
            <line
              x1={xFenceL}
              x2={xFenceL}
              y1={12}
              y2={72}
              stroke="#eab308"
              strokeWidth={1}
              strokeDasharray="3 3"
              opacity={0.75}
            />
            <text
              x={xFenceL}
              y={10}
              textAnchor="middle"
              fill="#eab308"
              fontSize={9}
              fontFamily="'IBM Plex Mono', monospace"
            >
              Fence L
            </text>
          </g>
        )}
        {xFenceR !== null && (
          <g>
            <line
              x1={xFenceR}
              x2={xFenceR}
              y1={12}
              y2={72}
              stroke="#eab308"
              strokeWidth={1}
              strokeDasharray="3 3"
              opacity={0.75}
            />
            <text
              x={xFenceR}
              y={10}
              textAnchor="middle"
              fill="#eab308"
              fontSize={9}
              fontFamily="'IBM Plex Mono', monospace"
            >
              Fence U
            </text>
          </g>
        )}

        {/* Whiskers */}
        <line x1={xWhiskerL} x2={xQ1} y1={42} y2={42} stroke="#6b7280" strokeWidth={1.75} />
        <line x1={xQ3} x2={xWhiskerR} y1={42} y2={42} stroke="#6b7280" strokeWidth={1.75} />
        <line x1={xWhiskerL} x2={xWhiskerL} y1={31} y2={53} stroke="#6b7280" strokeWidth={1.75} />
        <line x1={xWhiskerR} x2={xWhiskerR} y1={31} y2={53} stroke="#6b7280" strokeWidth={1.75} />

        {/* Outlier extension connector when min/max exceeds Tukey fences */}
        {hasLowExcursion && (
          <line
            x1={xMin}
            x2={xWhiskerL}
            y1={42}
            y2={42}
            stroke="#ef4444"
            strokeWidth={1.25}
            strokeDasharray="2 3"
            opacity={0.75}
          />
        )}
        {hasHighExcursion && (
          <line
            x1={xWhiskerR}
            x2={xMax}
            y1={42}
            y2={42}
            stroke="#ef4444"
            strokeWidth={1.25}
            strokeDasharray="2 3"
            opacity={0.75}
          />
        )}

        {/* IQR Box (Q1 to Q3) */}
        <rect
          x={xQ1}
          y={24}
          width={Math.max(4, xQ3 - xQ1)}
          height={36}
          rx={3}
          fill="#10b981"
          fillOpacity={0.22}
          stroke="#10b981"
          strokeWidth={1.75}
        />

        {/* Median vertical bar */}
        {xMed !== null && (
          <line x1={xMed} x2={xMed} y1={22} y2={62} stroke="#14b8a6" strokeWidth={2.5} />
        )}

        {/* Mean diamond marker */}
        {xMean !== null && (
          <polygon
            points={`${xMean},36 ${xMean + 5},42 ${xMean},48 ${xMean - 5},42`}
            fill="#eab308"
            stroke="#131518"
            strokeWidth={1}
          />
        )}

        {/* Observed min & max extreme markers */}
        <circle
          cx={xMin}
          cy={42}
          r={hasLowExcursion ? 4.5 : 3}
          fill={hasLowExcursion ? "#ef4444" : "#9ca3af"}
          stroke="#131518"
          strokeWidth={1.25}
        />
        <circle
          cx={xMax}
          cy={42}
          r={hasHighExcursion ? 4.5 : 3}
          fill={hasHighExcursion ? "#ef4444" : "#9ca3af"}
          stroke="#131518"
          strokeWidth={1.25}
        />

        {/* Scale labels along baseline */}
        <text
          x={xMin}
          y={87}
          textAnchor="start"
          fill={hasLowExcursion ? "#ef4444" : "#9ca3af"}
          fontSize={10}
          fontFamily="'IBM Plex Mono', monospace"
        >
          Min {fmtDecimal(min, decimals)}
        </text>
        {xMed !== null && (
          <text
            x={xMed}
            y={87}
            textAnchor="middle"
            fill="#14b8a6"
            fontSize={10}
            fontFamily="'IBM Plex Mono', monospace"
          >
            Med {fmtDecimal(median, decimals)}
          </text>
        )}
        <text
          x={xMax}
          y={87}
          textAnchor="end"
          fill={hasHighExcursion ? "#ef4444" : "#9ca3af"}
          fontSize={10}
          fontFamily="'IBM Plex Mono', monospace"
        >
          Max {fmtDecimal(max, decimals)}
        </text>
      </svg>

      <div className="flex flex-wrap items-center justify-between gap-3 text-[11px] text-ink-muted font-mono">
        <div className="flex flex-wrap items-center gap-4">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-brand/40 border border-brand" />
            IQR: {fmtDecimal(q1, decimals)} – {fmtDecimal(q3, decimals)}
          </span>
          {median !== undefined && median !== null && (
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-0.5 bg-info" />
              Median: {fmtDecimal(median, decimals)}
            </span>
          )}
          {mean !== undefined && mean !== null && (
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rotate-45 bg-warn" />
              Mean: {fmtDecimal(mean, decimals)}
            </span>
          )}
          {(hasLowExcursion || hasHighExcursion) && (
            <span className="inline-flex items-center gap-1.5 text-bad">
              <span className="h-2 w-2 rounded-full bg-bad" />
              Observed excursion outside Tukey fence
            </span>
          )}
        </div>
        {outliersCount !== undefined && (
          <span className={outliersCount > 0 ? "text-warn" : "text-good"}>
            {fmtInt(outliersCount)} outlier points
          </span>
        )}
      </div>
    </div>
  );
}

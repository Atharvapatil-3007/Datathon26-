/**
 * Shared Recharts institutional palette, gridlines, axis typography,
 * and custom tooltip config using IBM Plex Mono + Inter.
 */

export const CHART_COLORS = {
  brand: "#10b981",
  brandStrong: "#34d399",
  info: "#14b8a6",
  good: "#22c55e",
  warn: "#eab308",
  bad: "#ef4444",
  accent: "#2dd4bf",
  amber: "#d97706",
  slate: "#71717a",
  slateLight: "#a1a1aa",
  grid: "#22252b",
  axis: "#363a43",
  tick: "#9ca3af",
  tickFaint: "#6b7280",
  surface: "#131518",
  card: "#17191d",
} as const;

export const SERIES_PALETTE = [
  CHART_COLORS.brand,
  CHART_COLORS.info,
  "#9ca3af",
  CHART_COLORS.warn,
  CHART_COLORS.accent,
  CHART_COLORS.amber,
  CHART_COLORS.good,
  CHART_COLORS.bad,
];

export const RECHARTS_TOOLTIP = {
  contentStyle: {
    background: "#131518",
    border: "1px solid #363a43",
    borderRadius: 6,
    fontSize: 12,
    fontFamily: "Inter, ui-sans-serif, sans-serif",
    color: "#f3f4f6",
    boxShadow: "0 8px 20px -4px rgba(0, 0, 0, 0.65)",
    padding: "8px 12px",
  },
  labelStyle: {
    color: "#9ca3af",
    fontSize: 11,
    fontFamily: "Manrope, Inter, sans-serif",
    marginBottom: 4,
    fontWeight: 600,
  },
  itemStyle: {
    color: "#f3f4f6",
    fontSize: 12,
    fontFamily: "'IBM Plex Mono', monospace",
    padding: "1px 0",
  },
  cursor: { fill: "rgba(16, 185, 129, 0.07)" },
};

export const AXIS_TICK = {
  fill: "#9ca3af",
  fontSize: 11,
  fontFamily: "'IBM Plex Mono', monospace",
};

export const AXIS_TICK_TEXT = {
  fill: "#e5e7eb",
  fontSize: 11,
  fontFamily: "Inter, sans-serif",
};

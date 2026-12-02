import type { Config } from "tailwindcss";

/**
 * Design tokens for FinSight — Institutional Graphite Financial Intelligence.
 *
 * Typography:
 *   - display: Manrope (headings & analytical titles)
 *   - sans:    Inter (body, tables, UI controls)
 *   - mono:    IBM Plex Mono (numerical telemetry, ratios, technical metadata)
 *
 * Palette:
 *   Neutral carbon/graphite surfaces paired with muted emerald & teal.
 */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: {
          DEFAULT: "#0e0f11",
          soft: "#131518",
          card: "#17191d",
          hover: "#202329",
          elev: "#1c1f24",
        },
        line: {
          DEFAULT: "#272a30",
          strong: "#363a43",
          soft: "#1f2227",
        },
        ink: {
          DEFAULT: "#f3f4f6",
          muted: "#9ca3af",
          faint: "#6b7280",
        },
        brand: {
          DEFAULT: "#10b981", // muted emerald
          muted: "#059669",
          soft: "#0f241e",
          strong: "#34d399",
        },
        good: {
          DEFAULT: "#22c55e",
          soft: "#0e2217",
        },
        warn: {
          DEFAULT: "#eab308",
          soft: "#231d0b",
        },
        bad: {
          DEFAULT: "#ef4444",
          soft: "#261315",
        },
        info: {
          DEFAULT: "#14b8a6", // muted teal
          soft: "#0e2222",
        },
        accent: {
          DEFAULT: "#2dd4bf",
          soft: "#0e2222",
        },

        // Semantic aliases
        surface: {
          DEFAULT: "#17191d",
          alt: "#131518",
          raised: "#1c1f24",
          hover: "#202329",
        },
        border: {
          DEFAULT: "#272a30",
          strong: "#363a43",
          soft: "#1f2227",
        },
        text: {
          primary: "#f3f4f6",
          secondary: "#9ca3af",
          muted: "#6b7280",
          inverted: "#0e0f11",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
        display: [
          "Manrope",
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "sans-serif",
        ],
        mono: [
          "IBM Plex Mono",
          "SFMono-Regular",
          "Menlo",
          "Monaco",
          "Consolas",
          "monospace",
        ],
      },
      fontSize: {
        "display-lg": ["2.25rem", { lineHeight: "1.12", letterSpacing: "-0.025em", fontWeight: "600" }],
        display: ["1.875rem", { lineHeight: "1.15", letterSpacing: "-0.02em", fontWeight: "600" }],
        h1: ["1.5rem", { lineHeight: "1.25", letterSpacing: "-0.02em", fontWeight: "600" }],
        h2: ["1.125rem", { lineHeight: "1.32", letterSpacing: "-0.015em", fontWeight: "600" }],
        h3: ["0.9375rem", { lineHeight: "1.4", letterSpacing: "-0.01em", fontWeight: "600" }],
        metric: ["1.625rem", { lineHeight: "1.1", letterSpacing: "-0.02em", fontWeight: "600" }],
      },
      borderRadius: {
        xl: "0.5rem",
        "2xl": "0.625rem",
      },
      boxShadow: {
        card: "0 1px 2px rgba(0,0,0,0.24)",
        elev: "0 4px 12px -2px rgba(0,0,0,0.4)",
        glow: "0 0 0 1px rgba(16,185,129,0.35)",
        insetTop: "inset 0 1px 0 0 rgba(255,255,255,0.03)",
      },
      keyframes: {
        shimmer: {
          "100%": { transform: "translateX(100%)" },
        },
        fadeIn: {
          "0%": { opacity: "0", transform: "translateY(2px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        pulseSoft: {
          "0%,100%": { opacity: "1" },
          "50%": { opacity: "0.55" },
        },
      },
      animation: {
        shimmer: "shimmer 1.6s infinite",
        fadeIn: "fadeIn 150ms ease-out",
        pulseSoft: "pulseSoft 2s ease-in-out infinite",
      },
    },
  },
  plugins: [],
} satisfies Config;

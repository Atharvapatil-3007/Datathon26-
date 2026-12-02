import clsx from "clsx";
import type {
  CardinalityClass,
  ColumnClass,
  DatasetStatus,
  QualityGrade,
} from "@/lib/types";

const CLASS_COLORS: Record<ColumnClass, string> = {
  numerical: "text-brand border-brand-muted/50 bg-brand-soft",
  categorical: "text-info border-info/40 bg-info-soft",
  text: "text-ink-muted border-line bg-bg-soft",
  date: "text-warn border-warn/40 bg-warn-soft",
  datetime: "text-warn border-warn/40 bg-warn-soft",
  id: "text-ink-muted border-line bg-bg-elev",
  boolean: "text-good border-good/40 bg-good-soft",
  unknown: "text-bad border-bad/40 bg-bad-soft",
};

export function ColumnClassBadge({ value }: { value: ColumnClass }) {
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium capitalize",
        CLASS_COLORS[value] ?? CLASS_COLORS.unknown,
      )}
    >
      {value}
    </span>
  );
}

const CARDINALITY_LABEL: Record<CardinalityClass, string> = {
  low: "Low",
  medium: "Medium",
  high: "High",
  unique: "Unique",
};
export function CardinalityBadge({ value }: { value: CardinalityClass }) {
  return <span className="badge font-mono text-[10px]">{CARDINALITY_LABEL[value]}</span>;
}

const STATUS_COLORS: Record<DatasetStatus, string> = {
  uploaded: "text-ink-muted border-line bg-bg-soft",
  detecting: "text-info border-info/40 bg-info-soft",
  processing: "text-info border-info/40 bg-info-soft",
  validated: "text-good border-good/40 bg-good-soft",
  failed: "text-bad border-bad/40 bg-bad-soft",
};
export function StatusBadge({ value }: { value: DatasetStatus }) {
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium capitalize",
        STATUS_COLORS[value] ?? "text-ink-muted border-line bg-bg-soft",
      )}
    >
      {value}
    </span>
  );
}

const GRADE_COLORS: Record<QualityGrade, string> = {
  A: "text-good border-good/50 bg-good-soft",
  B: "text-info border-info/50 bg-info-soft",
  C: "text-warn border-warn/50 bg-warn-soft",
  D: "text-warn border-warn/50 bg-warn-soft",
  F: "text-bad border-bad/50 bg-bad-soft",
};
export function GradeBadge({ value }: { value: QualityGrade }) {
  return (
    <span
      className={clsx(
        "inline-flex items-center justify-center rounded border px-2 py-1 text-sm font-mono font-semibold w-9",
        GRADE_COLORS[value] ?? GRADE_COLORS.F,
      )}
    >
      {value}
    </span>
  );
}

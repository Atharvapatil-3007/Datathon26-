import { PropsWithChildren, ReactNode } from "react";
import clsx from "clsx";

interface CardProps extends PropsWithChildren {
  title?: ReactNode;
  subtitle?: ReactNode;
  action?: ReactNode;
  eyebrow?: string;
  className?: string;
  bodyClassName?: string;
  hover?: boolean;
  raised?: boolean;
}

export function Card({
  title,
  subtitle,
  action,
  eyebrow,
  children,
  className,
  bodyClassName,
  hover,
  raised,
}: CardProps) {
  const hasHeader = Boolean(title || action || eyebrow);
  return (
    <section
      className={clsx(
        raised ? "card-raised" : "card",
        hover && "card-hover",
        "overflow-hidden",
        className,
      )}
    >
      {hasHeader && (
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-bg-soft/50 px-5 py-3">
          <div className="min-w-0 flex-1">
            {eyebrow && <div className="eyebrow mb-0.5">{eyebrow}</div>}
            {title && <h2 className="section-title">{title}</h2>}
            {subtitle && <p className="section-subtitle">{subtitle}</p>}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </header>
      )}
      <div className={clsx("p-5", bodyClassName)}>{children}</div>
    </section>
  );
}

export function CardGrid({
  children,
  className,
}: PropsWithChildren<{ className?: string }>) {
  return (
    <div
      className={clsx(
        "grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4",
        className,
      )}
    >
      {children}
    </div>
  );
}

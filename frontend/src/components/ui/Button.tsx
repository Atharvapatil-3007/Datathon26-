import { ButtonHTMLAttributes, forwardRef } from "react";
import { Link, type LinkProps } from "react-router-dom";
import clsx from "clsx";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  block?: boolean;
}

const BASE =
  "inline-flex items-center justify-center gap-2 font-medium rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/50 focus-visible:ring-offset-1 focus-visible:ring-offset-bg disabled:opacity-50 disabled:pointer-events-none";

const VARIANT: Record<Variant, string> = {
  primary:
    "bg-brand border border-brand text-[#061812] font-semibold hover:bg-brand-strong",
  secondary:
    "bg-bg-elev border border-line-strong text-ink hover:bg-bg-hover",
  ghost:
    "text-ink-muted hover:text-ink hover:bg-bg-hover",
  danger:
    "border border-bad/40 bg-bad-soft/60 text-bad hover:bg-bad/15",
};

const SIZE: Record<Size, string> = {
  sm: "text-xs px-2.5 py-1.5",
  md: "text-sm px-3.5 py-2",
  lg: "text-sm px-4 py-2.5",
};

/**
 * A navigation link styled as a button. Use instead of wrapping <Button> in
 * <Link>: a button inside a link is invalid HTML and is announced (and
 * focused) twice by assistive tech.
 */
export function LinkButton({
  variant = "secondary",
  size = "md",
  block,
  className,
  ...rest
}: LinkProps & { variant?: Variant; size?: Size; block?: boolean }) {
  return <Link className={clsx(BASE, VARIANT[variant], SIZE[size], block && "w-full", className)} {...rest} />;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "secondary", size = "md", loading, block, className, children, disabled, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      disabled={disabled || loading}
      className={clsx(BASE, VARIANT[variant], SIZE[size], block && "w-full", className)}
      {...rest}
    >
      {loading && (
        <span
          className={clsx(
            "inline-block h-2 w-2 rounded-full animate-pulseSoft",
            variant === "primary" ? "bg-[#061812]" : "bg-brand",
          )}
        />
      )}
      {children}
    </button>
  );
});

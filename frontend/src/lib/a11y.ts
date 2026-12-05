import type { KeyboardEvent } from "react";

/**
 * Keyboard support for elements that act like buttons but can't be one
 * (table rows, heatmap cells, carousel cards): Enter or Space runs
 * `handler`, the same as a click.
 */
export function onActivateKey<T extends Element>(handler: () => void) {
  return (e: KeyboardEvent<T>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      handler();
    }
  };
}

/** Focus ring for custom focusable elements (matches the Button ring). */
export const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brand/60";

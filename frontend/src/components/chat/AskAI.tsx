/**
 * "Ask AI" — the dataset assistant as a button in the page header that opens
 * a side drawer, instead of a chat block at the bottom of the page.
 *
 * - The drawer stays mounted after the first open, so the conversation is
 *   kept when it is closed and reopened.
 * - When the header button scrolls out of view, a small floating "Ask AI"
 *   button appears so the assistant is always one click away.
 * - Accessibility: while open, Tab stays inside the drawer and focus starts
 *   in it; while closed, the (still mounted) drawer is `inert`, so it can't
 *   be tabbed into or read; on close, focus returns to the button that
 *   opened it.
 */
import { KeyboardEvent as ReactKeyboardEvent, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import clsx from "clsx";
import { ChatPanel, type ChatPanelProps } from "./ChatPanel";

type AskAIProps = Omit<ChatPanelProps, "fill" | "onClose" | "title" | "className">;

export function AskAI(props: AskAIProps) {
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [headerVisible, setHeaderVisible] = useState(true);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const layerRef = useRef<HTMLDivElement>(null);
  const drawerRef = useRef<HTMLElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  // Show the floating button only when the header button is off-screen.
  useEffect(() => {
    const el = buttonRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([entry]) => setHeaderVisible(entry.isIntersecting), { threshold: 0 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  // Closed drawer: out of the tab order and the accessibility tree.
  useEffect(() => {
    layerRef.current?.toggleAttribute("inert", !open);
  }, [open, mounted]);

  // Move focus into the drawer on open; give it back on close.
  useEffect(() => {
    if (open) {
      const first = drawerRef.current ? focusables(drawerRef.current)[0] : undefined;
      (first ?? drawerRef.current)?.focus();
    } else if (openerRef.current) {
      const opener = openerRef.current;
      openerRef.current = null;
      (opener.isConnected ? opener : buttonRef.current)?.focus();
    }
  }, [open]);

  const show = () => {
    openerRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : buttonRef.current;
    setMounted(true);
    setOpen(true);
  };

  // Keep Tab / Shift+Tab inside the open drawer.
  const trapTab = (e: ReactKeyboardEvent<HTMLElement>) => {
    if (e.key !== "Tab" || !drawerRef.current) return;
    const items = focusables(drawerRef.current);
    if (items.length === 0) {
      e.preventDefault();
      return;
    }
    const first = items[0];
    const last = items[items.length - 1];
    const active = document.activeElement;
    if (e.shiftKey && (active === first || active === drawerRef.current)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && active === last) {
      e.preventDefault();
      first.focus();
    }
  };

  return (
    <>
      <button
        ref={buttonRef}
        type="button"
        onClick={show}
        aria-haspopup="dialog"
        aria-expanded={open}
        className="inline-flex items-center gap-2 rounded-lg border border-brand/50 bg-brand px-3.5 py-1.5 text-sm font-semibold text-bg shadow-[0_0_0_3px_rgba(16,185,129,0.15)] transition-colors hover:bg-brand-strong"
      >
        <Sparkle className="h-4 w-4" />
        Ask AI
      </button>

      {typeof document !== "undefined" &&
        createPortal(
          <>
            {!headerVisible && !open && (
              <button
                type="button"
                onClick={show}
                className="fixed bottom-6 right-6 z-40 inline-flex animate-fadeIn items-center gap-2 rounded-full border border-brand/50 bg-brand px-4 py-2.5 text-sm font-semibold text-bg shadow-elev transition-colors hover:bg-brand-strong"
              >
                <Sparkle className="h-4 w-4" />
                Ask AI
              </button>
            )}

            {mounted && (
              <div ref={layerRef} className={clsx("fixed inset-0 z-50", !open && "pointer-events-none")} aria-hidden={!open}>
                <div
                  className={clsx("absolute inset-0 bg-black/60 backdrop-blur-[2px] transition-opacity duration-200", open ? "opacity-100" : "opacity-0")}
                  onClick={() => setOpen(false)}
                />
                <aside
                  ref={drawerRef}
                  role="dialog"
                  aria-modal="true"
                  aria-label="Ask AI"
                  tabIndex={-1}
                  onKeyDown={trapTab}
                  className={clsx(
                    "absolute inset-y-0 right-0 flex w-full flex-col border-l border-line-strong bg-bg-card shadow-elev transition-transform duration-300 ease-out sm:w-[520px] xl:w-[600px]",
                    open ? "translate-x-0" : "translate-x-full",
                  )}
                >
                  <ChatPanel {...props} fill title="Ask AI" onClose={() => setOpen(false)} />
                </aside>
              </div>
            )}
          </>,
          document.body,
        )}
    </>
  );
}

const FOCUSABLE =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

function focusables(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
    (el) => !el.hasAttribute("inert") && el.getAttribute("aria-hidden") !== "true",
  );
}

function Sparkle({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="currentColor" aria-hidden>
      <path d="M12 2l1.9 5.6L19.5 9.5l-5.6 1.9L12 17l-1.9-5.6L4.5 9.5l5.6-1.9L12 2z" />
      <path d="M19 14l.9 2.6 2.6.9-2.6.9L19 21l-.9-2.6-2.6-.9 2.6-.9L19 14z" opacity=".7" />
    </svg>
  );
}

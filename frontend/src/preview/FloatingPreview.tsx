import { useEffect, useRef, useState } from "react";
import { useStudio } from "../store";
import { drawPlan, loadPlanFonts, loadPlanImages } from "./planRenderer";

/**
 * A live thumbnail that follows the operator down the mobile form.
 *
 * The alternative -- a full-screen sheet you reopen after every edit -- makes
 * you work blind between checks. This stays on screen and redraws with the
 * design, so the effect of a change is visible as it is made.
 *
 * Two sizes. Docked, it is large enough to judge the composition. It shrinks to
 * a corner whenever the operator is actually working the form -- typing in a
 * field, or scrolling through the steps -- and comes back up when they stop to
 * look. Tapping it toggles the size directly.
 *
 * Position is measured against `visualViewport`, not the layout viewport: when
 * the on-screen keyboard opens, a bottom-anchored fixed element is pushed off
 * screen behind it. Tracking the visual viewport keeps the thumbnail sitting
 * just above the keyboard instead of underneath it.
 */

/** Width in CSS pixels for each state. */
const PEEK_WIDTH = 74;
const OPEN_MAX_WIDTH = 200;
/** Fraction of the screen the docked thumbnail may occupy. */
const OPEN_VIEWPORT_FRACTION = 0.5;
/** How long after the last scroll before the thumbnail comes back up. */
const SETTLE_MS = 650;

export function FloatingPreview({ onOpenFull }: { onOpenFull: () => void }) {
  const plan = useStudio((state) => state.plan);
  const planPending = useStudio((state) => state.planPending);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);

  const [open, setOpen] = useState(true);
  const [busy, setBusy] = useState(false);
  const [keyboardInset, setKeyboardInset] = useState(0);
  const [openWidth, setOpenWidth] = useState(OPEN_MAX_WIDTH);

  /* Shrink while a field is being edited. */
  useEffect(() => {
    const isField = (node: EventTarget | null) =>
      node instanceof HTMLElement &&
      (node.tagName === "INPUT" || node.tagName === "TEXTAREA") &&
      node.getAttribute("type") !== "range";

    let settle: ReturnType<typeof setTimeout> | undefined;
    let typing = false;

    const apply = () => setBusy(typing);
    const onFocus = (event: FocusEvent) => {
      if (isField(event.target)) {
        typing = true;
        setBusy(true);
      }
    };
    const onBlur = (event: FocusEvent) => {
      if (isField(event.target)) {
        typing = false;
        apply();
      }
    };

    // Any hands-on use of the form counts, not just typing: scrolling through
    // the steps, or reaching for a control. Without this the docked thumbnail
    // sits over whatever is beneath it and swallows the tap meant for a button.
    const stepAside = () => {
      setBusy(true);
      clearTimeout(settle);
      settle = setTimeout(apply, SETTLE_MS);
    };

    const onPointerDown = (event: PointerEvent) => {
      // A tap on the thumbnail itself is a size toggle, not form work.
      if (rootRef.current?.contains(event.target as Node)) return;
      stepAside();
    };

    document.addEventListener("focusin", onFocus);
    document.addEventListener("focusout", onBlur);
    document.addEventListener("scroll", stepAside, { capture: true, passive: true });
    document.addEventListener("pointerdown", onPointerDown, { capture: true });
    return () => {
      clearTimeout(settle);
      document.removeEventListener("focusin", onFocus);
      document.removeEventListener("focusout", onBlur);
      document.removeEventListener("scroll", stepAside, { capture: true });
      document.removeEventListener("pointerdown", onPointerDown, { capture: true });
    };
  }, []);

  /* Track how much of the page the keyboard is covering. */
  useEffect(() => {
    const viewport = window.visualViewport;
    const update = () => {
      setOpenWidth(Math.min(OPEN_MAX_WIDTH, window.innerWidth * OPEN_VIEWPORT_FRACTION));
      if (!viewport) return;
      setKeyboardInset(
        Math.max(0, window.innerHeight - (viewport.height + viewport.offsetTop)),
      );
    };
    update();
    viewport?.addEventListener("resize", update);
    viewport?.addEventListener("scroll", update);
    window.addEventListener("resize", update);
    return () => {
      viewport?.removeEventListener("resize", update);
      viewport?.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, []);

  const width = busy || !open ? PEEK_WIDTH : openWidth;
  const aspect = plan ? plan.height / plan.width : 1350 / 1080;
  const height = Math.round(width * aspect);

  /* Redraw whenever the plan or the size changes. */
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !plan) return;
    const context = canvas.getContext("2d");
    if (!context) return;

    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);

    const images = loadPlanImages(plan);
    const scale = (width * ratio) / plan.width;

    const paint = () => {
      context.setTransform(scale, 0, 0, scale, 0, 0);
      drawPlan(
        context,
        plan,
        images.images,
        (family, weight) =>
          plan.fonts.find((font) => font.family === family && font.weight === weight)?.css_name ??
          "sans-serif",
      );
    };

    paint();
    let cancelled = false;
    void Promise.all([loadPlanFonts(plan.fonts), images.pending]).then(() => {
      if (!cancelled) paint();
    });
    return () => {
      cancelled = true;
    };
  }, [plan, width, height]);

  return (
    <div
      ref={rootRef}
      className="fixed right-3 z-40 flex flex-col items-end transition-[bottom] duration-200 lg:hidden"
      style={{ bottom: keyboardInset + (busy ? 12 : 88) }}
    >
      {open && !busy && (
        <button
          type="button"
          onClick={onOpenFull}
          aria-label="Open the full preview"
          className="mb-1.5 flex items-center gap-1 rounded-full bg-ink/85 px-2.5 py-1.5 text-[12px] font-medium text-white shadow-lg backdrop-blur"
        >
          <svg viewBox="0 0 16 16" aria-hidden="true" className="size-3.5">
            <path
              d="M6 2H2v4M10 14h4v-4M14 6V2h-4M2 10v4h4"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          Full preview
        </button>
      )}

      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label={open ? "Shrink the preview" : "Enlarge the preview"}
        aria-expanded={open}
        className="relative overflow-hidden rounded-lg bg-stage shadow-[0_6px_24px_-4px_#00000073,0_0_0_1px_#00000033] ring-2 ring-white/85 transition-[width,height] duration-200"
        style={{ width, height }}
      >
        <canvas
          ref={canvasRef}
          className="block size-full"
          style={{ opacity: planPending ? 0.6 : 1, transition: "opacity 120ms ease" }}
        />
        {!plan && (
          <span className="absolute inset-0 flex items-center justify-center text-[10px] text-white/60">
            …
          </span>
        )}
        {(!open || busy) && (
          <span
            aria-hidden="true"
            className="absolute inset-x-0 bottom-0 bg-black/55 py-0.5 text-center text-[9px] font-medium text-white"
          >
            tap
          </span>
        )}
      </button>
    </div>
  );
}

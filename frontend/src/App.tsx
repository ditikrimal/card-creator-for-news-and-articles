import { useEffect, useMemo, useState } from "react";
import { useStudio } from "./store";
import {
  AdvertisementStep,
  BrandStep,
  DownloadStep,
  HeadlineStep,
  PhotoStep,
  TemplateStep,
} from "./steps/Steps";
import { AdvancedSection } from "./steps/Advanced";
import { PreviewStage } from "./preview/PreviewStage";
import { FeedPreview } from "./preview/FeedPreview";
import { ExportPreview } from "./preview/ExportPreview";
import { FloatingPreview } from "./preview/FloatingPreview";
import { Button } from "./components/ui";
import { useMediaQuery } from "./useMediaQuery";
import type { ImageOp } from "./api/types";

type PreviewMode = "canvas" | "feed" | "file";

const MODES: { value: PreviewMode; label: string }[] = [
  { value: "canvas", label: "Preview" },
  { value: "feed", label: "In feed" },
  { value: "file", label: "Export file" },
];

function Toasts() {
  const toasts = useStudio((s) => s.toasts);
  const dismiss = useStudio((s) => s.dismissToast);
  if (!toasts.length) return null;
  return (
    <div className="pointer-events-none fixed bottom-24 left-1/2 z-50 flex -translate-x-1/2 flex-col items-center gap-2 lg:bottom-6">
      {toasts.map((toast) => (
        <button
          key={toast.id}
          type="button"
          onClick={() => dismiss(toast.id)}
          className={`pointer-events-auto rounded-xl px-4 py-2.5 text-[14px] font-medium shadow-lg ${
            toast.tone === "error"
              ? "bg-danger text-white"
              : toast.tone === "good"
                ? "bg-accent text-white"
                : "bg-ink text-white"
          }`}
        >
          {toast.message}
        </button>
      ))}
    </div>
  );
}

/** Warnings from the layout engine, phrased for someone who is not a designer. */
function Notices() {
  const plan = useStudio((s) => s.plan);
  const planError = useStudio((s) => s.planError);
  const items = planError
    ? [{ code: "error", message: planError }]
    : (plan?.warnings ?? []).filter((warning) => warning.code !== "text-truncated");
  if (!items.length) return null;

  return (
    <div className="flex flex-col gap-1.5 px-5 pb-3">
      {items.map((warning) => (
        <p key={warning.code} className="text-[13px] leading-snug text-amber-300">
          {warning.message}
        </p>
      ))}
    </div>
  );
}

function PreviewToolbar({
  mode,
  setMode,
  guides,
  setGuides,
  focal,
  setFocal,
  canFocal,
  zoomed,
  setZoomed,
}: {
  mode: PreviewMode;
  setMode: (mode: PreviewMode) => void;
  guides: boolean;
  setGuides: (value: boolean) => void;
  focal: boolean;
  setFocal: (value: boolean) => void;
  canFocal: boolean;
  zoomed: boolean;
  setZoomed: (value: boolean) => void;
}) {
  const planPending = useStudio((s) => s.planPending);
  const plan = useStudio((s) => s.plan);

  return (
    <div className="flex shrink-0 flex-wrap items-center gap-2 border-b border-white/10 px-4 py-2.5 sm:px-5">
      <div className="flex gap-1 rounded-xl bg-white/8 p-1">
        {MODES.map((option) => (
          <button
            key={option.value}
            type="button"
            aria-pressed={mode === option.value}
            onClick={() => setMode(option.value)}
            className={`min-h-9 rounded-lg px-3 text-[13.5px] font-medium transition-colors duration-100 ${
              mode === option.value
                ? "bg-white text-ink"
                : "text-white/70 hover:bg-white/8 hover:text-white"
            }`}
          >
            {option.label}
          </button>
        ))}
      </div>

      {mode === "canvas" && (
        <>
          <button
            type="button"
            aria-pressed={guides}
            onClick={() => setGuides(!guides)}
            className={`min-h-9 rounded-lg px-3 text-[13.5px] transition-colors duration-100 ${
              guides ? "bg-white/18 text-white" : "text-white/60 hover:bg-white/8 hover:text-white"
            }`}
          >
            Safe area
          </button>
          <button
            type="button"
            aria-pressed={focal}
            disabled={!canFocal}
            title={canFocal ? "Click the photo to choose what stays in frame" : "Add a photo first"}
            onClick={() => setFocal(!focal)}
            className={`min-h-9 rounded-lg px-3 text-[13.5px] transition-colors duration-100 disabled:cursor-not-allowed disabled:opacity-35 ${
              focal ? "bg-white/18 text-white" : "text-white/60 hover:bg-white/8 hover:text-white"
            }`}
          >
            Focal point
          </button>
          {/* Fit is right for composition; 1:1 is the only way to judge whether
              small type will survive on a phone. */}
          <button
            type="button"
            aria-pressed={zoomed}
            onClick={() => setZoomed(!zoomed)}
            className={`min-h-9 rounded-lg px-3 text-[13.5px] transition-colors duration-100 ${
              zoomed ? "bg-white/18 text-white" : "text-white/60 hover:bg-white/8 hover:text-white"
            }`}
          >
            {zoomed ? "Fit" : "Zoom 1:1"}
          </button>
        </>
      )}

      <div className="ml-auto flex items-center gap-3">
        {planPending && <span className="numeric text-white/45">updating…</span>}
        <span className="numeric hidden text-white/45 sm:inline">
          {plan ? `${plan.width} × ${plan.height}` : "—"}
        </span>
      </div>
    </div>
  );
}

export default function App() {
  const boot = useStudio((s) => s.boot);
  const ready = useStudio((s) => s.ready);
  const bootError = useStudio((s) => s.bootError);
  const plan = useStudio((s) => s.plan);
  const planPending = useStudio((s) => s.planPending);
  const design = useStudio((s) => s.design);
  const setFocalPoint = useStudio((s) => s.setFocal);
  const exporting = useStudio((s) => s.exporting);
  const exportPng = useStudio((s) => s.exportPng);

  const [mode, setMode] = useState<PreviewMode>("canvas");
  const [guides, setGuides] = useState(false);
  const [focalEditing, setFocalEditing] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [zoomed, setZoomed] = useState(false);
  const isDesktop = useMediaQuery("(min-width: 1024px)");

  useEffect(() => {
    void boot();
  }, [boot]);

  // Where the hero photo landed, so the reticle maps clicks to focal coords.
  const heroBox = useMemo(() => {
    if (!plan || !design.image_asset_id) return null;
    const op = plan.ops.find(
      (candidate): candidate is ImageOp =>
        candidate.op === "image" && candidate.asset_id === design.image_asset_id,
    );
    return op ? { x: op.x, y: op.y, w: op.w, h: op.h } : null;
  }, [plan, design.image_asset_id]);

  useEffect(() => {
    if (!heroBox && focalEditing) setFocalEditing(false);
  }, [heroBox, focalEditing]);

  useEffect(() => {
    if (isDesktop) setSheetOpen(false);
  }, [isDesktop]);

  if (bootError) {
    return (
      <div className="flex h-full items-center justify-center p-6">
        <div className="card max-w-sm space-y-4 p-6 text-center">
          <h1 className="text-[17px] font-semibold text-ink">Can't open the studio</h1>
          <p className="text-[14px] leading-relaxed text-ink-2">{bootError}</p>
          <Button variant="primary" full onClick={() => void boot()}>
            Try again
          </Button>
        </div>
      </div>
    );
  }

  const preview = (
    <div className="flex h-full min-h-0 flex-col bg-stage">
      <PreviewToolbar
        mode={mode}
        setMode={setMode}
        guides={guides}
        setGuides={setGuides}
        focal={focalEditing}
        setFocal={setFocalEditing}
        canFocal={!!heroBox}
        zoomed={zoomed}
        setZoomed={setZoomed}
      />
      <div className="min-h-0 flex-1 overflow-hidden">
        {mode === "canvas" && (
          <div className="h-full p-4 sm:p-6">
            <PreviewStage
              plan={plan}
              showGuides={guides}
              focalEditing={focalEditing}
              focal={design.image.focal}
              onFocalChange={setFocalPoint}
              heroBox={heroBox}
              stale={planPending && !!plan}
              zoomed={zoomed}
            />
          </div>
        )}
        {mode === "feed" && <FeedPreview plan={plan} />}
        {mode === "file" && <ExportPreview />}
      </div>
      <Notices />
    </div>
  );

  return (
    <div className="flex h-full flex-col">
      <header className="flex h-14 shrink-0 items-center gap-3 border-b border-line bg-card px-4 sm:px-5">
        <span className="h-5 w-1 rounded-full bg-accent" aria-hidden="true" />
        <h1 className="flex-1 truncate text-[15px] font-semibold tracking-tight text-ink">
          News Thumbnail Studio
        </h1>
        <div className="hidden lg:block">
          <Button
            variant="primary"
            disabled={!plan || exporting}
            onClick={() => void exportPng(1)}
          >
            {exporting ? "Preparing…" : "Download PNG"}
          </Button>
        </div>
      </header>

      {/* Desktop: controls left, preview taking ~62% of the width.
          Mobile: one column, with the preview behind a sticky button. */}
      <div className="grid min-h-0 flex-1 lg:grid-cols-[minmax(360px,38%)_1fr]">
        <div className="min-h-0 overflow-y-auto bg-canvas pb-28 lg:pb-6">
          {ready ? (
            <div className="mx-auto flex max-w-xl flex-col gap-3 p-4 sm:p-5">
              <BrandStep />
              <PhotoStep />
              <HeadlineStep />
              <TemplateStep />
              <AdvertisementStep />
              <AdvancedSection />
              <DownloadStep />
            </div>
          ) : (
            <div className="mx-auto flex max-w-xl flex-col gap-3 p-4 sm:p-5">
              {[0, 1, 2, 3].map((index) => (
                <div key={index} className="card h-32 animate-pulse bg-sunken" />
              ))}
            </div>
          )}
        </div>

        {isDesktop && <div className="min-h-0">{preview}</div>}
      </div>

      {/* A live thumbnail follows the form, so there is no "Preview" button to
          press -- the bar is just the one action that finishes the job. */}
      {!isDesktop && !sheetOpen && <FloatingPreview onOpenFull={() => setSheetOpen(true)} />}

      <div className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-card/95 px-4 py-3 backdrop-blur lg:hidden">
        <div className="mx-auto max-w-xl">
          <Button
            variant="primary"
            size="lg"
            full
            disabled={!plan || exporting}
            onClick={() => void exportPng(1)}
          >
            {exporting ? "Preparing…" : "Download PNG"}
          </Button>
        </div>
      </div>

      {!isDesktop && sheetOpen && (
        <div className="fixed inset-0 z-50 flex flex-col bg-stage lg:hidden" role="dialog" aria-modal="true">
          <div className="flex h-14 shrink-0 items-center justify-between border-b border-white/10 px-4">
            <span className="text-[15px] font-semibold text-white">Preview</span>
            <button
              type="button"
              onClick={() => setSheetOpen(false)}
              aria-label="Close preview"
              className="flex size-10 items-center justify-center rounded-lg text-white/70 hover:bg-white/10 hover:text-white"
            >
              <svg viewBox="0 0 20 20" aria-hidden="true" className="size-5">
                <path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
              </svg>
            </button>
          </div>
          <div className="min-h-0 flex-1">{preview}</div>
        </div>
      )}

      <Toasts />
    </div>
  );
}

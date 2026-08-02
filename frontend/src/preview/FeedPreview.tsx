import { useEffect, useRef } from "react";
import type { RenderPlan } from "../api/types";
import { drawPlan, loadPlanFonts, loadPlanImages } from "./planRenderer";
import { useStudio } from "../store";

/**
 * The thumbnail at true mobile-feed width, inside a mock post.
 *
 * A thumbnail that looks fine at 500px on a desk can be illegible at 340px on
 * a phone, which is where almost every reader will see it. This is the check
 * that matters, so it gets its own mode rather than being buried in a toggle.
 */
export function FeedPreview({ plan }: { plan: RenderPlan | null }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const brandId = useStudio((state) => state.design.brand_id);
  const brands = useStudio((state) => state.brands);
  const width = 340;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !plan) return;
    const context = canvas.getContext("2d");
    if (!context) return;

    const height = Math.round((width * plan.height) / plan.width);
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;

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
  }, [plan]);

  const brand = brands.find((entry) => entry.id === brandId);

  return (
    <div className="flex h-full items-center justify-center overflow-y-auto p-5">
      <div className="w-[340px] shrink-0 overflow-hidden rounded-xl bg-white text-[#050505] shadow-2xl">
        <div className="flex items-center gap-2 px-3 py-2.5">
          <div className="flex size-9 shrink-0 items-center justify-center overflow-hidden rounded-full bg-[#e4e6eb]">
            {brand && <img src={brand.logoUrl} alt="" className="max-h-6 max-w-7 object-contain" />}
          </div>
          <div className="min-w-0">
            <div
              className="truncate text-[13.5px] font-semibold leading-tight"
              style={{ fontFamily: "var(--font-deva)" }}
            >
              {brand?.organizationName ?? "Your newsroom"}
            </div>
            <div className="text-[11.5px] leading-tight text-[#65676b]">2 m · Public</div>
          </div>
        </div>
        <canvas ref={canvasRef} className="block w-full bg-[#f0f2f5]" />
        <div className="flex justify-around border-t border-[#ced0d4] px-3 py-2 text-[13px] font-medium text-[#65676b]">
          <span>Like</span>
          <span>Comment</span>
          <span>Share</span>
        </div>
      </div>
    </div>
  );
}

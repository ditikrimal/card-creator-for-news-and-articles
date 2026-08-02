/**
 * Development harness for parity.html.
 *
 * Fetches a render plan for the design passed in `?design=<base64 json>` and
 * draws it at full canvas resolution using the *production* renderer, so a
 * screenshot of this page is a faithful capture of the live preview.
 *
 * Not part of the app build -- Vite only bundles index.html.
 */

import { drawPlan, loadPlanFonts, loadPlanImages } from "./preview/planRenderer";
import type { DesignSpec, RenderPlan } from "./api/types";

declare global {
  interface Window {
    parityReady?: boolean;
  }
}

function designFromQuery(): DesignSpec | null {
  const encoded = new URLSearchParams(location.search).get("design");
  if (!encoded) return null;
  try {
    return JSON.parse(decodeURIComponent(escape(atob(encoded)))) as DesignSpec;
  } catch {
    return null;
  }
}

async function main(): Promise<void> {
  const design = designFromQuery();
  if (!design) throw new Error("no design supplied");

  const response = await fetch("/api/render/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ design, brand_preview: null }),
  });
  const plan = (await response.json()) as RenderPlan;

  const canvas = document.getElementById("canvas") as HTMLCanvasElement;
  canvas.width = plan.width;
  canvas.height = plan.height;
  canvas.style.width = `${plan.width}px`;
  canvas.style.height = `${plan.height}px`;

  const context = canvas.getContext("2d");
  if (!context) throw new Error("no 2d context");

  const images = loadPlanImages(plan);
  await Promise.all([loadPlanFonts(plan.fonts), images.pending]);
  // One more frame so any just-activated font face is live before we paint.
  await new Promise((resolve) => requestAnimationFrame(resolve));

  drawPlan(
    context,
    plan,
    images.images,
    (family, weight) =>
      plan.fonts.find((font) => font.family === family && font.weight === weight)?.css_name ??
      "sans-serif",
  );

  window.parityReady = true;
  document.title = "parity-ready";
}

void main();

/**
 * Replays a RenderPlan onto a 2D canvas.
 *
 * This is the browser twin of `app/rendering/pillow_renderer.py`. Both are
 * deliberately dumb: they draw what the plan says and nothing else. Every
 * position, font size, line break and crop rectangle was already decided by
 * the layout engine on the server, which is why the preview and the exported
 * PNG agree.
 *
 * The one thing this renderer corrects for is glyph rasterisation. The browser
 * and FreeType hint outlines slightly differently, so a line's measured width
 * can drift by a fraction of a percent. Each text op carries the width the
 * server measured; if the browser disagrees, the line is scaled horizontally
 * to match. Without that, long headlines would end a pixel or two short of
 * where the export puts them.
 */

import type { PlanFont, PlanOp, RenderPlan } from "../api/types";

/** Parses `#RGB`, `#RRGGBB` and `#RRGGBBAA` into a canvas colour string. */
export function toCssColor(hex: string): string {
  if (!hex || hex[0] !== "#") return "rgba(0,0,0,0)";
  let digits = hex.slice(1);
  if (digits.length === 3) digits = [...digits].map((c) => c + c).join("");
  if (digits.length === 6) digits += "ff";
  if (digits.length !== 8) return "rgba(0,0,0,0)";
  const value = Number.parseInt(digits, 16);
  if (Number.isNaN(value)) return "rgba(0,0,0,0)";
  const r = (value >>> 24) & 255;
  const g = (value >>> 16) & 255;
  const b = (value >>> 8) & 255;
  const a = (value & 255) / 255;
  return `rgba(${r},${g},${b},${a})`;
}

function radii(op: { radius?: number; corners?: number[] | null }): number[] {
  if (op.corners && op.corners.length === 4) return op.corners;
  const radius = op.radius ?? 0;
  return [radius, radius, radius, radius];
}

function pathRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  corners: number[],
): void {
  ctx.beginPath();
  if (corners.every((value) => value <= 0.5)) {
    ctx.rect(x, y, w, h);
  } else {
    const limit = Math.min(w, h) / 2;
    ctx.roundRect(
      x,
      y,
      w,
      h,
      corners.map((value) => Math.min(value, limit)),
    );
  }
}

function filterFor(op: {
  brightness: number;
  saturation: number;
  grayscale: boolean;
}): string {
  const parts: string[] = [];
  if (op.grayscale) parts.push("grayscale(1)");
  else if (Math.abs(op.saturation - 1) > 0.001) parts.push(`saturate(${op.saturation})`);
  if (Math.abs(op.brightness - 1) > 0.001) parts.push(`brightness(${op.brightness})`);
  return parts.length ? parts.join(" ") : "none";
}

export function fontShorthand(font: { weight: number; size: number; cssName: string }): string {
  return `${font.weight} ${font.size}px "${font.cssName}", sans-serif`;
}

/**
 * Draws the plan. `images` maps asset id to a decoded image; ops whose image is
 * not ready yet are skipped, and the caller redraws once it loads.
 */
export function drawPlan(
  ctx: CanvasRenderingContext2D,
  plan: RenderPlan,
  images: Map<string, HTMLImageElement>,
  cssNameFor: (family: string, weight: number) => string,
): void {
  ctx.save();
  ctx.clearRect(0, 0, plan.width, plan.height);
  ctx.fillStyle = toCssColor(plan.background);
  ctx.fillRect(0, 0, plan.width, plan.height);

  for (const op of plan.ops) {
    drawOp(ctx, op, images, cssNameFor);
  }
  ctx.restore();
}

function drawOp(
  ctx: CanvasRenderingContext2D,
  op: PlanOp,
  images: Map<string, HTMLImageElement>,
  cssNameFor: (family: string, weight: number) => string,
): void {
  switch (op.op) {
    case "rect": {
      ctx.save();
      ctx.globalAlpha = op.opacity;
      ctx.fillStyle = toCssColor(op.fill);
      pathRoundedRect(ctx, op.x, op.y, op.w, op.h, radii(op));
      ctx.fill();
      ctx.restore();
      break;
    }

    case "gradient": {
      ctx.save();
      ctx.globalAlpha = op.opacity;
      const gradient =
        op.direction === "vertical"
          ? ctx.createLinearGradient(op.x, op.y, op.x, op.y + op.h)
          : ctx.createLinearGradient(op.x, op.y, op.x + op.w, op.y);
      for (const stop of op.stops) {
        gradient.addColorStop(Math.min(Math.max(stop.offset, 0), 1), toCssColor(stop.color));
      }
      ctx.fillStyle = gradient;
      pathRoundedRect(ctx, op.x, op.y, op.w, op.h, radii(op));
      ctx.fill();
      ctx.restore();
      break;
    }

    case "image": {
      const image = images.get(op.asset_id);
      if (!image?.complete || image.naturalWidth === 0) break;
      ctx.save();
      ctx.globalAlpha = op.opacity;
      pathRoundedRect(ctx, op.x, op.y, op.w, op.h, radii(op));
      ctx.clip();
      ctx.filter = filterFor(op);
      ctx.drawImage(image, op.sx, op.sy, op.sw, op.sh, op.x, op.y, op.w, op.h);
      ctx.restore();
      break;
    }

    case "text": {
      ctx.save();
      ctx.globalAlpha = op.opacity;
      ctx.fillStyle = toCssColor(op.fill);
      ctx.textBaseline = "alphabetic";
      ctx.textAlign = "left";
      ctx.font = fontShorthand({
        weight: op.weight,
        size: op.size,
        cssName: cssNameFor(op.family, op.weight),
      });
      if (op.tracking) ctx.letterSpacing = `${op.tracking}px`;

      const measured = ctx.measureText(op.text).width;
      // Correct only real divergence; below this the difference is invisible
      // and the extra transform would cost more than it fixes.
      if (op.width > 0 && measured > 0 && Math.abs(measured - op.width) / op.width > 0.003) {
        ctx.translate(op.x, op.y);
        ctx.scale(op.width / measured, 1);
        ctx.fillText(op.text, 0, 0);
      } else {
        ctx.fillText(op.text, op.x, op.y);
      }
      ctx.restore();
      break;
    }

    case "line": {
      ctx.save();
      ctx.globalAlpha = op.opacity;
      ctx.strokeStyle = toCssColor(op.stroke);
      ctx.lineWidth = op.width;
      ctx.lineCap = "butt";
      ctx.beginPath();
      ctx.moveTo(op.x1, op.y1);
      ctx.lineTo(op.x2, op.y2);
      ctx.stroke();
      ctx.restore();
      break;
    }
  }
}

/* ------------------------------------------------------------------ loading */

const imageCache = new Map<string, HTMLImageElement>();

/** Loads (and caches) every image a plan references. */
export function loadPlanImages(plan: RenderPlan): {
  images: Map<string, HTMLImageElement>;
  pending: Promise<void>;
} {
  const waits: Promise<void>[] = [];
  const images = new Map<string, HTMLImageElement>();

  for (const op of plan.ops) {
    if (op.op !== "image" || images.has(op.asset_id)) continue;

    let image = imageCache.get(op.asset_id);
    if (!image) {
      image = new Image();
      image.crossOrigin = "anonymous";
      image.src = op.src;
      imageCache.set(op.asset_id, image);
    }
    images.set(op.asset_id, image);

    if (!image.complete || image.naturalWidth === 0) {
      const target = image;
      waits.push(
        new Promise<void>((resolve) => {
          target.addEventListener("load", () => resolve(), { once: true });
          target.addEventListener("error", () => resolve(), { once: true });
        }),
      );
    }
  }

  return { images, pending: Promise.all(waits).then(() => undefined) };
}

const fontWaits = new Map<string, Promise<void>>();

/**
 * Waits for the plan's fonts to be usable.
 *
 * Drawing before the face is ready silently falls back to a system font and
 * the preview would briefly disagree with the export.
 */
export function loadPlanFonts(fonts: PlanFont[]): Promise<void> {
  const waits = fonts.map((font) => {
    const spec = `${font.weight} 100px "${font.css_name}"`;
    let wait = fontWaits.get(spec);
    if (!wait) {
      wait = document.fonts
        .load(spec, "अ Aa0")
        .then(() => undefined)
        .catch(() => undefined);
      fontWaits.set(spec, wait);
    }
    return wait;
  });
  return Promise.all(waits).then(() => undefined);
}

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Circle, Group, Layer, Line as KonvaLine, Rect, Shape, Stage } from "react-konva";
import type Konva from "konva";
import type { RenderPlan } from "../api/types";
import { drawPlan, loadPlanFonts, loadPlanImages } from "./planRenderer";

interface Props {
  plan: RenderPlan | null;
  /** Draws the safe-area guides over the artwork. */
  showGuides: boolean;
  /** Enables click/drag to move the photo's focal point. */
  focalEditing: boolean;
  focal: { x: number; y: number };
  onFocalChange: (point: { x: number; y: number }) => void;
  /** Bounding box of the hero photo in canvas coordinates, if there is one. */
  heroBox: { x: number; y: number; w: number; h: number } | null;
  stale: boolean;
  /** When true the canvas is drawn at 1:1 and the area scrolls. */
  zoomed: boolean;
}

/**
 * Renders the plan on a Konva stage scaled to fit its container.
 *
 * The plan is drawn by one custom `Shape` so the canvas replay stays exactly
 * the logic in `planRenderer`. Konva earns its place on the layer above:
 * stage scaling, pointer coordinates in canvas space, and hit-testing for the
 * focal-point reticle.
 */
export function PreviewStage({
  plan,
  showGuides,
  focalEditing,
  focal,
  onFocalChange,
  heroBox,
  stale,
  zoomed,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const shapeRef = useRef<Konva.Shape>(null);
  const [box, setBox] = useState({ width: 0, height: 0 });
  const [assetsReady, setAssetsReady] = useState(0);

  const width = plan?.width ?? 1080;
  const height = plan?.height ?? 1350;

  // Fit into the available area, never upscaling past 1:1. Zoomed shows the
  // artwork at full size so small type can actually be judged.
  const scale = useMemo(() => {
    if (zoomed) return 1;
    if (!box.width || !box.height) return 0;
    return Math.min(box.width / width, box.height / height, 1);
  }, [box, width, height, zoomed]);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width: w, height: h } = entry.contentRect;
      setBox({ width: w, height: h });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const images = useMemo(() => (plan ? loadPlanImages(plan) : null), [plan]);

  // Redraw once fonts and images are actually available.
  useEffect(() => {
    if (!plan || !images) return;
    let cancelled = false;
    void Promise.all([loadPlanFonts(plan.fonts), images.pending]).then(() => {
      if (!cancelled) setAssetsReady((value) => value + 1);
    });
    return () => {
      cancelled = true;
    };
  }, [plan, images]);

  const cssNameFor = useCallback(
    (family: string, weight: number) =>
      plan?.fonts.find((font) => font.family === family && font.weight === weight)?.css_name ??
      plan?.fonts.find((font) => font.family === family)?.css_name ??
      "sans-serif",
    [plan],
  );

  useEffect(() => {
    shapeRef.current?.getLayer()?.batchDraw();
  }, [plan, assetsReady, scale]);

  const applyPointer = useCallback(
    (stage: Konva.Stage | null) => {
      if (!stage || !heroBox) return;
      const pointer = stage.getPointerPosition();
      if (!pointer) return;
      onFocalChange({
        x: Math.min(Math.max((pointer.x / scale - heroBox.x) / heroBox.w, 0), 1),
        y: Math.min(Math.max((pointer.y / scale - heroBox.y) / heroBox.h, 0), 1),
      });
    },
    [heroBox, scale, onFocalChange],
  );

  const dragging = useRef(false);

  if (!plan || scale <= 0) {
    return <div ref={containerRef} className="h-full w-full" />;
  }

  const margin = plan.safe_margin;
  const reticleX = heroBox ? heroBox.x + focal.x * heroBox.w : 0;
  const reticleY = heroBox ? heroBox.y + focal.y * heroBox.h : 0;
  const canPickFocal = focalEditing && !!heroBox;

  return (
    <div
      ref={containerRef}
      className={`flex h-full w-full justify-center ${
        zoomed ? "items-start overflow-auto" : "items-center"
      }`}
    >
      <div
        className="proof-shadow relative shrink-0 overflow-hidden rounded-[3px] transition-opacity duration-100"
        style={{
          width: width * scale,
          height: height * scale,
          opacity: stale ? 0.62 : 1,
          cursor: canPickFocal ? "crosshair" : "default",
        }}
      >
        <Stage
          width={width * scale}
          height={height * scale}
          scale={{ x: scale, y: scale }}
          onMouseDown={(event) => {
            if (!canPickFocal) return;
            dragging.current = true;
            applyPointer(event.target.getStage());
          }}
          onMouseMove={(event) => {
            if (canPickFocal && dragging.current) applyPointer(event.target.getStage());
          }}
          onMouseUp={() => {
            dragging.current = false;
          }}
          onMouseLeave={() => {
            dragging.current = false;
          }}
          onTouchStart={(event) => {
            if (!canPickFocal) return;
            dragging.current = true;
            applyPointer(event.target.getStage());
          }}
          onTouchMove={(event) => {
            if (canPickFocal && dragging.current) applyPointer(event.target.getStage());
          }}
          onTouchEnd={() => {
            dragging.current = false;
          }}
        >
          <Layer listening={false}>
            <Shape
              ref={shapeRef}
              sceneFunc={(context) => {
                const ctx = context._context as CanvasRenderingContext2D;
                drawPlan(ctx, plan, images?.images ?? new Map(), cssNameFor);
              }}
              // The plan paints the full canvas, so hit-testing it is wasted work.
              perfectDrawEnabled={false}
              listening={false}
            />
          </Layer>

          {(showGuides || canPickFocal) && (
            <Layer listening={false}>
              {showGuides && (
                <>
                  {/* Everything that must not be clipped lives inside this box. */}
                  <Rect
                    x={margin}
                    y={margin}
                    width={width - margin * 2}
                    height={height - margin * 2}
                    stroke="#3ddc9a"
                    strokeWidth={2 / scale}
                    dash={[10 / scale, 7 / scale]}
                    opacity={0.9}
                  />
                  {/* Centre marks, for judging optical balance. */}
                  <KonvaLine
                    points={[width / 2, 0, width / 2, 18 / scale]}
                    stroke="#3ddc9a"
                    strokeWidth={2 / scale}
                    opacity={0.75}
                  />
                  <KonvaLine
                    points={[width / 2, height - 18 / scale, width / 2, height]}
                    stroke="#3ddc9a"
                    strokeWidth={2 / scale}
                    opacity={0.75}
                  />
                </>
              )}

              {canPickFocal && (
                <Group x={reticleX} y={reticleY}>
                  {/* Dark halo first so the reticle stays readable on any photo. */}
                  <Circle radius={26 / scale} stroke="#00000099" strokeWidth={5 / scale} />
                  <Circle radius={26 / scale} stroke="#ffffff" strokeWidth={2.5 / scale} />
                  <Circle radius={3.5 / scale} fill="#ffffff" />
                  {[
                    [-42, 0, -30, 0],
                    [30, 0, 42, 0],
                    [0, -42, 0, -30],
                    [0, 30, 0, 42],
                  ].map((points, index) => (
                    <KonvaLine
                      key={index}
                      points={points.map((value) => value / scale)}
                      stroke="#ffffff"
                      strokeWidth={2.5 / scale}
                      shadowColor="#000000"
                      shadowBlur={5 / scale}
                      shadowOpacity={0.85}
                    />
                  ))}
                </Group>
              )}
            </Layer>
          )}
        </Stage>
      </div>
    </div>
  );
}

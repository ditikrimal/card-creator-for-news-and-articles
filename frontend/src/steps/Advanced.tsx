import { useId, useState, type ReactNode } from "react";
import { useStudio } from "../store";
import { Button, Field } from "../components/ui";
import type { ThemeOverrides } from "../api/types";

/**
 * Everything the application normally decides for you.
 *
 * Collapsed by default and reporting how many things have been changed, so it
 * reads as an escape hatch rather than as work to be done. Every control here
 * starts at "whatever the template says" and can be put back with one button --
 * without that, an accidental override becomes a mystery three posts later.
 */

const COLOUR_FIELDS: { key: keyof ThemeOverrides; label: string; hint: string }[] = [
  { key: "accent", label: "Accent", hint: "Badges, date pill, rules" },
  { key: "ink", label: "Text", hint: "Headline and body" },
  { key: "surface", label: "Background", hint: "Behind the design" },
  { key: "muted", label: "Secondary text", hint: "Website, captions" },
  { key: "hairline", label: "Lines", hint: "Dividers and borders" },
];

function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 py-1">
      <span className="min-w-0">
        <span className="block text-[14px] text-ink">{label}</span>
        {hint && <span className="block text-[12.5px] text-ink-3">{hint}</span>}
      </span>
      <span className="shrink-0">{children}</span>
    </div>
  );
}

function ColourControl({
  value,
  fallback,
  onChange,
  label,
}: {
  value: string | null;
  fallback: string;
  onChange: (value: string | null) => void;
  label: string;
}) {
  const id = useId();
  const active = value !== null;
  return (
    <span className="flex items-center gap-2">
      {active && (
        <button
          type="button"
          onClick={() => onChange(null)}
          className="text-[12.5px] font-medium text-accent hover:underline"
        >
          Reset
        </button>
      )}
      <span className="numeric text-ink-3">{(value ?? fallback).toUpperCase()}</span>
      <label
        htmlFor={id}
        className={`size-9 cursor-pointer rounded-lg border ${
          active ? "border-accent ring-2 ring-accent-soft" : "border-line-strong"
        }`}
        style={{ background: value ?? fallback }}
      >
        <input
          id={id}
          type="color"
          aria-label={label}
          value={(value ?? fallback).slice(0, 7)}
          onChange={(event) => onChange(event.target.value.toUpperCase())}
          className="size-full cursor-pointer opacity-0"
        />
      </label>
    </span>
  );
}

function Range({
  value,
  onChange,
  min,
  max,
  step = 1,
  label,
}: {
  value: number;
  onChange: (value: number) => void;
  min: number;
  max: number;
  step?: number;
  label: string;
}) {
  return (
    <input
      type="range"
      aria-label={label}
      className="slider w-36"
      min={min}
      max={max}
      step={step}
      value={value}
      onChange={(event) => onChange(Number(event.target.value))}
    />
  );
}

export function AdvancedSection() {
  const [open, setOpen] = useState(false);
  const design = useStudio((s) => s.design);
  const brands = useStudio((s) => s.brands);
  const setImage = useStudio((s) => s.setImage);
  const setTheme = useStudio((s) => s.setTheme);
  const setAd = useStudio((s) => s.setAd);
  const reset = useStudio((s) => s.resetAdvanced);

  const brand = brands.find((entry) => entry.id === design.brand_id);
  const palette = brand?.palette;

  const fallbacks: Record<keyof ThemeOverrides, string> = {
    accent: palette?.accent ?? "#D92D20",
    ink: "#FFFFFF",
    surface: "#0C1016",
    muted: palette?.muted ?? "#64748B",
    hairline: "#334155",
  };

  const changed =
    Object.values(design.theme).filter(Boolean).length +
    (design.headline_scale !== 1 ? 1 : 0) +
    (design.image.brightness !== 1 ? 1 : 0) +
    (design.image.saturation !== 1 ? 1 : 0) +
    (design.image.grayscale ? 1 : 0) +
    (design.image.radius !== null ? 1 : 0) +
    (design.image.scrim === false ? 1 : 0);

  return (
    <section className="card overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        className="flex w-full items-center gap-3 px-4 py-3.5 text-left hover:bg-sunken/60 sm:px-5"
      >
        <svg
          viewBox="0 0 20 20"
          aria-hidden="true"
          className="size-4 shrink-0 text-ink-3"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
        >
          <path d="M3 6h9M15 6h2M3 14h2M8 14h9" strokeLinecap="round" />
          <circle cx="13.5" cy="6" r="2" />
          <circle cx="6.5" cy="14" r="2" />
        </svg>
        <span className="flex-1 text-[15px] font-medium text-ink-2">Advanced options</span>
        {changed > 0 && (
          <span className="rounded-full bg-accent-soft px-2.5 py-1 text-[12.5px] font-semibold text-accent">
            {changed} changed
          </span>
        )}
        <svg
          viewBox="0 0 12 12"
          aria-hidden="true"
          className={`size-3 shrink-0 text-ink-3 transition-transform duration-150 ${
            open ? "rotate-90" : ""
          }`}
        >
          <path d="M4 2l4 4-4 4" fill="none" stroke="currentColor" strokeWidth="1.8" />
        </svg>
      </button>

      {open && (
        <div className="space-y-5 border-t border-line px-4 pb-5 pt-4 sm:px-5">
          <p className="text-[13px] leading-snug text-ink-3">
            The template already sets all of this. Change something here only when a particular
            post needs it.
          </p>

          <div>
            <h3 className="mb-1.5 text-[13px] font-semibold tracking-wide text-ink-2 uppercase">
              Colours
            </h3>
            <div className="divide-y divide-line">
              {COLOUR_FIELDS.map((field) => (
                <Row key={field.key} label={field.label} hint={field.hint}>
                  <ColourControl
                    label={field.label}
                    value={design.theme[field.key]}
                    fallback={fallbacks[field.key]}
                    onChange={(value) => setTheme({ [field.key]: value })}
                  />
                </Row>
              ))}
            </div>
          </div>

          <div>
            <h3 className="mb-1.5 text-[13px] font-semibold tracking-wide text-ink-2 uppercase">
              Photo
            </h3>
            <div className="divide-y divide-line">
              <Row label="Brightness" hint={`${Math.round(design.image.brightness * 100)}%`}>
                <Range
                  label="Brightness"
                  min={40}
                  max={140}
                  value={Math.round(design.image.brightness * 100)}
                  onChange={(value) => setImage({ brightness: value / 100 })}
                />
              </Row>
              <Row label="Colour strength" hint={`${Math.round(design.image.saturation * 100)}%`}>
                <Range
                  label="Colour strength"
                  min={0}
                  max={200}
                  value={Math.round(design.image.saturation * 100)}
                  onChange={(value) => setImage({ saturation: value / 100 })}
                />
              </Row>
              <Row label="Corner rounding" hint={design.image.radius === null ? "template" : `${design.image.radius}px`}>
                <Range
                  label="Corner rounding"
                  min={0}
                  max={64}
                  value={design.image.radius ?? 0}
                  onChange={(radius) => setImage({ radius })}
                />
              </Row>
              <Row label="Black and white">
                <input
                  type="checkbox"
                  aria-label="Black and white"
                  className="size-5 accent-accent"
                  checked={design.image.grayscale}
                  onChange={(event) => setImage({ grayscale: event.target.checked })}
                />
              </Row>
              <Row label="Darken behind text" hint="Keeps overlaid words legible">
                <input
                  type="checkbox"
                  aria-label="Darken behind text"
                  className="size-5 accent-accent"
                  checked={design.image.scrim !== false}
                  onChange={(event) => setImage({ scrim: event.target.checked ? null : false })}
                />
              </Row>
            </div>
          </div>

          {design.ad.enabled && (
            <div>
              <h3 className="mb-1.5 text-[13px] font-semibold tracking-wide text-ink-2 uppercase">
                Advertisement
              </h3>
              <div className="divide-y divide-line">
                <Row label="Fit height to banner" hint="Off lets you set it yourself">
                  <input
                    type="checkbox"
                    aria-label="Fit height to banner"
                    className="size-5 accent-accent"
                    checked={design.ad.auto_height}
                    onChange={(event) => setAd({ auto_height: event.target.checked })}
                  />
                </Row>
                {!design.ad.auto_height && (
                  <Row label="Strip height" hint={`${design.ad.height}px`}>
                    <Range
                      label="Strip height"
                      min={80}
                      max={220}
                      value={design.ad.height}
                      onChange={(height) => setAd({ height })}
                    />
                  </Row>
                )}
                <Field label="">
                  <input
                    className="control"
                    style={{ fontFamily: "var(--font-deva)" }}
                    aria-label="Advertisement label"
                    value={design.ad.label_text}
                    onChange={(event) => setAd({ label_text: event.target.value })}
                    placeholder="विज्ञापन"
                  />
                </Field>
              </div>
            </div>
          )}

          <Button variant="default" full disabled={changed === 0} onClick={reset}>
            {changed === 0 ? "Nothing to reset" : `Reset ${changed} change${changed > 1 ? "s" : ""}`}
          </Button>
        </div>
      )}
    </section>
  );
}

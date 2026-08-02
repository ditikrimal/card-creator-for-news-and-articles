import { useId, type ReactElement } from "react";
import { useStudio } from "../store";
import {
  Button,
  ConfirmButton,
  Dropzone,
  Field,
  Segmented,
  Step,
  TextInput,
  TextArea,
  Toggle,
} from "../components/ui";
import type { AdPosition, HeadlineFit } from "../api/types";

/* ------------------------------------------------------------- 1. Brand ---- */

export function BrandStep() {
  const brands = useStudio((s) => s.brands);
  const brandId = useStudio((s) => s.design.brand_id);
  const logoScale = useStudio((s) => s.design.logo_scale);
  const setDesign = useStudio((s) => s.setDesign);
  const logoId = useId();

  return (
    <Step index={1} title="Brand" hint="Everything else follows from this choice.">
      <div className="grid grid-cols-2 gap-2.5">
        {brands.map((brand) => {
          const selected = brand.id === brandId;
          return (
            <button
              key={brand.id}
              type="button"
              className="tile p-3"
              aria-pressed={selected}
              onClick={() => setDesign({ brand_id: brand.id })}
            >
              {/* Tall enough that a square lockup is not dwarfed by a wide
                  wordmark sharing the same row. */}
              <span className="flex h-16 items-center justify-center rounded-md bg-sunken px-2">
                <img
                  src={brand.logoUrl}
                  alt={brand.label}
                  className="max-h-14 max-w-full object-contain"
                />
              </span>
              <span className="mt-2 flex items-center gap-1.5">
                <span
                  aria-hidden="true"
                  className="size-2.5 shrink-0 rounded-full"
                  style={{ background: brand.palette.accent }}
                />
                <span className="truncate text-[13.5px] font-medium text-ink">{brand.label}</span>
              </span>
            </button>
          );
        })}
      </div>

      <div className="mt-4">
        <Field
          label="Logo size"
          htmlFor={logoId}
          hint={
            logoScale === 1 ? (
              <span className="numeric text-ink-3">normal</span>
            ) : (
              <button
                type="button"
                onClick={() => setDesign({ logo_scale: 1 })}
                className="text-[12.5px] font-medium text-accent hover:underline"
              >
                Reset
              </button>
            )
          }
        >
          <div className="flex items-center gap-3">
            <span aria-hidden="true" className="text-[12px] font-semibold text-ink-3">
              A
            </span>
            <input
              id={logoId}
              type="range"
              className="slider flex-1"
              min={50}
              max={180}
              step={5}
              value={Math.round(logoScale * 100)}
              onChange={(event) => setDesign({ logo_scale: Number(event.target.value) / 100 })}
            />
            <span aria-hidden="true" className="text-[17px] font-semibold text-ink-3">
              A
            </span>
            <span className="numeric w-10 text-right text-ink-3">
              {Math.round(logoScale * 100)}%
            </span>
          </div>
        </Field>
      </div>
    </Step>
  );
}

/* ------------------------------------------------------------- 2. Photo ---- */

export function PhotoStep() {
  const photos = useStudio((s) => s.photos);
  const selected = useStudio((s) => s.design.image_asset_id);
  const uploading = useStudio((s) => s.uploading);
  const setDesign = useStudio((s) => s.setDesign);
  const uploadPhoto = useStudio((s) => s.uploadPhoto);
  const removePhoto = useStudio((s) => s.removePhoto);

  const current = photos.find((photo) => photo.id === selected);

  return (
    <Step
      index={2}
      title="Photo"
      status={
        current ? (
          <span className="numeric text-ink-3">
            {current.width}×{current.height}
          </span>
        ) : null
      }
    >
      <Dropzone
        onFile={uploadPhoto}
        busy={uploading}
        tall={!current}
        label={current ? "Choose a different photo" : "Tap to add a photo"}
        hint="or drag one here"
      />

      {photos.length > 0 && (
        <div className="mt-3 grid grid-cols-4 gap-2 sm:grid-cols-5">
          {photos.slice(0, 15).map((photo) => {
            const active = photo.id === selected;
            return (
              <div key={photo.id} className="group relative">
                <button
                  type="button"
                  aria-pressed={active}
                  aria-label={`Use ${photo.original_name || "this photo"}`}
                  onClick={() => setDesign({ image_asset_id: active ? null : photo.id })}
                  className={`block aspect-square w-full overflow-hidden rounded-lg border-2 transition-all duration-100 ${
                    active
                      ? "border-accent ring-2 ring-accent-soft"
                      : "border-line hover:border-line-strong"
                  }`}
                >
                  <img src={photo.url} alt="" className="size-full object-cover" />
                </button>
                <button
                  type="button"
                  aria-label="Remove photo"
                  onClick={() => void removePhoto(photo.id)}
                  className="absolute -right-1.5 -top-1.5 hidden size-6 items-center justify-center rounded-full border border-line bg-card text-ink-2 shadow-sm hover:text-danger group-hover:flex focus-visible:flex"
                >
                  <svg viewBox="0 0 12 12" aria-hidden="true" className="size-3">
                    <path
                      d="M3 3l6 6M9 3l-6 6"
                      stroke="currentColor"
                      strokeWidth="1.8"
                      strokeLinecap="round"
                    />
                  </svg>
                </button>
              </div>
            );
          })}
        </div>
      )}

      {current && (
        <p className="mt-3 text-[13px] leading-snug text-ink-3">
          Use <strong className="font-medium text-ink-2">Focal point</strong> above the preview to
          choose what stays in frame.
        </p>
      )}
    </Step>
  );
}

/* ---------------------------------------------------------- 3. Headline ---- */

const FIT_STYLES: Record<HeadlineFit["status"], { label: string; className: string }> = {
  empty: { label: "", className: "" },
  good: { label: "Good length", className: "bg-good/12 text-good" },
  tight: { label: "Getting long", className: "bg-warn/14 text-warn" },
  over: { label: "Too long", className: "bg-danger/12 text-danger" },
};

function HeadlineMeter() {
  const fit = useStudio((s) => s.plan?.headline);
  if (!fit || fit.status === "empty") return null;

  const style = FIT_STYLES[fit.status];
  const filled = Math.max(0.08, Math.min(fit.fill, 1));
  const barColour =
    fit.status === "good" ? "bg-good" : fit.status === "tight" ? "bg-warn" : "bg-danger";

  return (
    <div className="mt-2.5">
      <div className="flex items-center justify-between gap-3">
        <span
          className={`rounded-full px-2.5 py-1 text-[12.5px] font-semibold ${style.className}`}
        >
          {style.label}
        </span>
        <span className="numeric text-ink-3">
          {fit.characters} chars · {fit.lines} {fit.lines === 1 ? "line" : "lines"}
        </span>
      </div>
      <div
        className="mt-2 h-1.5 overflow-hidden rounded-full bg-sunken"
        role="meter"
        aria-valuenow={Math.round(filled * 100)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Headline size"
      >
        {/* The bar shows how large the headline is being drawn, not a character
            count -- that is what actually decides whether it reads in a feed. */}
        <div
          className={`h-full rounded-full transition-[width] duration-200 ${barColour}`}
          style={{ width: `${filled * 100}%` }}
        />
      </div>
      {fit.status === "over" && (
        <p className="mt-1.5 text-[13px] leading-snug text-danger">
          Shorten the headline so it stays readable on a phone.
        </p>
      )}
    </div>
  );
}

export function HeadlineStep() {
  const design = useStudio((s) => s.design);
  const today = useStudio((s) => s.today);
  const setDesign = useStudio((s) => s.setDesign);
  const resetDate = useStudio((s) => s.resetDateToToday);
  const ids = { headline: useId(), category: useId(), date: useId(), footer: useId() };

  const dateIsToday = !!today && design.date_text.trim() === today.formatted;

  return (
    <Step index={3} title="Headline">
      <TextArea
        id={ids.headline}
        big
        rows={3}
        value={design.headline}
        onChange={(headline) => setDesign({ headline })}
        placeholder="मुख्य समाचार शीर्षक"
      />
      <HeadlineMeter />

      <div className="mt-4">
        <Field label="Headline size">
          {/* The auto-fit already picks the largest size that fits. This lets
              the operator hand some of it back when a headline feels shouty. */}
          <Segmented
            label="Headline size"
            value={
              design.headline_scale >= 0.98
                ? "full"
                : design.headline_scale >= 0.84
                  ? "medium"
                  : "small"
            }
            onChange={(value) =>
              setDesign({
                headline_scale: value === "full" ? 1 : value === "medium" ? 0.86 : 0.72,
              })
            }
            options={[
              { value: "full", label: "Large" },
              { value: "medium", label: "Medium" },
              { value: "small", label: "Small" },
            ]}
          />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3">
        <Field label="Category" htmlFor={ids.category}>
          <TextInput
            id={ids.category}
            deva
            value={design.category}
            onChange={(category) => setDesign({ category })}
            placeholder="स्वास्थ्य"
          />
        </Field>
        <Field
          label="Date"
          htmlFor={ids.date}
          hint={
            dateIsToday ? (
              <span className="text-[12.5px] text-ink-3">today</span>
            ) : (
              <button
                type="button"
                onClick={resetDate}
                className="text-[12.5px] font-medium text-accent hover:underline"
              >
                Use today
              </button>
            )
          }
        >
          <TextInput
            id={ids.date}
            deva
            value={design.date_text}
            onChange={(date_text) => setDesign({ date_text })}
            placeholder={today?.formatted ?? "२०८३ साउन १६"}
          />
        </Field>
      </div>

      <div className="mt-3">
        <Field label="Footer line" htmlFor={ids.footer}>
          <TextInput
            id={ids.footer}
            deva
            value={design.footer_text}
            onChange={(footer_text) => setDesign({ footer_text })}
            placeholder="विस्तृत कमेन्टमा"
          />
        </Field>
      </div>
    </Step>
  );
}

/* ---------------------------------------------------------- 4. Template ---- */

function PlatformPicker() {
  const presets = useStudio((s) => s.presets);
  const platforms = useStudio((s) => s.platforms);
  const current = useStudio((s) => s.design.size_preset);
  const setDesign = useStudio((s) => s.setDesign);

  const active = presets.find((preset) => preset.key === current);
  const platform = active?.platform ?? platforms[0];
  const sizes = presets.filter((preset) => preset.platform === platform);

  if (!platforms.length) return null;

  return (
    <div className="mb-4 space-y-2.5">
      <Field label="Where are you posting it?">
        <div className="flex flex-wrap gap-1.5">
          {platforms.map((name) => {
            const selected = name === platform;
            return (
              <button
                key={name}
                type="button"
                aria-pressed={selected}
                onClick={() => {
                  // Keep the same shape where the platform offers it.
                  const options = presets.filter((preset) => preset.platform === name);
                  const sameShape = options.find(
                    (preset) => preset.width === active?.width && preset.height === active?.height,
                  );
                  setDesign({ size_preset: (sameShape ?? options[0]).key });
                }}
                className={`min-h-10 rounded-lg border px-3.5 text-[14px] font-medium transition-colors duration-100 ${
                  selected
                    ? "border-accent bg-accent-soft text-accent"
                    : "border-line bg-card text-ink-2 hover:border-line-strong"
                }`}
              >
                {name}
              </button>
            );
          })}
        </div>
      </Field>

      <div className="flex flex-wrap gap-1.5">
        {sizes.map((preset) => {
          const selected = preset.key === current;
          return (
            <button
              key={preset.key}
              type="button"
              aria-pressed={selected}
              title={preset.note}
              onClick={() => setDesign({ size_preset: preset.key })}
              className={`min-h-10 rounded-lg border px-3 text-left transition-colors duration-100 ${
                selected
                  ? "border-accent bg-accent-soft"
                  : "border-line bg-card hover:border-line-strong"
              }`}
            >
              <span
                className={`block text-[13.5px] font-medium ${
                  selected ? "text-accent" : "text-ink"
                }`}
              >
                {preset.label}
              </span>
              <span className="numeric block text-ink-3">
                {preset.width}×{preset.height}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function TemplateStep() {
  const templates = useStudio((s) => s.templates);
  const templateId = useStudio((s) => s.design.template_id);
  const setDesign = useStudio((s) => s.setDesign);

  return (
    <Step index={4} title="Template & size">
      <PlatformPicker />
      <div className="grid gap-2.5">
        {templates.map((template) => {
          const selected = template.id === templateId;
          return (
            <button
              key={template.id}
              type="button"
              className="tile flex items-center gap-3 p-3"
              aria-pressed={selected}
              onClick={() => setDesign({ template_id: template.id })}
            >
              <TemplateGlyph id={template.id} selected={selected} />
              <span className="min-w-0 flex-1">
                <span
                  className={`block text-[15px] font-semibold ${
                    selected ? "text-accent" : "text-ink"
                  }`}
                >
                  {template.name}
                </span>
                <span className="mt-0.5 block text-[13px] leading-snug text-ink-3">
                  {template.description}
                </span>
              </span>
            </button>
          );
        })}
      </div>
    </Step>
  );
}

/** A tiny diagram of the layout, so the choice can be made without reading. */
function TemplateGlyph({ id, selected }: { id: string; selected: boolean }) {
  const photo = selected ? "#0f7b5f" : "#c3cad3";
  const text = selected ? "#7fc0ac" : "#dde2e8";
  const shapes: Record<string, ReactElement> = {
    editorial: (
      <>
        <rect x="0" y="0" width="34" height="30" rx="2" fill={photo} />
        <rect x="3" y="19" width="22" height="3.4" rx="1.7" fill="#fff" opacity="0.95" />
        <rect x="3" y="24" width="16" height="3.4" rx="1.7" fill="#fff" opacity="0.95" />
        <rect x="0" y="32" width="34" height="8" rx="2" fill={text} />
      </>
    ),
    "full-background": (
      <>
        <rect x="0" y="0" width="34" height="40" rx="2" fill={photo} />
        <rect x="6" y="15" width="22" height="3.6" rx="1.8" fill="#fff" opacity="0.95" />
        <rect x="9" y="21" width="16" height="3.6" rx="1.8" fill="#fff" opacity="0.95" />
      </>
    ),
    split: (
      <>
        <rect x="0" y="0" width="34" height="5" rx="2" fill={selected ? "#0f7b5f" : "#aab4c0"} />
        <rect x="0" y="6" width="34" height="19" rx="2" fill={photo} />
        <rect x="0" y="27" width="26" height="4" rx="2" fill={text} />
        <rect x="0" y="33" width="20" height="4" rx="2" fill={text} />
      </>
    ),
    breaking: (
      <>
        <rect x="0" y="0" width="34" height="6" rx="2" fill="#d33" />
        <rect x="0" y="7" width="34" height="18" rx="2" fill={photo} />
        <rect x="0" y="27" width="28" height="4.4" rx="2.2" fill={text} />
        <rect x="0" y="33.5" width="21" height="4.4" rx="2.2" fill={text} />
      </>
    ),
    sponsored: (
      <>
        <rect x="0" y="0" width="34" height="5" rx="2" fill={text} />
        <rect x="0" y="6.5" width="34" height="14" rx="2" fill={photo} />
        <rect x="0" y="22" width="26" height="4" rx="2" fill={text} />
        <rect
          x="0"
          y="29"
          width="34"
          height="11"
          rx="2"
          fill="none"
          stroke={selected ? "#0f7b5f" : "#aab4c0"}
          strokeWidth="1.6"
          strokeDasharray="3 2"
        />
      </>
    ),
  };
  return (
    <span className="shrink-0 rounded-md bg-sunken p-1.5">
      <svg viewBox="0 0 34 40" width="26" height="31" aria-hidden="true">
        {shapes[id] ?? shapes.editorial}
      </svg>
    </span>
  );
}

/* ----------------------------------------------------- 5. Advertisement ---- */

const POSITIONS: { value: AdPosition; label: string }[] = [
  { value: "bottom_strip", label: "Bottom" },
  { value: "top_strip", label: "Top" },
  { value: "right_sidebar", label: "Side" },
];

export function AdvertisementStep() {
  const ads = useStudio((s) => s.ads);
  const adAssets = useStudio((s) => s.adAssets);
  const ad = useStudio((s) => s.design.ad);
  const uploading = useStudio((s) => s.uploading);
  const uploadBanner = useStudio((s) => s.uploadBanner);
  const selectBanner = useStudio((s) => s.selectBanner);
  const pinBanner = useStudio((s) => s.pinBanner);
  const removeBanner = useStudio((s) => s.removeBanner);
  const clearHistory = useStudio((s) => s.clearBannerHistory);

  const active = ad.enabled ? ad.banner_id : null;
  const selected = ads.find((banner) => banner.id === ad.banner_id);
  const position = ad.position ?? selected?.default_position ?? "bottom_strip";
  const unpinned = ads.filter((banner) => !banner.pinned).length;

  return (
    <Step
      index={5}
      title="Advertisement"
      hint="Optional. Banners are saved here and can be reused any time."
      status={
        active ? (
          <span className="rounded-full bg-accent-soft px-2.5 py-1 text-[12.5px] font-semibold text-accent">
            On
          </span>
        ) : null
      }
    >
      <Dropzone onFile={uploadBanner} busy={uploading} label="Add a banner" hint="Wide images work best" />

      {ads.length > 0 && (
        <>
          <div className="mt-3 grid gap-2">
            {ads.map((banner) => {
              const asset = adAssets.find((a) => a.id === banner.asset_id);
              const isActive = active === banner.id;
              return (
                <div key={banner.id} className="tile p-2" data-selected={isActive}>
                  <div className="flex items-center gap-2.5">
                    <button
                      type="button"
                      aria-pressed={isActive}
                      onClick={() => selectBanner(isActive ? null : banner.id)}
                      className="flex min-w-0 flex-1 items-center gap-2.5 text-left"
                    >
                      {asset && (
                        <img
                          src={asset.url}
                          alt=""
                          className="h-9 w-20 shrink-0 rounded bg-sunken object-contain"
                        />
                      )}
                      <span className="min-w-0 flex-1">
                        <span
                          className={`block truncate text-[14px] font-medium ${
                            isActive ? "text-accent" : "text-ink"
                          }`}
                        >
                          {banner.name}
                        </span>
                        <span className="numeric block text-ink-3">
                          {asset ? `${asset.width}×${asset.height}` : "file missing"}
                          {banner.use_count > 0 && ` · used ${banner.use_count}×`}
                        </span>
                      </span>
                    </button>

                    <button
                      type="button"
                      aria-pressed={banner.pinned}
                      aria-label={banner.pinned ? "Unpin banner" : "Pin banner"}
                      title={banner.pinned ? "Unpin" : "Pin to the top and keep"}
                      onClick={() => void pinBanner(banner.id, !banner.pinned)}
                      className={`flex size-9 shrink-0 items-center justify-center rounded-lg transition-colors ${
                        banner.pinned
                          ? "text-accent"
                          : "text-ink-3 hover:bg-sunken hover:text-ink-2"
                      }`}
                    >
                      <svg viewBox="0 0 20 20" aria-hidden="true" className="size-[18px]">
                        <path
                          d="M10 2.5l2.2 4.6 5 .7-3.6 3.5.85 5-4.45-2.35L5.55 16.3l.85-5L2.8 7.8l5-.7z"
                          fill={banner.pinned ? "currentColor" : "none"}
                          stroke="currentColor"
                          strokeWidth="1.5"
                          strokeLinejoin="round"
                        />
                      </svg>
                    </button>

                    <ConfirmButton
                      label="Delete"
                      question="Delete?"
                      confirmLabel="Delete"
                      onConfirm={() => void removeBanner(banner.id)}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          {unpinned > 0 && (
            <div className="mt-2.5 flex justify-end">
              <ConfirmButton
                label={`Clear ${unpinned} unpinned`}
                question="Remove all unpinned banners?"
                confirmLabel="Clear"
                onConfirm={() => void clearHistory()}
              />
            </div>
          )}
        </>
      )}

      {active && (
        <div className="mt-4 space-y-3 border-t border-line pt-4">
          <Field label="Position">
            <Segmented
              label="Banner position"
              value={position}
              onChange={(value) => useStudio.getState().setAd({ position: value })}
              options={POSITIONS}
            />
          </Field>
          <Toggle
            checked={ad.show_label}
            onChange={(show_label) => useStudio.getState().setAd({ show_label })}
            label="Mark it as an advertisement"
            description="Recommended for paid placements"
          />
        </div>
      )}
    </Step>
  );
}

/* ---------------------------------------------------------- 6. Download ---- */

export function DownloadStep() {
  const exporting = useStudio((s) => s.exporting);
  const plan = useStudio((s) => s.plan);
  const headline = useStudio((s) => s.design.headline);
  const sizePreset = useStudio((s) => s.design.size_preset);
  const presets = useStudio((s) => s.presets);
  const exportPng = useStudio((s) => s.exportPng);

  const noHeadline = !headline.trim();
  const preset = presets.find((entry) => entry.key === sizePreset);

  return (
    <Step index={6} title="Download">
      <Button
        variant="primary"
        size="lg"
        full
        disabled={!plan || exporting}
        onClick={() => void exportPng(1)}
      >
        {exporting ? "Preparing…" : "Download PNG"}
      </Button>
      <p className="mt-2.5 text-center text-[13px] text-ink-3">
        {plan
          ? `${plan.width} × ${plan.height}${
              preset ? ` · ${preset.platform} ${preset.label.toLowerCase()}` : ""
            }`
          : "Preparing preview…"}
      </p>
      {noHeadline && (
        <p className="mt-2 text-center text-[13px] text-warn">Add a headline before posting.</p>
      )}
    </Step>
  );
}

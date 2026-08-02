/**
 * Mirrors the backend Pydantic models.
 *
 * The render plan is a contract, not a convenience type: the canvas renderer
 * replays it verbatim and is not allowed to make layout decisions of its own.
 */

export type AdPosition = "bottom_strip" | "top_strip" | "right_sidebar";
export type AssetKind = "upload" | "logo" | "ad" | "brand";

export interface AssetRecord {
  id: string;
  kind: AssetKind;
  filename: string;
  original_name: string;
  width: number;
  height: number;
  bytes: number;
  created_at: string;
  url: string;
}

export interface AdBanner {
  id: string;
  name: string;
  asset_id: string;
  advertiser: string;
  default_position: AdPosition;
  enabled: boolean;
  pinned: boolean;
  notes: string;
  created_at: string;
  use_count: number;
}

export interface BrandPalette {
  primary: string;
  accent: string;
  ink: string;
  surface: string;
  muted: string;
}

/** A hardcoded newsroom identity. Not editable. */
export interface BrandSummary {
  id: string;
  label: string;
  organizationName: string;
  website: string;
  logoUrl: string;
  logoKind: string;
  logoScale: number;
  palette: BrandPalette;
}

export interface TemplateSummary {
  id: string;
  name: string;
  description: string;
  tags: string[];
  defaults: Record<string, unknown>;
}

export interface CanvasPreset {
  key: string;
  label: string;
  platform: string;
  width: number;
  height: number;
  note: string;
}

export interface FontFamilyInfo {
  key: string;
  label: string;
  cssName: string;
  kind: string;
  scripts: string[];
  weights: number[];
}

export interface NepaliDate {
  gregorian: string;
  year: number;
  month: number;
  day: number;
  monthName: string;
  weekday: string;
  formatted: string;
  formattedWithWeekday: string;
}

/* ------------------------------------------------------------------ design */

export interface FocalPoint {
  x: number;
  y: number;
}

export interface ImageOptions {
  focal: FocalPoint;
  brightness: number;
  saturation: number;
  grayscale: boolean;
  radius: number | null;
  scrim: boolean | null;
  scrim_strength: number;
}

export interface AdSettings {
  enabled: boolean;
  banner_id: string | null;
  position: AdPosition | null;
  auto_height: boolean;
  height: number;
  sidebar_width: number;
  show_label: boolean;
  label_text: string;
}

/** Advanced colour overrides. `null` means "use the template and brand". */
export interface ThemeOverrides {
  accent: string | null;
  surface: string | null;
  ink: string | null;
  muted: string | null;
  hairline: string | null;
}

export interface DesignSpec {
  template_id: string;
  brand_id: string;
  headline: string;
  category: string;
  date_text: string;
  footer_text: string;
  /** Scales the headline type the template asked for. 1.0 is the template's own. */
  headline_scale: number;
  /** Scales the masthead, on top of the brand's own logo scale. */
  logo_scale: number;
  image_asset_id: string | null;
  image: ImageOptions;
  ad: AdSettings;
  theme: ThemeOverrides;
  size_preset: string;
}

/* -------------------------------------------------------------- render plan */

export interface RectOp {
  op: "rect";
  x: number;
  y: number;
  w: number;
  h: number;
  fill: string;
  radius: number;
  corners: number[] | null;
  opacity: number;
}

export interface GradientStop {
  offset: number;
  color: string;
}

export interface GradientOp {
  op: "gradient";
  x: number;
  y: number;
  w: number;
  h: number;
  direction: "vertical" | "horizontal";
  stops: GradientStop[];
  radius: number;
  corners: number[] | null;
  opacity: number;
}

export interface ImageOp {
  op: "image";
  asset_id: string;
  src: string;
  x: number;
  y: number;
  w: number;
  h: number;
  sx: number;
  sy: number;
  sw: number;
  sh: number;
  radius: number;
  corners: number[] | null;
  opacity: number;
  brightness: number;
  saturation: number;
  grayscale: boolean;
}

export interface TextOp {
  op: "text";
  text: string;
  x: number;
  /** Alphabetic baseline. */
  y: number;
  family: string;
  weight: number;
  size: number;
  fill: string;
  align: "left" | "center" | "right";
  tracking: number;
  /** Width the server measured with HarfBuzz. */
  width: number;
  opacity: number;
}

export interface LineOp {
  op: "line";
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  stroke: string;
  width: number;
  opacity: number;
}

export type PlanOp = RectOp | GradientOp | ImageOp | TextOp | LineOp;

export interface PlanFont {
  family: string;
  weight: number;
  css_name: string;
  file: string;
  ascent: number;
  descent: number;
  units_per_em: number;
}

export interface PlanWarning {
  code: string;
  message: string;
  severity: "info" | "warning";
}

/** How comfortably the headline landed. Drives the length indicator. */
export interface HeadlineFit {
  characters: number;
  lines: number;
  size: number;
  max_size: number;
  fill: number;
  truncated: boolean;
  status: "empty" | "good" | "tight" | "over";
}

export interface RenderPlan {
  width: number;
  height: number;
  background: string;
  ops: PlanOp[];
  fonts: PlanFont[];
  warnings: PlanWarning[];
  headline: HeadlineFit;
  template_id: string;
  brand_id: string;
  safe_margin: number;
}

export interface Bootstrap {
  templates: TemplateSummary[];
  brands: BrandSummary[];
  presets: CanvasPreset[];
  fonts: FontFamilyInfo[];
  platforms: string[];
  ads: AdBanner[];
  photos: AssetRecord[];
  adAssets: AssetRecord[];
  defaults: {
    brandId: string;
    footerText: string;
    nepaliDate: NepaliDate;
  };
}

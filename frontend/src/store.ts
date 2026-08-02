import { create } from "zustand";
import { api, ApiError } from "./api/client";
import type {
  AdBanner,
  AssetRecord,
  Bootstrap,
  BrandSummary,
  CanvasPreset,
  DesignSpec,
  NepaliDate,
  RenderPlan,
  TemplateSummary,
} from "./api/types";

/** Debounce before asking the server for a new plan, in ms. */
const PLAN_DEBOUNCE = 130;

export const EMPTY_DESIGN: DesignSpec = {
  template_id: "editorial",
  brand_id: "kantipur-health",
  headline: "",
  category: "",
  date_text: "",
  footer_text: "विस्तृत कमेन्टमा",
  headline_scale: 1,
  logo_scale: 1,
  image_asset_id: null,
  image: {
    focal: { x: 0.5, y: 0.4 },
    brightness: 1,
    saturation: 1,
    grayscale: false,
    radius: null,
    scrim: null,
    scrim_strength: 1,
  },
  ad: {
    enabled: false,
    banner_id: null,
    position: null,
    auto_height: true,
    height: 128,
    sidebar_width: 180,
    show_label: true,
    label_text: "विज्ञापन",
  },
  theme: { accent: null, surface: null, ink: null, muted: null, hairline: null },
  size_preset: "fb-portrait",
};

type Toast = { id: number; message: string; tone: "info" | "error" | "good" };

interface StudioState {
  ready: boolean;
  bootError: string | null;

  templates: TemplateSummary[];
  brands: BrandSummary[];
  presets: CanvasPreset[];
  platforms: string[];
  photos: AssetRecord[];
  adAssets: AssetRecord[];
  ads: AdBanner[];
  today: NepaliDate | null;

  design: DesignSpec;
  plan: RenderPlan | null;
  planPending: boolean;
  planError: string | null;
  exporting: boolean;
  uploading: boolean;
  toasts: Toast[];

  boot: () => Promise<void>;
  setDesign: (patch: Partial<DesignSpec>) => void;
  setFocal: (focal: { x: number; y: number }) => void;
  setAd: (patch: Partial<DesignSpec["ad"]>) => void;
  setImage: (patch: Partial<DesignSpec["image"]>) => void;
  setTheme: (patch: Partial<DesignSpec["theme"]>) => void;
  resetAdvanced: () => void;
  resetDateToToday: () => void;

  uploadPhoto: (file: File) => Promise<void>;
  removePhoto: (id: string) => Promise<void>;
  uploadBanner: (file: File) => Promise<void>;
  selectBanner: (id: string | null) => void;
  pinBanner: (id: string, pinned: boolean) => Promise<void>;
  removeBanner: (id: string) => Promise<void>;
  clearBannerHistory: () => Promise<void>;

  exportPng: (scale: number) => Promise<void>;
  toast: (message: string, tone?: Toast["tone"]) => void;
  dismissToast: (id: number) => void;
}

let planTimer: ReturnType<typeof setTimeout> | undefined;
let planAbort: AbortController | undefined;
let planSequence = 0;
let toastSequence = 0;

export const useStudio = create<StudioState>((set, get) => {
  /** Fetch a plan for the current design, debounced and cancel-safe. */
  function schedulePlan(): void {
    if (planTimer) clearTimeout(planTimer);
    set({ planPending: true });
    planTimer = setTimeout(async () => {
      planAbort?.abort();
      const controller = new AbortController();
      planAbort = controller;
      const sequence = ++planSequence;

      try {
        const plan = await api.plan(get().design, controller.signal);
        // A slower earlier request must never overwrite a newer plan.
        if (sequence === planSequence) set({ plan, planPending: false, planError: null });
      } catch (error) {
        if (controller.signal.aborted) return;
        if (sequence === planSequence) {
          set({
            planPending: false,
            planError: error instanceof ApiError ? error.message : "Preview failed.",
          });
        }
      }
    }, PLAN_DEBOUNCE);
  }

  function fail(error: unknown, fallback: string) {
    get().toast(error instanceof ApiError ? error.message : fallback, "error");
  }

  return {
    ready: false,
    bootError: null,
    templates: [],
    brands: [],
    presets: [],
    platforms: [],
    photos: [],
    adAssets: [],
    ads: [],
    today: null,
    design: EMPTY_DESIGN,
    plan: null,
    planPending: false,
    planError: null,
    exporting: false,
    uploading: false,
    toasts: [],

    async boot() {
      try {
        const data: Bootstrap = await api.bootstrap();
        set({
          ready: true,
          bootError: null,
          templates: data.templates,
          brands: data.brands,
          presets: data.presets,
          platforms: data.platforms ?? [],
          ads: data.ads,
          photos: data.photos,
          adAssets: data.adAssets,
          today: data.defaults.nepaliDate,
          design: {
            ...get().design,
            template_id: data.templates[0]?.id ?? EMPTY_DESIGN.template_id,
            brand_id: data.defaults.brandId,
            footer_text: data.defaults.footerText,
            // Today's Bikram Sambat date, pre-filled so it never has to be typed.
            date_text: data.defaults.nepaliDate.formatted,
          },
        });
        schedulePlan();
      } catch (error) {
        set({
          bootError:
            error instanceof ApiError
              ? error.message
              : "Could not load the studio. Please try again.",
        });
      }
    },

    setDesign(patch) {
      set({ design: { ...get().design, ...patch } });
      schedulePlan();
    },

    setFocal(focal) {
      const design = get().design;
      set({ design: { ...design, image: { ...design.image, focal } } });
      schedulePlan();
    },

    setAd(patch) {
      const design = get().design;
      set({ design: { ...design, ad: { ...design.ad, ...patch } } });
      schedulePlan();
    },

    setImage(patch) {
      const design = get().design;
      set({ design: { ...design, image: { ...design.image, ...patch } } });
      schedulePlan();
    },

    setTheme(patch) {
      const design = get().design;
      set({ design: { ...design, theme: { ...design.theme, ...patch } } });
      schedulePlan();
    },

    /** Put every advanced control back to what the template decides. */
    resetAdvanced() {
      const design = get().design;
      set({
        design: {
          ...design,
          headline_scale: EMPTY_DESIGN.headline_scale,
          logo_scale: EMPTY_DESIGN.logo_scale,
          image: { ...EMPTY_DESIGN.image, focal: design.image.focal },
          theme: { ...EMPTY_DESIGN.theme },
        },
      });
      schedulePlan();
    },

    resetDateToToday() {
      const today = get().today;
      if (today) get().setDesign({ date_text: today.formatted });
    },

    async uploadPhoto(file) {
      set({ uploading: true });
      try {
        const record = await api.uploadAsset(file, "upload");
        set({ photos: [record, ...get().photos] });
        get().setDesign({ image_asset_id: record.id });
      } catch (error) {
        fail(error, "Could not add that photo.");
      } finally {
        set({ uploading: false });
      }
    },

    async removePhoto(id) {
      try {
        await api.deleteAsset(id);
        set({ photos: get().photos.filter((photo) => photo.id !== id) });
        if (get().design.image_asset_id === id) get().setDesign({ image_asset_id: null });
      } catch (error) {
        fail(error, "Could not remove that photo.");
      }
    },

    async uploadBanner(file) {
      set({ uploading: true });
      try {
        const record = await api.uploadAsset(file, "ad");
        const banner = await api.createAd({
          name: file.name.replace(/\.[^.]+$/, "").slice(0, 60) || "Banner",
          asset_id: record.id,
        });
        set({ adAssets: [record, ...get().adAssets], ads: [banner, ...get().ads] });
        get().setAd({ enabled: true, banner_id: banner.id });
      } catch (error) {
        fail(error, "Could not add that banner.");
      } finally {
        set({ uploading: false });
      }
    },

    selectBanner(id) {
      get().setAd(id ? { enabled: true, banner_id: id } : { enabled: false });
    },

    async pinBanner(id, pinned) {
      // Optimistic: pinning is instant and reorders the list.
      set({ ads: get().ads.map((b) => (b.id === id ? { ...b, pinned } : b)) });
      try {
        await api.updateAd(id, { pinned });
        set({ ads: await api.listAds() });
      } catch (error) {
        set({ ads: get().ads.map((b) => (b.id === id ? { ...b, pinned: !pinned } : b)) });
        fail(error, "Could not update that banner.");
      }
    },

    async removeBanner(id) {
      try {
        await api.deleteAd(id);
        set({ ads: get().ads.filter((banner) => banner.id !== id) });
        if (get().design.ad.banner_id === id) get().setAd({ banner_id: null, enabled: false });
      } catch (error) {
        fail(error, "Could not remove that banner.");
      }
    },

    async clearBannerHistory() {
      try {
        const result = await api.clearAdHistory();
        const remaining = await api.listAds();
        set({ ads: remaining });
        if (!remaining.some((b) => b.id === get().design.ad.banner_id)) {
          get().setAd({ banner_id: null, enabled: false });
        }
        get().toast(
          result.removed ? `Removed ${result.removed} banner(s)` : "Nothing to remove",
          "good",
        );
      } catch (error) {
        fail(error, "Could not clear the history.");
      }
    },

    async exportPng(scale) {
      set({ exporting: true });
      try {
        const { blob, filename } = await api.export(get().design, scale);
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = filename;
        anchor.click();
        // Revoke on the next tick so the download has taken the URL.
        setTimeout(() => URL.revokeObjectURL(url), 2000);
        get().toast("Saved to your downloads", "good");
      } catch (error) {
        fail(error, "Download failed.");
      } finally {
        set({ exporting: false });
      }
    },

    toast(message, tone = "info") {
      const id = ++toastSequence;
      set({ toasts: [...get().toasts, { id, message, tone }] });
      setTimeout(() => get().dismissToast(id), 4200);
    },

    dismissToast(id) {
      set({ toasts: get().toasts.filter((toast) => toast.id !== id) });
    },
  };
});

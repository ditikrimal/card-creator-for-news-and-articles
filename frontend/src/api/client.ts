import type {
  AdBanner,
  AdPosition,
  AssetKind,
  AssetRecord,
  Bootstrap,
  DesignSpec,
  RenderPlan,
} from "./types";

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError("Can't reach the server. Check your connection.", 0);
  }

  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") detail = body.detail;
      else if (Array.isArray(body?.detail)) detail = body.detail[0]?.msg ?? detail;
    } catch {
      /* the body was not JSON; the status line is the best we have */
    }
    throw new ApiError(detail, response.status);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function json(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

export const api = {
  bootstrap: () => request<Bootstrap>("/api/bootstrap"),

  plan: (design: DesignSpec, signal?: AbortSignal) =>
    request<RenderPlan>("/api/render/plan", { ...json("POST", { design }), signal }),

  /** Returns the PNG as a blob plus the filename the server chose. */
  async export(design: DesignSpec, scale: number): Promise<{ blob: Blob; filename: string }> {
    const response = await fetch("/api/render/export", json("POST", { design, scale }));
    if (!response.ok) {
      let detail = "Download failed.";
      try {
        detail = (await response.json())?.detail ?? detail;
      } catch {
        /* keep the generic message */
      }
      throw new ApiError(detail, response.status);
    }
    const disposition = response.headers.get("Content-Disposition") ?? "";
    const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "thumbnail.png";
    return { blob: await response.blob(), filename };
  },

  uploadAsset: (file: File, kind: AssetKind) => {
    const form = new FormData();
    form.append("file", file);
    form.append("kind", kind);
    return request<AssetRecord>("/api/assets", { method: "POST", body: form });
  },

  deleteAsset: (id: string) => request<void>(`/api/assets/${id}`, { method: "DELETE" }),

  listAds: () => request<AdBanner[]>("/api/ads"),

  createAd: (payload: {
    name: string;
    asset_id: string;
    advertiser?: string;
    default_position?: AdPosition;
  }) => request<AdBanner>("/api/ads", json("POST", payload)),

  updateAd: (id: string, payload: Partial<AdBanner>) =>
    request<AdBanner>(`/api/ads/${id}`, json("PATCH", payload)),

  deleteAd: (id: string) => request<void>(`/api/ads/${id}`, { method: "DELETE" }),

  clearAdHistory: () =>
    request<{ removed: number; remaining: number }>("/api/ads/clear-history", {
      method: "POST",
    }),
};

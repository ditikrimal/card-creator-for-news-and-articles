import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { useStudio } from "../store";

/**
 * Shows the real exported PNG, fetched from the server.
 *
 * The canvas preview and the download come from one layout, so they match --
 * but "trust me" is not a feature. This mode renders the actual file the
 * Download button produces, so the claim can be checked rather than believed.
 *
 * It fetches on demand and debounces, because a full Pillow render is far
 * heavier than a plan.
 */
export function ExportPreview() {
  const design = useStudio((state) => state.design);
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const previous = useRef<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const timer = setTimeout(async () => {
      try {
        const { blob } = await api.export(design, 1);
        if (cancelled) return;
        const next = URL.createObjectURL(blob);
        if (previous.current) URL.revokeObjectURL(previous.current);
        previous.current = next;
        setUrl(next);
        setError(null);
      } catch {
        if (!cancelled) setError("Could not render the file.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 450);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [design]);

  useEffect(
    () => () => {
      if (previous.current) URL.revokeObjectURL(previous.current);
    },
    [],
  );

  return (
    <div className="flex h-full flex-col items-center justify-center gap-3 p-4">
      <div className="relative flex min-h-0 flex-1 items-center justify-center">
        {url ? (
          <img
            src={url}
            alt="The exported PNG"
            className={`proof-shadow max-h-full w-auto rounded-[3px] transition-opacity duration-150 ${
              loading ? "opacity-60" : "opacity-100"
            }`}
          />
        ) : (
          <div className="text-[14px] text-white/60">
            {error ?? "Rendering the file…"}
          </div>
        )}
      </div>
      <p className="shrink-0 text-center text-[13px] text-white/55">
        {error
          ? error
          : loading
            ? "Rendering the PNG…"
            : "This is the actual PNG the Download button produces."}
      </p>
    </div>
  );
}

import { useEffect, useState } from "react";

/**
 * Subscribes to a CSS media query.
 *
 * Used to mount the preview exactly once. Hiding the desktop pane with
 * `display:none` on mobile would leave a second Konva stage mounted and
 * redrawing every keystroke -- wasted work on the device least able to spare
 * it, and duplicate controls in the DOM.
 */
export function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState(
    () => typeof window !== "undefined" && window.matchMedia(query).matches,
  );

  useEffect(() => {
    const list = window.matchMedia(query);
    const onChange = () => setMatches(list.matches);
    onChange();
    list.addEventListener("change", onChange);
    return () => list.removeEventListener("change", onChange);
  }, [query]);

  return matches;
}

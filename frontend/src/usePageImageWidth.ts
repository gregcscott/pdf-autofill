import { useEffect, useState, type RefObject } from "react";

/** A pixel width to ask the API for page images: about as wide as the container shows them, in steps so resizing
 * the window doesn't refetch constantly. */
export function usePageImageWidth(container: RefObject<HTMLElement | null>): number {
  const [width, setWidth] = useState(1000);

  useEffect(() => {
    const el = container.current;
    if (!el) return;
    const measure = () => {
      const wanted = el.clientWidth * (window.devicePixelRatio || 1);
      setWidth(Math.min(2400, Math.max(600, Math.ceil(wanted / 400) * 400)));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [container]);

  return width;
}

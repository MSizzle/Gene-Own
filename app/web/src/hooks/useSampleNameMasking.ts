import React from "react";

const KEY = "helixarchive.sample-names-revealed";

export function useSampleNameMasking() {
  const [revealed, setRevealed] = React.useState<boolean>(() => {
    try { return sessionStorage.getItem(KEY) === "1"; } catch { return false; }
  });

  const toggle = React.useCallback(() => {
    setRevealed((prev) => {
      const next = !prev;
      try { sessionStorage.setItem(KEY, next ? "1" : "0"); } catch { /* private mode */ }
      return next;
    });
  }, []);

  const displayName = React.useCallback(
    (real: string, idx: number) => (revealed ? real : `Sample ${idx + 1}`),
    [revealed]
  );

  return { isMasked: !revealed, toggle, displayName };
}

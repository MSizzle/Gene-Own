import { describe, it, expect, beforeEach, vi } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useSampleNameMasking } from "./useSampleNameMasking";

describe("useSampleNameMasking", () => {
  beforeEach(() => {
    sessionStorage.clear();
  });

  it("starts masked when sessionStorage is empty", () => {
    const { result } = renderHook(() => useSampleNameMasking());
    expect(result.current.isMasked).toBe(true);
  });

  it("displayName returns 'Sample N' when masked", () => {
    const { result } = renderHook(() => useSampleNameMasking());
    expect(result.current.displayName("BRCA-Subject-7", 0)).toBe("Sample 1");
    expect(result.current.displayName("BRCA-Subject-7", 4)).toBe("Sample 5");
  });

  it("displayName returns real name when revealed", () => {
    const { result } = renderHook(() => useSampleNameMasking());
    act(() => result.current.toggle());
    expect(result.current.isMasked).toBe(false);
    expect(result.current.displayName("BRCA-Subject-7", 0)).toBe("BRCA-Subject-7");
  });

  it("toggle persists to sessionStorage", () => {
    const { result } = renderHook(() => useSampleNameMasking());
    act(() => result.current.toggle());
    expect(sessionStorage.getItem("helixarchive.sample-names-revealed")).toBe("1");
    act(() => result.current.toggle());
    expect(sessionStorage.getItem("helixarchive.sample-names-revealed")).toBe("0");
  });

  it("starts revealed when sessionStorage has '1'", () => {
    sessionStorage.setItem("helixarchive.sample-names-revealed", "1");
    const { result } = renderHook(() => useSampleNameMasking());
    expect(result.current.isMasked).toBe(false);
  });

  it("degrades silently when sessionStorage.setItem throws (private mode)", () => {
    const original = Storage.prototype.setItem;
    Storage.prototype.setItem = vi.fn(() => { throw new Error("QuotaExceededError"); });
    try {
      const { result } = renderHook(() => useSampleNameMasking());
      // Must not throw
      expect(() => act(() => result.current.toggle())).not.toThrow();
      // State still toggles even though persistence failed
      expect(result.current.isMasked).toBe(false);
    } finally {
      Storage.prototype.setItem = original;
    }
  });
});

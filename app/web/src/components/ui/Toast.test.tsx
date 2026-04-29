import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Toast } from "./Toast";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("Toast", () => {
  it("renders what_went_wrong and next_steps copy", () => {
    render(
      <Toast
        what_went_wrong="Upload failed"
        next_steps="Lost connection — retrying automatically."
        onDismiss={vi.fn()}
      />
    );
    expect(screen.getByText("Upload failed")).toBeTruthy();
    expect(screen.getByText("Lost connection — retrying automatically.")).toBeTruthy();
  });

  it("has role=status and aria-live=polite for screen readers", () => {
    render(
      <Toast what_went_wrong="X" next_steps="Y" onDismiss={vi.fn()} />
    );
    const region = screen.getByRole("status");
    expect(region.getAttribute("aria-live")).toBe("polite");
  });

  it("never renders an Error: prefix or stack-trace string", () => {
    render(
      <Toast
        what_went_wrong="Upload failed"
        next_steps="Re-upload to retry."
        onDismiss={vi.fn()}
      />
    );
    const html = document.body.innerHTML;
    expect(html).not.toMatch(/Error:/);
    expect(html).not.toMatch(/at .*\(.*:\d+:\d+\)/); // no stack frame format
  });

  it("dismiss button calls onDismiss", async () => {
    const onDismiss = vi.fn();
    const user = userEvent.setup();
    render(<Toast what_went_wrong="X" next_steps="Y" onDismiss={onDismiss} />);
    const btn = screen.getByRole("button", { name: /dismiss/i });
    await user.click(btn);
    expect(onDismiss).toHaveBeenCalled();
  });

  it("auto-dismisses after 8 seconds", () => {
    vi.useFakeTimers();
    const onDismiss = vi.fn();
    render(<Toast what_went_wrong="X" next_steps="Y" onDismiss={onDismiss} />);
    expect(onDismiss).not.toHaveBeenCalled();
    vi.advanceTimersByTime(8000);
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });

  it("clears the auto-dismiss timer on unmount", () => {
    vi.useFakeTimers();
    const onDismiss = vi.fn();
    const { unmount } = render(<Toast what_went_wrong="X" next_steps="Y" onDismiss={onDismiss} />);
    unmount();
    vi.advanceTimersByTime(8000);
    expect(onDismiss).not.toHaveBeenCalled();
  });
});

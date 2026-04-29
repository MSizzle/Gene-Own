import * as React from "react";
import { X } from "lucide-react";
import { cn } from "../../lib/utils";

type ToastProps = {
  what_went_wrong: string;
  next_steps: string;
  onDismiss: () => void;
};

export function Toast({ what_went_wrong, next_steps, onDismiss }: ToastProps) {
  React.useEffect(() => {
    const timer = window.setTimeout(onDismiss, 8000);
    return () => window.clearTimeout(timer);
  }, [onDismiss]);

  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "animate-in fade-in slide-in-from-top-2 duration-200",
        "fixed top-4 right-4 z-[1100] max-w-sm rounded-md border border-amber-200 bg-amber-50 p-4 shadow-md"
      )}
    >
      <p className="text-sm font-medium text-amber-900">{what_went_wrong}</p>
      <p className="mt-1 text-xs text-amber-800">{next_steps}</p>
      <button
        onClick={onDismiss}
        aria-label="Dismiss"
        className="absolute right-2 top-2 opacity-60 hover:opacity-100"
      >
        <X className="h-4 w-4" aria-hidden />
      </button>
    </div>
  );
}

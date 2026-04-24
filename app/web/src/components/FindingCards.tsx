import React from "react";
import { Sparkles } from "lucide-react";
import { Button } from "./ui/button";
import type { Variant, ExplainResponse } from "../types/api";

export function FindingCards({
  variants,
  explanations,
  onExplain
}: {
  variants: Variant[];
  explanations: Record<string, ExplainResponse | string>;
  onExplain: (variantId: string) => void;
}) {
  return (
    <section className="rounded-lg border border-border bg-white p-5">
      <div className="mb-4">
        <h2 className="text-lg font-semibold">Finding Cards</h2>
        <p className="text-sm text-muted-foreground">Deterministic fields first, local explanation second.</p>
      </div>
      <div className="space-y-3">
        {variants.map((variant) => (
          <article key={variant.variant_id} className="rounded-md border border-border p-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 className="font-semibold">{variant.gene || variant.record_id || `${variant.chrom}:${variant.pos}`}</h3>
                <p className="text-sm text-muted-foreground">
                  chr{variant.chrom}:{variant.pos} {variant.ref} to {variant.alt}
                </p>
              </div>
              <span className={`rounded-sm px-2 py-1 text-xs font-medium ${variant.is_high_impact ? "bg-red-100 text-red-800" : "bg-teal-100 text-teal-800"}`}>
                {variant.is_high_impact ? "High impact" : "Observed"}
              </span>
            </div>
            <dl className="mt-3 grid grid-cols-3 gap-2 text-sm">
              <div><dt className="text-muted-foreground">QUAL</dt><dd>{variant.qual ?? "n/a"}</dd></div>
              <div><dt className="text-muted-foreground">Filter</dt><dd>{variant.filter || "n/a"}</dd></div>
              <div><dt className="text-muted-foreground">Impact</dt><dd>{variant.impact || "n/a"}</dd></div>
            </dl>
            <Button className="mt-3" variant="secondary" size="sm" onClick={() => onExplain(variant.variant_id)}>
              <Sparkles className="h-4 w-4" aria-hidden />
              Explain Locally
            </Button>
            {(() => {
              const entry = explanations[variant.variant_id];
              if (!entry) return null;
              if (typeof entry === "string") {
                return (
                  <p className="mt-3 rounded-md bg-slate-50 p-3 text-sm leading-6 text-slate-700">{entry}</p>
                );
              }
              if (entry.refusal && entry.fallback) {
                return (
                  <div className="mt-3 rounded-md bg-slate-100 p-3 text-sm text-slate-700">
                    <p className="font-medium">Model declined — here's the raw variant record.</p>
                    <dl className="mt-2 grid grid-cols-2 gap-2 text-xs">
                      <div><dt className="text-muted-foreground">Position</dt><dd>chr{entry.fallback.variant.chrom}:{entry.fallback.variant.pos}</dd></div>
                      <div><dt className="text-muted-foreground">Change</dt><dd>{entry.fallback.variant.ref} to {entry.fallback.variant.alt}</dd></div>
                      <div><dt className="text-muted-foreground">Gene</dt><dd>{entry.fallback.variant.gene ?? "n/a"}</dd></div>
                      <div><dt className="text-muted-foreground">Consequence</dt><dd>{entry.fallback.variant.consequence ?? "n/a"}</dd></div>
                      <div><dt className="text-muted-foreground">QUAL</dt><dd>{entry.fallback.variant.qual ?? "n/a"}</dd></div>
                      <div><dt className="text-muted-foreground">Filter</dt><dd>{entry.fallback.variant.filter ?? "n/a"}</dd></div>
                    </dl>
                    <details className="mt-3 opacity-70">
                      <summary className="cursor-pointer text-xs">Show model output</summary>
                      <p className="mt-2 text-xs leading-6">{entry.explanation}</p>
                    </details>
                  </div>
                );
              }
              if (entry.warnings.length > 0) {
                return (
                  <>
                    <div className="mt-3 rounded-md border-l-4 border-amber-500 bg-amber-50 p-3 text-sm text-amber-900">
                      <strong>Advisory:</strong> This explanation contains language that may imply medical framing ({entry.warnings.map(w => w.verb).join(", ")}). HelixArchive provides research/educational information only, never clinical advice.
                    </div>
                    <p className="mt-2 rounded-md bg-slate-50 p-3 text-sm leading-6 text-slate-700">{entry.explanation}</p>
                  </>
                );
              }
              return (
                <p className="mt-3 rounded-md bg-slate-50 p-3 text-sm leading-6 text-slate-700">{entry.explanation}</p>
              );
            })()}
          </article>
        ))}
        {!variants.length && <p className="rounded-md border border-dashed border-border p-6 text-sm text-muted-foreground">Upload a VCF to see finding cards.</p>}
      </div>
    </section>
  );
}

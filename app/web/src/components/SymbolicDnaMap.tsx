import React from "react";
import type { DensityBin } from "../types/api";

export function SymbolicDnaMap({
  density,
  focusedChrom,
  onFocusedChromChange,
}: {
  density: DensityBin[];
  focusedChrom: string | null;
  onFocusedChromChange: (chrom: string | null) => void;
}) {
  const maxCount = Math.max(...density.map((item) => item.count), 1);
  const chromosomes = Array.from(new Set(density.map((item) => item.chrom))).slice(0, 18);
  const lanes = chromosomes.length ? chromosomes : ["1", "2", "3", "4", "5", "6", "7", "8"];

  return (
    <section className="rounded-lg border border-border bg-white p-5">
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Symbolic DNA Map</h2>
          <p className="text-sm text-muted-foreground">Variant density by chromosome and megabase bin.</p>
        </div>
        <span className="rounded-sm bg-amber-100 px-2 py-1 text-xs font-medium text-amber-900">Non-literal visualization</span>
      </div>
      <svg viewBox="0 0 920 420" className="h-[420px] w-full rounded-md border border-slate-200 bg-slate-50" role="img" aria-label="Symbolic chromosome density map">
        {lanes.map((chrom, index) => {
          const y = 26 + index * 22;
          const bins = density.filter((item) => item.chrom === chrom).slice(0, 22);
          const isActive = focusedChrom === chrom;
          return (
            <g key={chrom}>
              <text x="18" y={y + 4} className="fill-slate-600 text-[11px]">
                chr{chrom}
              </text>
              <line
                x1="70" x2="880" y1={y} y2={y}
                stroke={isActive ? "#0f766e" : "#cbd5e1"}
                strokeWidth="8"
                strokeLinecap="round"
                style={{ cursor: "pointer" }}
                tabIndex={0}
                onClick={() => onFocusedChromChange(chrom)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") onFocusedChromChange(chrom); }}
              />
              {bins.map((bin, binIndex) => {
                const x = 80 + ((bin.megabase_bin % 120) / 120) * 780;
                const radius = 4 + (bin.count / maxCount) * 12;
                const color = bin.count === maxCount ? "#dc2626" : bin.count > maxCount * 0.5 ? "#ea580c" : "#0f766e";
                return (
                  <circle
                    key={`${chrom}-${binIndex}`}
                    cx={x} cy={y} r={radius}
                    fill={color}
                    opacity="0.78"
                    style={{ cursor: "pointer" }}
                    tabIndex={0}
                    onClick={() => onFocusedChromChange(chrom)}
                    onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") onFocusedChromChange(chrom); }}
                  />
                );
              })}
            </g>
          );
        })}
        {!density.length && (
          <text x="460" y="210" textAnchor="middle" className="fill-slate-500 text-[16px]">
            Upload a VCF to populate local density bins.
          </text>
        )}
      </svg>
    </section>
  );
}

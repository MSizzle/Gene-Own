import React from "react";
import ReactDOM from "react-dom/client";
import { Activity, AlertTriangle, Database, Dna, FileUp, RefreshCw, Sparkles } from "lucide-react";
import { Button } from "./components/ui/button";
import type { DensityBin, Diagnostics, ExplainResponse, UploadStatus, Variant } from "./types/api";
import { useUploadProgress } from "./hooks/useUploadProgress";
import "./styles.css";

const DISCLAIMER = "For Research and Educational Use Only. Not for Clinical or Diagnostic Use.";

function App() {
  const [tab, setTab] = React.useState<"overview" | "diagnostics">("overview");
  const [uploads, setUploads] = React.useState<UploadStatus[]>([]);
  const [variants, setVariants] = React.useState<Variant[]>([]);
  const [density, setDensity] = React.useState<DensityBin[]>([]);
  const [diagnostics, setDiagnostics] = React.useState<Diagnostics | null>(null);
  const [selectedUpload, setSelectedUpload] = React.useState<string | undefined>();
  const [uploading, setUploading] = React.useState(false);
  const [explanations, setExplanations] = React.useState<Record<string, ExplainResponse | string>>({});
  const [focusedChrom, setFocusedChrom] = React.useState<string | null>(null);

  const refresh = React.useCallback(async () => {
    const ctl = new AbortController();
    const uploadParams = selectedUpload ? `?upload_id=${selectedUpload}` : "";
    const opts = { signal: ctl.signal };

    const results = await Promise.allSettled([
      fetch("/api/uploads", opts).then((r) => {
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      }),
      fetch(
        `/api/variants${uploadParams}${uploadParams ? "&" : "?"}high_impact_only=false&limit=80`,
        opts
      ).then((r) => {
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      }),
      fetch(`/api/density${uploadParams}`, opts).then((r) => {
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      }),
      fetch("/api/diagnostics", opts).then((r) => {
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      }),
    ]);

    // Per D-15: only update state if the fetch succeeded.
    // Rejected entries keep prior state — no empty-list flash on transient failures.
    if (results[0].status === "fulfilled") setUploads(results[0].value.uploads ?? []);
    if (results[1].status === "fulfilled") setVariants(results[1].value.variants ?? []);
    if (results[2].status === "fulfilled") setDensity(results[2].value.density ?? []);
    if (results[3].status === "fulfilled") setDiagnostics(results[3].value);

    // Return the abort function so the useEffect can cancel in-flight requests on cleanup.
    return () => ctl.abort();
  }, [selectedUpload]);

  React.useEffect(() => {
    let cleanup = () => {};
    const run = async () => {
      cleanup = (await refresh()) ?? (() => {});
    };
    run();
    const timer = window.setInterval(() => {
      cleanup();
      run();
    }, 3000);
    return () => {
      cleanup();
      window.clearInterval(timer);
    };
  }, [refresh]);

  async function uploadFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploading(true);
    const formData = new FormData();
    formData.append("file", file);
    try {
      const response = await fetch("/api/uploads", { method: "POST", body: formData });
      if (!response.ok) throw new Error(await response.text());
      const result = await response.json();
      setSelectedUpload(result.upload_id);
      await refresh();
    } finally {
      setUploading(false);
      event.target.value = "";
    }
  }

  async function explainVariant(variantId: string) {
    setExplanations((current) => ({ ...current, [variantId]: "Generating local summary..." }));
    const response = await fetch(`/api/variants/${variantId}/explain`, { method: "POST" });
    const result = await response.json();
    setExplanations((current) => ({
      ...current,
      [variantId]: response.ok ? (result as ExplainResponse) : (result.detail ?? "Unable to generate explanation.")
    }));
  }

  const activeUpload = uploads.find((upload) => upload.upload_id === selectedUpload) ?? uploads[0];
  const highImpact = variants.filter((variant) => variant.is_high_impact);

  return (
    <main className="min-h-screen bg-background text-foreground">
      <header className="border-b border-border bg-white">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-5 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="flex items-center gap-3">
              <Dna className="h-7 w-7 text-primary" aria-hidden />
              <h1 className="text-2xl font-semibold tracking-normal">HelixArchive</h1>
            </div>
            <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
              Local-first VCF research dashboard with deterministic parsing before AI explanation.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex h-10 cursor-pointer items-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:bg-primary/90">
              <FileUp className="h-4 w-4" aria-hidden />
              {uploading ? "Uploading" : "Upload VCF"}
              <input className="sr-only" type="file" accept=".vcf,.vcf.gz" onChange={uploadFile} />
            </label>
            <Button variant="secondary" onClick={refresh}>
              <RefreshCw className="h-4 w-4" aria-hidden />
              Refresh
            </Button>
          </div>
        </div>
      </header>

      <section className="mx-auto max-w-7xl px-4 py-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-md border border-border bg-white p-1">
            <button className={`tab-button ${tab === "overview" ? "active" : ""}`} onClick={() => setTab("overview")}>
              Overview
            </button>
            <button className={`tab-button ${tab === "diagnostics" ? "active" : ""}`} onClick={() => setTab("diagnostics")}>
              Diagnostics
            </button>
          </div>
          <select
            className="h-10 rounded-md border border-border bg-white px-3 text-sm"
            value={selectedUpload ?? ""}
            onChange={(event) => setSelectedUpload(event.target.value || undefined)}
          >
            <option value="">All uploads</option>
            {uploads.map((upload) => (
              <option key={upload.upload_id} value={upload.upload_id}>
                {upload.filename}
              </option>
            ))}
          </select>
        </div>

        {tab === "overview" ? (
          <Overview
            activeUpload={activeUpload}
            density={density}
            diagnostics={diagnostics}
            highImpact={highImpact}
            variants={variants}
            explanations={explanations}
            onExplain={explainVariant}
            selectedUpload={selectedUpload}
            focusedChrom={focusedChrom}
            onFocusedChromChange={setFocusedChrom}
          />
        ) : (
          <DiagnosticsView diagnostics={diagnostics} uploads={uploads} />
        )}
      </section>

      <footer className="sticky bottom-0 border-t border-border bg-white/95 px-4 py-3 text-center text-xs font-medium text-amber-800 backdrop-blur">
        {DISCLAIMER}
      </footer>
    </main>
  );
}

function Overview({
  activeUpload,
  density,
  diagnostics,
  highImpact,
  variants,
  explanations,
  onExplain,
  selectedUpload,
  focusedChrom,
  onFocusedChromChange,
}: {
  activeUpload?: UploadStatus;
  density: DensityBin[];
  diagnostics: Diagnostics | null;
  highImpact: Variant[];
  variants: Variant[];
  explanations: Record<string, ExplainResponse | string>;
  onExplain: (variantId: string) => void;
  selectedUpload?: string;
  focusedChrom: string | null;
  onFocusedChromChange: (chrom: string | null) => void;
}) {
  const displayed = focusedChrom
    ? (highImpact.length ? highImpact : variants).filter((v) => v.chrom === focusedChrom)
    : (highImpact.length ? highImpact : variants.slice(0, 8));

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1.25fr)_minmax(360px,0.75fr)]">
      <div className="space-y-5">
        <StatsStrip activeUpload={activeUpload} diagnostics={diagnostics} variants={variants} highImpact={highImpact} selectedUpload={selectedUpload} />
        <SymbolicDnaMap density={density} focusedChrom={focusedChrom} onFocusedChromChange={onFocusedChromChange} />
      </div>
      <div className="space-y-3">
        {focusedChrom && (
          <div className="mb-3 inline-block rounded-sm border-l-4 border-amber-500 bg-amber-50 px-3 py-2 text-sm font-medium text-amber-900">
            Showing chr{focusedChrom}{" "}
            <button
              onClick={() => onFocusedChromChange(null)}
              aria-label="Clear chromosome filter"
              className="ml-2 cursor-pointer hover:opacity-70"
            >
              ×
            </button>
          </div>
        )}
        <FindingCards variants={displayed} explanations={explanations} onExplain={onExplain} />
      </div>
    </div>
  );
}

function StatsStrip({
  activeUpload,
  diagnostics,
  variants,
  highImpact,
  selectedUpload,
}: {
  activeUpload?: UploadStatus;
  diagnostics: Diagnostics | null;
  variants: Variant[];
  highImpact: Variant[];
  selectedUpload?: string;
}) {
  const liveProgress = useUploadProgress(selectedUpload);

  const processed = liveProgress?.processed ?? activeUpload?.processed_variants ?? 0;
  const total = liveProgress?.total ?? activeUpload?.total_variants ?? null;
  const progressTotal = total || processed || 1;
  const progressPct = Math.min(100, (processed / progressTotal) * 100);

  return (
    <div className="grid gap-3 md:grid-cols-4">
      <Metric icon={<Activity />} label="Processing" value={activeUpload?.status ?? "idle"} detail={activeUpload?.filename ?? "No VCF loaded"} />
      <Metric icon={<Database />} label="Stored variants" value={diagnostics?.storage.variant_count ?? variants.length} detail={`${highImpact.length} high-impact in view`} />
      <Metric icon={<Sparkles />} label="Local AI" value={diagnostics?.ollama.ok ? "connected" : "offline"} detail={diagnostics?.ollama.default_model ?? "llama3"} />
      <div className="metric">
        <div className="metric-label">Worker progress</div>
        <div
          role="progressbar"
          aria-valuenow={processed}
          aria-valuemin={0}
          aria-valuemax={progressTotal}
          aria-label={`Upload progress: ${processed} variants processed`}
          className="mt-2 h-3 overflow-hidden rounded-sm bg-slate-200"
        >
          <div
            className="h-full bg-emerald-600 transition-all"
            style={{ width: `${progressPct}%` }}
          />
        </div>
        <p className="mt-2 text-xs text-muted-foreground">{processed} variants processed</p>
      </div>
    </div>
  );
}

function Metric({ icon, label, value, detail }: { icon: React.ReactNode; label: string; value: React.ReactNode; detail: string }) {
  return (
    <div className="metric">
      <div className="flex items-center justify-between">
        <div className="metric-label">{label}</div>
        <span className="text-primary [&>svg]:h-4 [&>svg]:w-4">{icon}</span>
      </div>
      <div className="mt-2 text-xl font-semibold capitalize">{value}</div>
      <p className="mt-1 truncate text-xs text-muted-foreground">{detail}</p>
    </div>
  );
}

function SymbolicDnaMap({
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

function FindingCards({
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

function DiagnosticsView({ diagnostics, uploads }: { diagnostics: Diagnostics | null; uploads: UploadStatus[] }) {
  if (!diagnostics) {
    return <p className="rounded-md border border-border bg-white p-5">Loading diagnostics...</p>;
  }

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <section className="rounded-lg border border-border bg-white p-5">
        <h2 className="text-lg font-semibold">Ollama Connection</h2>
        <p className="mt-2 text-sm text-muted-foreground">{diagnostics.ollama.base_url}</p>
        <div className={`mt-4 rounded-md p-4 text-sm ${diagnostics.ollama.ok ? "bg-emerald-50 text-emerald-900" : "bg-amber-50 text-amber-900"}`}>
          {diagnostics.ollama.ok ? `Connected. Models: ${diagnostics.ollama.models?.join(", ") || "none listed"}` : diagnostics.ollama.error}
        </div>
      </section>
      <section className="rounded-lg border border-border bg-white p-5">
        <h2 className="text-lg font-semibold">DuckDB Storage</h2>
        <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
          <div><dt className="text-muted-foreground">Database size</dt><dd className="font-semibold">{diagnostics.storage.database_size_mb} MB</dd></div>
          <div><dt className="text-muted-foreground">Uploads</dt><dd className="font-semibold">{diagnostics.storage.upload_count}</dd></div>
          <div><dt className="text-muted-foreground">Variants</dt><dd className="font-semibold">{diagnostics.storage.variant_count}</dd></div>
          <div><dt className="text-muted-foreground">High impact</dt><dd className="font-semibold">{diagnostics.storage.high_impact_count}</dd></div>
        </dl>
        <p className="mt-4 break-all text-xs text-muted-foreground">{diagnostics.storage.database_path}</p>
      </section>
      <section className="rounded-lg border border-border bg-white p-5">
        <h2 className="text-lg font-semibold">VCF Processing Progress</h2>
        <div className="mt-4 space-y-3">
          {uploads.map((upload) => (
            <div key={upload.upload_id}>
              <div className="mb-1 flex justify-between gap-3 text-sm">
                <span className="truncate font-medium">{upload.filename}</span>
                <span className="capitalize text-muted-foreground">{upload.status}</span>
              </div>
              <div className="h-2 overflow-hidden rounded-sm bg-slate-200">
                <div className="h-full bg-primary" style={{ width: `${Math.min(100, (upload.processed_variants / Math.max(upload.total_variants || upload.processed_variants || 1, 1)) * 100)}%` }} />
              </div>
            </div>
          ))}
          {!uploads.length && <p className="text-sm text-muted-foreground">No uploads have been processed yet.</p>}
        </div>
      </section>
      <section className="rounded-lg border border-border bg-white p-5">
        <h2 className="flex items-center gap-2 text-lg font-semibold"><AlertTriangle className="h-5 w-5 text-amber-700" aria-hidden /> Error Logs</h2>
        <div className="mt-4 space-y-3">
          {diagnostics.errors.map((error) => (
            <div key={error.upload_id} className="rounded-md border border-amber-200 bg-amber-50 p-4 text-sm">
              <div className="font-semibold">{error.filename}</div>
              <p className="mt-2"><span className="font-medium">What went wrong:</span> {error.what_went_wrong}</p>
              <p className="mt-1"><span className="font-medium">Next steps:</span> {error.next_steps}</p>
            </div>
          ))}
          {!diagnostics.errors.length && <p className="text-sm text-muted-foreground">No processing errors recorded.</p>}
        </div>
      </section>
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);

export type UploadStatus = {
  upload_id: string;
  filename: string;
  status: "queued" | "processing" | "completed" | "failed" | "corrupted";
  total_variants: number;
  processed_variants: number;
  high_impact_variants: number;
  error_message?: string | null;
  next_steps?: string | null;
  // D-11: per-upload parser counters (Phase 6 INGEST-11). Column default '{}'
  // makes this non-null on the wire (RESEARCH Open Question 3); optional in TS
  // because older API responses pre-Plan 06-01 may not include the field.
  diagnostics?: Record<string, number>;
  created_at: string;
  completed_at?: string | null;
};

export type UploadEvent = {
  upload_id: string;
  status: "queued" | "processing" | "completed" | "failed" | "corrupted";
  processed: number;
  total: number | null;
  high_impact: number;
  ts: string;
};

export type UploadProgress = {
  status: UploadEvent["status"];
  processed: number;
  total: number | null;
  high_impact: number;
};

export type Variant = {
  variant_id: string;
  upload_id: string;
  chrom: string;
  pos: number;
  record_id?: string | null;
  ref: string;
  alt: string;
  qual?: number | null;
  filter?: string | null;
  gene?: string | null;
  impact?: string | null;
  is_high_impact: boolean;
  // D-11: structured nested fields stored under reserved underscore-prefixed
  // keys (Phase 5.1 _format/_samples + Phase 6 _alt_class/_alt_span).
  info_json?: {
    _alt_class?: string;
    _alt_span?: number;
    _samples?: Record<string, string>[];
    _format?: string;
    [key: string]: unknown;
  } | null;
};

export type DensityBin = {
  chrom: string;
  megabase_bin: number;
  count: number;
};

export type Diagnostics = {
  ollama: {
    ok: boolean;
    base_url: string;
    default_model: string;
    models?: string[];
    error?: string;
  };
  storage: {
    database_path: string;
    database_size_mb: number;
    upload_count: number;
    variant_count: number;
    high_impact_count: number;
  };
  uploads: UploadStatus[];
  errors: {
    upload_id: string;
    filename: string;
    what_went_wrong?: string | null;
    next_steps: string;
  }[];
};

// D-11 / PLAT-05: /api/health response shape (6 fields per Phase 5.1).
export type Health = {
  ok: boolean;
  disclaimer: string;
  version: string;
  git_sha: string;
  started_at: string;
  build_id: string;
};

export type ExplainResponse = {
  explanation: string;
  disclaimer: string;
  warnings: Array<{
    verb: string;
    offset: number;
    context: string;
  }>;
  refusal: boolean;
  fallback: {
    message: string;
    variant: {
      chrom: string;
      pos: number;
      ref: string;
      alt: string;
      gene: string | null;
      consequence: string | null;
      qual: number | null;
      filter: string | null;
      impact_flags: string[];
    };
  } | null;
};

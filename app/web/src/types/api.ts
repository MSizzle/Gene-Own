export type UploadStatus = {
  upload_id: string;
  filename: string;
  status: "queued" | "processing" | "completed" | "failed" | "corrupted";
  total_variants: number;
  processed_variants: number;
  high_impact_variants: number;
  error_message?: string | null;
  next_steps?: string | null;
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
  info_json?: unknown;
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

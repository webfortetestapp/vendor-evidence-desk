// Shapes returned by the FastAPI backend (backend/evidence_desk/api.py).

export type Citation = {
  id: number;
  doc: string;
  quote: string;
  doc_id?: string;
  vendor?: string;
  doc_type?: string;
  source_url?: string;
  captured?: string;
  days_old?: number | null;
  stale?: boolean;
};

export type Segment = {
  text: string;
  citations: number[];
  unverified: boolean;
};

export type AskResult = {
  answer: string;
  segments: Segment[];
  citations: Citation[];
  unverified: string[];
  warnings: string[];
  retrieved: string[];
  no_evidence: boolean;
  /** True when no AI model is connected: the answer is cited quotes only. */
  demo?: boolean;
  usage?: {
    input_tokens: number;
    output_tokens: number;
    latency_s: number;
    model: string;
  };
};

export type VendorPage = {
  doc_id: string;
  doc_type: string;
  title: string;
  source_url: string;
  captured: string;
  days_old: number | null;
  sentences: string[];
};

export type Vendor = {
  vendor: string;
  pages: VendorPage[];
};

export type PageChange = {
  ts: string;
  doc_id: string;
  vendor: string;
  doc_type: string;
  source_url: string;
  captured: string;
  added: string[];
  removed: string[];
};

export type SessionUser = {
  email: string;
  name: string;
  team: string;
  team_name: string;
  team_focus: string;
};

export type DemoAccount = SessionUser & { password: string };

export type CaptureResult = {
  doc_id: string;
  vendor: string;
  doc_type: string;
  source_url: string;
  captured: string;
  sentences: number;
  first_capture: boolean;
  changed: boolean;
  added: string[];
  removed: string[];
};

export type RecheckAllResult = {
  checked: number;
  changed: CaptureResult[];
  failed: { vendor: string; doc_type: string; url: string; error: string }[];
};

export type CapturePolicy = {
  mode: "any" | "only";
  hosts: string[];
  doc_types: string[];
  ephemeral: boolean;
  examples: string[];
};

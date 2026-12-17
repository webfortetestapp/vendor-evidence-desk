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

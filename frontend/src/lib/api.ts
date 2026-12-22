import { authFetch } from "./auth";

export interface SourceItem {
  id: number;
  name: string;
  title?: string;
  source_type: string;
  origin?: string;
  status: string;
  latest_version?: number;
  document_count?: number;
  record_count?: number;
  chunk_count?: number;
  created_at?: string;
  [key: string]: any;
}

export interface IndexUnindexedResult {
  indexed_count: number;
  /** Absent on backends that predate the field; derive from errors.length. */
  failed_count?: number;
  already_indexed_count?: number;
  indexed_sources: { source_id: number; name: string; chunks_count: number; status: string }[];
  errors: { source_id: number; name: string; error: string }[];
}

export type QualityReport = any;

export interface CleaningProposal {
  id: number;
  source_id?: number;
  column_name?: string;
  action: string;
  severity: string;
  status: string;
  reason?: string;
  affected_rows?: number;
  [key: string]: any;
}

export interface DocumentItem {
  id: number;
  source_id?: number;
  title?: string;
  url?: string;
  status: string;
  published_at?: string;
  content?: string;
  char_count?: number;
  [key: string]: any;
}

export interface IndexRunItem {
  id: number;
  source_id?: number;
  source_name?: string;
  version_no?: number;
  status: string;
  strategy?: string;
  chunk_size?: number;
  chunk_overlap?: number;
  chunk_count?: number;
  created_at?: string;
  [key: string]: any;
}

export interface ChunkItem {
  id: number;
  index_run_id?: number;
  document_id?: number;
  chunk_index?: number;
  content: string;
  token_count?: number;
  metadata?: Record<string, any>;
  [key: string]: any;
}

export interface RecordItem {
  id: number;
  source_id?: number;
  row_index?: number;
  row_key?: string;
  status: string;
  data?: Record<string, any>;
  [key: string]: any;
}

export type CompareRetrievalResult = any;
export type KBProfile = any;
export type RecommendationItem = any;

export interface PipelineConfigItem {
  id: number;
  name?: string;
  kind?: string;
  config?: Record<string, any>;
  created_at?: string;
  [key: string]: any;
}

export type ConfigComparison = any;

export interface EvalSuiteItem {
  id: number;
  name: string;
  description?: string;
  suite_hash?: string;
  item_count?: number;
  reviewed_count?: number;
  created_at?: string;
  [key: string]: any;
}

export interface EvalItemModel {
  id: number;
  suite_id?: number;
  question: string;
  query_type?: string;
  expected_answerable?: boolean;
  expected_facts?: string[];
  expected_evidence?: any[];
  reviewed: boolean;
  split?: string;
  [key: string]: any;
}

export interface EvalSuiteDetail extends EvalSuiteItem {
  items: EvalItemModel[];
  [key: string]: any;
}

export interface EvalRunItem {
  id: number;
  suite_id?: number;
  status: string;
  strategy?: string;
  retrieval_only?: boolean;
  pipeline_config_id?: number;
  created_at?: string;
  metrics?: Record<string, any>;
  [key: string]: any;
}

export type RunReport = any;
export type CompareRunsResult = any;
export type LintReport = any;

export interface TextUnitItem {
  id?: number;
  text: string;
  [key: string]: any;
}

export type DoctorFindingItem = any;
export type DoctorReportItem = any;

async function requestJson<T = any>(
  url: string,
  init: RequestInit = {}
): Promise<T> {
  const res = await authFetch(url, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || err.message || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json();
}

async function requestText(
  url: string,
  init: RequestInit = {}
): Promise<string> {
  const res = await authFetch(url, init);
  if (!res.ok) {
    throw new Error(`Request failed (${res.status})`);
  }
  return res.text();
}

function toQueryString(params?: Record<string, any>): string {
  if (!params) return "";
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  }
  const str = sp.toString();
  return str ? `?${str}` : "";
}

export const api = {
  // Sources & Ingestion
  getSources: () => requestJson<SourceItem[]>("/api/sources"),
  getSource: (id: number) => requestJson<SourceItem>(`/api/sources/${id}`),
  deleteSource: (id: number) =>
    requestJson(`/api/sources/${id}`, { method: "DELETE" }),
  indexUnindexedSources: () =>
    requestJson<IndexUnindexedResult>("/api/sources/index-unindexed", { method: "POST" }),
  uploadFile: async (file: File) => {
    const CHUNK_THRESHOLD_BYTES = 2 * 1024 * 1024; // 2 MB
    if (file.size <= CHUNK_THRESHOLD_BYTES) {
      const fd = new FormData();
      fd.append("file", file);
      return requestJson("/api/upload", { method: "POST", body: fd });
    }

    const initRes = await requestJson<{ upload_id: string; chunk_size: number }>(
      "/api/upload/init",
      {
        method: "POST",
        body: JSON.stringify({
          filename: file.name,
          total_size: file.size,
          content_type: file.type || "application/octet-stream",
        }),
      }
    );

    const chunkSize = initRes.chunk_size || CHUNK_THRESHOLD_BYTES;
    const uploadId = initRes.upload_id;
    try {
      let index = 0;
      for (let offset = 0; offset < file.size; offset += chunkSize) {
        const slice = file.slice(offset, offset + chunkSize);
        const fd = new FormData();
        fd.append("chunk", slice, file.name);
        fd.append("index", String(index));
        await requestJson(`/api/upload/${uploadId}/chunk`, {
          method: "POST",
          body: fd,
        });
        index += 1;
      }
      return await requestJson(`/api/upload/${uploadId}/complete`, {
        method: "POST",
      });
    } catch (err) {
      requestJson(`/api/upload/${uploadId}`, { method: "DELETE" }).catch(() => {});
      throw err;
    }
  },
  ingestUrl: (url: string, maxPages = 1) =>
    requestJson("/api/ingest/url", {
      method: "POST",
      body: JSON.stringify({ url, max_pages: maxPages }),
    }),

  // Quality, Roles, Cleaning, Documents, Indexing
  getSourceQuality: (sourceId: number, version?: number) =>
    requestJson<QualityReport>(
      `/api/sources/${sourceId}/quality${toQueryString({ version })}`
    ),
  getRoles: (sourceId: number) =>
    requestJson(`/api/sources/${sourceId}/roles`),
  inferRoles: (sourceId: number) =>
    requestJson(`/api/sources/${sourceId}/roles/infer`, { method: "POST" }),
  updateRoles: (sourceId: number, roles: any) =>
    requestJson(`/api/sources/${sourceId}/roles`, {
      method: "PUT",
      body: JSON.stringify(roles),
    }),
  getProposals: (sourceId: number) =>
    requestJson<CleaningProposal[]>(`/api/sources/${sourceId}/proposals`),
  generateProposals: (sourceId: number) =>
    requestJson<CleaningProposal[]>(`/api/sources/${sourceId}/proposals`, {
      method: "POST",
    }),
  approveProposal: (id: number) =>
    requestJson(`/api/proposals/${id}/approve`, { method: "POST" }),
  rejectProposal: (id: number) =>
    requestJson(`/api/proposals/${id}/reject`, { method: "POST" }),
  approveAllProposals: (sourceId: number, minSeverity?: string) =>
    requestJson(
      `/api/sources/${sourceId}/proposals/approve-all${toQueryString({
        min_severity: minSeverity,
      })}`,
      { method: "POST" }
    ),
  applyCleaning: (sourceId: number) =>
    requestJson(`/api/sources/${sourceId}/apply`, { method: "POST" }),
  getSourceVersions: (sourceId: number) =>
    requestJson(`/api/sources/${sourceId}/versions`),
  getRecords: (sourceId: number, params?: Record<string, any>) =>
    requestJson(
      `/api/sources/${sourceId}/rows${toQueryString(params)}`
    ),
  getDocuments: (sourceId: number) =>
    requestJson<DocumentItem[]>(`/api/sources/${sourceId}/documents`),
  overrideDocument: (docId: number, payload: Record<string, any>) =>
    requestJson(`/api/documents/${docId}/override`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  startIndexRun: (sourceId: number, payload: Record<string, any> = {}) =>
    requestJson<IndexRunItem>(`/api/sources/${sourceId}/index`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getIndexRun: (indexRunId: number) =>
    requestJson<IndexRunItem>(`/api/index-runs/${indexRunId}`),
  getActiveIndexRuns: (status?: string) =>
    requestJson<IndexRunItem[]>(`/api/index-runs${toQueryString({ status })}`),
  getIndexRuns: (sourceId: number) =>
    requestJson<IndexRunItem[]>(`/api/sources/${sourceId}/index-runs`),
  getChunks: (indexRunId: number, limit = 25) =>
    requestJson<ChunkItem[]>(
      `/api/index-runs/${indexRunId}/chunks${toQueryString({ limit })}`
    ),

  // Retrieval Compare
  compareRetrieval: (payload: Record<string, any>) =>
    requestJson<CompareRetrievalResult>("/api/retrieve/compare", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Recommender & Pipeline Configs
  getPipelineConfigs: () =>
    requestJson<PipelineConfigItem[]>("/api/pipeline-configs"),
  comparePipelineConfigs: (baseId: number, otherId: number) =>
    requestJson<ConfigComparison>(
      `/api/pipeline-configs/compare${toQueryString({
        base_id: baseId,
        other_id: otherId,
      })}`
    ),
  getPipelineGraphMermaid: (configId: number) =>
    requestText(
      `/api/pipeline-configs/${configId}/graph?format=mermaid`
    ),
  getPipelineGraphJson: (configId: number) =>
    requestJson(`/api/pipeline-configs/${configId}/graph?format=json`),
  getRecommendations: () =>
    requestJson<RecommendationItem[]>("/api/recommendations"),
  getRecommendation: (id: number) =>
    requestJson<RecommendationItem>(`/api/recommendations/${id}`),
  createRecommendation: (sourceIds: number[], goal: string) =>
    requestJson<RecommendationItem>("/api/recommendations", {
      method: "POST",
      body: JSON.stringify({ source_ids: sourceIds, goal }),
    }),
  approveRecommendation: (id: number) =>
    requestJson<RecommendationItem>(`/api/recommendations/${id}/approve`, {
      method: "POST",
    }),
  rejectRecommendation: (id: number) =>
    requestJson<RecommendationItem>(`/api/recommendations/${id}/reject`, {
      method: "POST",
    }),
  applyRecommendation: (id: number, buildIndex = true) =>
    requestJson(
      `/api/recommendations/${id}/apply${toQueryString({
        build_index: buildIndex,
      })}`,
      { method: "POST" }
    ),

  // Evaluation
  getEvalSuites: () => requestJson<EvalSuiteItem[]>("/api/eval/suites"),
  createEvalSuite: (payload: { name: string; description?: string; source_ids: number[] }) =>
    requestJson<EvalSuiteItem>("/api/eval/suites", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  draftEvalSuiteItems: (suiteId: number, maxItems = 10) =>
    requestJson<{ suite_id: number; drafted_count: number }>(
      `/api/eval/suites/${suiteId}/draft${toQueryString({ max_items: maxItems })}`,
      { method: "POST" }
    ),
  getEvalSuite: (id: number) =>
    requestJson<EvalSuiteDetail>(`/api/eval/suites/${id}`),
  splitEvalSuite: (
    suiteId: number,
    holdoutFraction: number,
    splitSeed: number
  ) =>
    requestJson(`/api/eval/suites/${suiteId}/split`, {
      method: "POST",
      body: JSON.stringify({
        holdout_fraction: holdoutFraction,
        seed: splitSeed,
      }),
    }),
  lintEvalSuite: (id: number) =>
    requestJson<LintReport>(`/api/eval/suites/${id}/lint`),
  createEvalItem: (suiteId: number, payload: Record<string, any>) =>
    requestJson(`/api/eval/suites/${suiteId}/items`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  reviewEvalItem: (itemId: number, reviewed: boolean) =>
    requestJson(`/api/eval/items/${itemId}/review`, {
      method: "PATCH",
      body: JSON.stringify({ reviewed }),
    }),
  uploadSuiteItemsCsv: (suiteId: number, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return requestJson(`/api/eval/suites/${suiteId}/items/upload-csv`, {
      method: "POST",
      body: fd,
    });
  },
  getTextUnits: (sourceId: number, version?: number, page?: number) =>
    requestJson(
      `/api/eval/sources/${sourceId}/text-units${toQueryString({
        version,
        page,
      })}`
    ),
  getEvalRuns: () => requestJson<EvalRunItem[]>("/api/eval/runs"),
  createEvalRun: (payload: Record<string, any>) =>
    requestJson("/api/eval/runs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getEvalRunReport: (id: number, split?: string) =>
    requestJson<RunReport>(
      `/api/eval/runs/${id}/report${toQueryString({ split })}`
    ),
  createEvalMatrix: (payload: Record<string, any>) =>
    requestJson("/api/eval/matrix", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  compareEvalRuns: (runA: number, runB: number, split?: string) =>
    requestJson<CompareRunsResult>(
      `/api/eval/compare${toQueryString({
        a: runA,
        b: runB,
        split,
      })}`
    ),
  getReportMarkdown: (runId: string) =>
    requestText(`/api/eval/report.md${toQueryString({ run_ids: runId })}`),

  // RAG Doctor
  getDoctorReports: () =>
    requestJson<DoctorReportItem[]>("/api/doctor/reports"),
  getDoctorReport: (id: number) =>
    requestJson<DoctorReportItem>(`/api/doctor/reports/${id}`),
  createDoctorReport: (runIds: number[]) =>
    requestJson<DoctorReportItem>("/api/doctor/reports", {
      method: "POST",
      body: JSON.stringify({ run_ids: runIds }),
    }),
  approveDoctorFinding: (id: number) =>
    requestJson<DoctorFindingItem>(`/api/doctor/findings/${id}/approve`, {
      method: "POST",
    }),
  rejectDoctorFinding: (id: number, note: string) =>
    requestJson<DoctorFindingItem>(`/api/doctor/findings/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ note }),
    }),
  applyDoctorFinding: (id: number) =>
    requestJson(`/api/doctor/findings/${id}/apply`, { method: "POST" }),
  verifyDoctorFinding: (id: number) =>
    requestJson(`/api/doctor/findings/${id}/verify`, { method: "POST" }),
};

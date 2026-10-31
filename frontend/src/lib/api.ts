/* Typed client for the FastAPI backend (/api/v1). */

export type Level = "Low" | "Medium" | "High" | "Critical";

export interface User {
  id: number; name: string; email: string; role: string; active: boolean;
  mfa_enabled: boolean; locked?: boolean; last_login_at?: string | null;
}
export interface Indicator { rule_id: number | null; name: string; category: string; weight: number; evidence: string[] }
export interface Analysis {
  risk_score: number; risk_level: Level; category: string | null; explanation: string[];
  indicators: Indicator[]; ml: { label: string; scam_probability: number; model_version: string } | null;
  signals: Record<string, number | null>; entities: { type: string; value: string }[];
  similar_count: number; insufficient_information: boolean; safety_actions: string[]; disclaimer: string;
}
export interface Item {
  id: number; origin: string; platform: string | null; source_id: number | null; report_id: number | null;
  url: string | null; author_handle: string | null; text: string; ocr_text: string; posted_at: string | null;
  collected_at: string; risk_score: number; risk_level: Level; category: string | null; explanation: string[];
  review_status: string; label: string | null; suggested_case_id: number | null; duplicate_of_id: number | null;
}
export interface ItemDetail extends Item {
  entities: { id: number; type: string; value: string; occurrences: number }[];
  detections: { signal: string; rule_id: number | null; model_version: string | null; score: number; details: Record<string, unknown> }[];
  similar: { item_id: number; method: string; score: number }[];
  engagement: Record<string, number | string | null>[];
  media: { id: number; filename: string; sha256: string; ocr_text: string }[];
  case_ids: number[];
}
export interface Case {
  id: number; code: string; title: string; status: string; priority: string; category: string | null;
  assignee_id: number | null; summary: string; notes: { by: number; at: string; text: string }[];
  created_at: string; closed_at: string | null;
}
export interface Evidence {
  id: number; case_id: number; item_id: number | null; type: string; filename: string | null; sha256: string;
  captured_by: number | null; captured_at: string; version: number; parent_id: number | null; content: string | null;
  case_code?: string; case_title?: string;
}
export interface Watch { id: number; case_id: number | null; type: string; value: string; ends_at: string | null; active: boolean }
export interface CaseDetail extends Case {
  items: Item[]; entities: { type: string; value: string; id: number }[]; evidence: Evidence[];
  watchlist: Watch[]; timeline: { at: string; item_id: number; platform: string | null; risk_level: Level }[];
}
export interface Source {
  id: number; name: string; type: string; identifier: string; poll_interval_sec: number; status: string;
  authorization_note: string; last_fetch_at: string | null; last_error: string | null; items_collected: number;
  config: Record<string, unknown>;
}
export interface Rule {
  id: number; name: string; type: string; pattern: Record<string, unknown>; category: string; weight: number;
  scope: number[]; explanation: string; active: boolean; version: number; updated_at: string;
}
export interface Alert {
  id: number; alert_rule_id: number | null; item_id: number | null; case_id: number | null; source_id: number | null;
  severity: Level; message: string; status: string; sent_channels: string[]; created_at: string;
}
export interface ReportRow {
  id: number; reference_code: string; platform: string | null; scam_type: string | null; company_name: string | null;
  account_handle: string | null; description: string; location: string | null; status: string; submitted_at: string;
  item_id: number | null; risk_level: Level | null;
}
export interface Stats {
  items_total: number; reports_total: number; review_queue: number; open_cases: number; new_alerts: number;
  risk_distribution: Record<string, number>; categories: Record<string, number>;
  by_source: { source_id: number; name: string; items: number }[];
  top_indicators: { rule: string; hits: number }[];
  repeated_entities: { type: string; value: string; items: number }[];
  daily: { date: string; Low: number; Medium: number; High: number; Critical: number }[];
  by_origin: Record<string, number>; by_platform: Record<string, number>; report_status: Record<string, number>;
}
export interface MLStatus {
  model: null | {
    version: string; algorithm: string; dataset: string; n_train: number; n_test: number; trained_at: string;
    class_counts?: Record<string, number>;
    metrics: {
      accuracy: number; macro_precision?: number; macro_recall?: number; macro_f1: number;
      per_class: Record<string, { precision: number; recall: number; "f1-score": number; support: number }>;
      confusion_matrix: { labels: string[]; matrix: number[][] };
    };
  };
  labelled: Record<string, number>; labelled_total: number;
  requirements: { min_total: number; min_per_class: number };
  history: { version: string; trained_at: string; metrics: Record<string, unknown>; dataset_version: string; status: string }[];
}

// ------------------------------------------------------------------ session storage (may be blocked)
const KEY = "scamcheck_session";
export interface Session { token: string; user: User }
export function loadSession(): Session | null {
  try { return JSON.parse(localStorage.getItem(KEY) || "null"); } catch { return null; }
}
export function saveSession(s: Session | null) {
  try { s ? localStorage.setItem(KEY, JSON.stringify(s)) : localStorage.removeItem(KEY); } catch { /* storage blocked */ }
}

let token: string | null = loadSession()?.token ?? null;
export function setToken(t: string | null) { token = t; }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

type Opts = { method?: string; json?: unknown; form?: FormData | URLSearchParams; raw?: boolean };

export async function api<T = unknown>(path: string, opts: Opts = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (opts.json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.json); }
  if (opts.form) body = opts.form;
  const res = await fetch(`/api/v1${path}`, { method: opts.method || (body ? "POST" : "GET"), headers, body });
  if (opts.raw) {
    if (!res.ok) throw new ApiError(res.status, `Request failed (${res.status})`);
    return res as unknown as T;
  }
  const text = await res.text();
  let data: unknown = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = { detail: text }; }
  if (!res.ok) {
    const d = (data as { detail?: unknown })?.detail;
    const msg = Array.isArray(d)
      ? d.map((x: { loc?: string[]; msg: string }) => `${(x.loc || []).slice(-1)[0]}: ${x.msg}`).join("; ")
      : typeof d === "string" ? d : `Request failed (${res.status})`;
    if (res.status === 401 && token) window.dispatchEvent(new CustomEvent("auth:expired"));
    if (res.status === 403 && msg === "mfa_setup_required") window.dispatchEvent(new CustomEvent("auth:mfa"));
    throw new ApiError(res.status, msg === "mfa_setup_required" ? "Set up two-factor authentication to continue." : msg);
  }
  return data as T;
}

export async function download(path: string, filename: string) {
  const res = await api<Response>(path, { raw: true });
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url; a.download = filename; document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

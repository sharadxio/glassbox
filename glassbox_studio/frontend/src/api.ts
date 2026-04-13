const BASE = "";

export interface StageEvent {
  stage: string;
  status: "running" | "ok" | "fail" | "skipped";
  detail?: string;
  lean_text?: string;
  ops?: Array<{ kind: string; target: string; line: number }>;
}

export interface Violation {
  severity: "error" | "rejected" | "proof-failed";
  summary: string;
  location: string;
  reason: string;
  lean_stderr?: string;
}

export interface Certificate {
  agent_sha256: string;
  policy_sha256: string;
  lean_sha256: string;
  lean_version: string;
  ops_count: number;
  timestamp: string;
  public_key: string;
  signature: string;
}

export interface Run {
  id: number;
  created_at: string;
  agent_name: string;
  policy_name: string;
  agent_sha256: string | null;
  policy_sha256: string | null;
  status: string;
  ops: Array<{ kind: string; target: string; line: number }>;
  violations: Violation[];
  certificate: Certificate | null;
  lean_version: string | null;
}

export type StreamEvent =
  | ({ type: "stage" } & StageEvent)
  | { type: "violations"; items: Violation[] }
  | { type: "certificate"; bundle: Certificate }
  | { type: "ping" };

export async function postVerify(formData: FormData): Promise<{ run_id: number }> {
  const res = await fetch(`${BASE}/api/verify`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Verification failed");
  }
  return res.json();
}

export function streamRun(
  runId: number,
  onEvent: (e: StreamEvent) => void,
  onDone: () => void
): () => void {
  const es = new EventSource(`${BASE}/api/runs/${runId}/stream`);
  es.onmessage = (e) => {
    const data = JSON.parse(e.data) as StreamEvent;
    if (data.type === "ping") return;
    onEvent(data);
    if (data.type === "violations" || data.type === "certificate") {
      es.close();
      onDone();
    }
  };
  es.onerror = () => {
    es.close();
    onDone();
  };
  return () => es.close();
}

export async function fetchRuns(): Promise<Run[]> {
  const res = await fetch(`${BASE}/api/runs`);
  return res.json();
}

export async function clearRuns(): Promise<{ deleted: number }> {
  const res = await fetch(`${BASE}/api/runs`, { method: "DELETE" });
  return res.json();
}

export async function fetchRun(id: number): Promise<Run> {
  const res = await fetch(`${BASE}/api/runs/${id}`);
  return res.json();
}

export async function fetchDefaultPolicy(): Promise<string> {
  const res = await fetch(`${BASE}/api/default-policy`);
  const data = await res.json();
  return data.yaml as string;
}

export async function fetchExample(name: string): Promise<string> {
  const res = await fetch(`${BASE}/api/examples/${name}`);
  const data = await res.json();
  return data.content as string;
}

export function certificateJsonUrl(runId: number): string {
  return `${BASE}/api/runs/${runId}/certificate.json`;
}

export function certificatePdfUrl(runId: number): string {
  return `${BASE}/api/runs/${runId}/certificate.pdf`;
}

export function reportMdUrl(runId: number): string {
  return `${BASE}/api/runs/${runId}/report.md`;
}

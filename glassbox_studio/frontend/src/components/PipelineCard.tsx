import { useState } from "react";
import { X, Code2, Copy, Check } from "lucide-react";
import type { StageEvent } from "../api";

export type StageStatus = "pending" | "running" | "ok" | "fail" | "skipped";

export interface Stage {
  id: string;
  label: string;
  sublabel: string;
  status: StageStatus;
  detail?: string;
  lean_text?: string;
  ops?: Array<{ kind: string; target: string; line: number }>;
}

interface Props {
  stages: Stage[];
}

const STAGE_DEFS = [
  { id: "extract",      label: "Scan",           sublabel: "Parse agent AST" },
  { id: "subset_check", label: "Check Boundary", sublabel: "SDK-only I/O" },
  { id: "emit_lean",    label: "Autoformalize", sublabel: "Generate theorem" },
  { id: "lean_proof",   label: "Verify",         sublabel: "(lake build)" },
];

const STAGE_EXPLAINERS: Record<string, string> = {
  extract:      "Scan the agent's Python AST. Every call to glassbox_sdk is recorded as an op with its target and line number. Any import of a forbidden module (requests, subprocess, socket, os, open…) is an immediate rejection.",
  subset_check: "Confirm the agent's I/O is fully contained within the SDK surface. No raw network calls, no subprocess, no filesystem open(). All I/O goes through glassbox_sdk — the boundary holds.",
  emit_lean:    "Auto-formalization: each extracted op is translated into a Lean 4 constructor (.read, .write, …). The policy becomes a Lean Policy struct. The theorem states: ∀ op ∈ agentOps, opAllowed(agentPolicy, op) = true.",
  lean_proof:   "lake build compiles the proof. Lean's trusted kernel evaluates `by decide` at compile time — checking every op against the policy. If any op is missing from the policy, the kernel proves the proposition false and the build fails.",
};

export function buildStages(events: StageEvent[]): Stage[] {
  // Accumulate all data across events for each stage
  const acc: Record<string, Partial<Stage>> = {};
  for (const e of events) {
    if (!acc[e.stage]) acc[e.stage] = {};
    acc[e.stage].status = e.status;
    if (e.detail)    acc[e.stage].detail    = e.detail;
    if (e.lean_text) acc[e.stage].lean_text = e.lean_text;
    if (e.ops)       acc[e.stage].ops       = e.ops;
  }

  // Carry lean_text from emit_lean into lean_proof so clicking the proof shows it
  if (acc.emit_lean?.lean_text && !acc.lean_proof?.lean_text) {
    if (!acc.lean_proof) acc.lean_proof = {};
    acc.lean_proof.lean_text = acc.emit_lean.lean_text;
  }

  return STAGE_DEFS.map((def) => ({
    id: def.id,
    label: def.label,
    sublabel: def.sublabel,
    status: (acc[def.id]?.status ?? "pending") as StageStatus,
    detail: acc[def.id]?.detail,
    lean_text: acc[def.id]?.lean_text,
    ops: acc[def.id]?.ops,
  }));
}

// ── Lean drawer ──────────────────────────────────────────────────────────────

function LeanDrawer({ text, onClose }: { text: string; onClose: () => void }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/40 backdrop-blur-sm">
      <div className="bg-white w-full max-w-3xl rounded-t-xl sm:rounded-xl shadow-2xl overflow-hidden flex flex-col"
           style={{ maxHeight: "82vh" }}>
        <div className="flex items-start justify-between px-5 py-3.5 border-b border-stone-200">
          <div>
            <span className="text-sm font-semibold text-stone-800">Generated Lean 4 proof</span>
            <p className="text-xs text-stone-400 mt-0.5">
              <code className="font-mono bg-stone-100 px-1 rounded text-[11px]">Agent/Proof.lean</code>
              {" "}— compiled by Lean's kernel via{" "}
              <code className="font-mono bg-stone-100 px-1 rounded text-[11px]">lake build</code>
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={handleCopy}
              className="flex items-center gap-1 text-xs text-stone-400 hover:text-stone-700 transition-colors"
            >
              {copied ? <Check size={14} className="text-emerald-500" /> : <Copy size={14} />}
              {copied ? "Copied" : "Copy"}
            </button>
            <button onClick={onClose} className="text-stone-400 hover:text-stone-700">
              <X size={18} />
            </button>
          </div>
        </div>

        {/* Code display — plain pre, no Monaco (lean4 not a registered language) */}
        <div className="flex-1 overflow-auto bg-stone-950" style={{ minHeight: 320 }}>
          {text ? (
            <pre className="p-5 text-sm font-mono text-teal-300 whitespace-pre leading-relaxed">
              {text}
            </pre>
          ) : (
            <div className="p-5 text-stone-500 text-sm">
              Lean proof text is not stored for historical runs.
              Re-run the agent to view the generated theorem.
            </div>
          )}
        </div>

        <div className="px-5 py-3 border-t border-stone-100 bg-stone-50 text-xs text-stone-500 leading-relaxed space-y-0.5">
          <p><span className="font-mono text-stone-700">agentOps</span> — every SDK call extracted from your agent source.</p>
          <p><span className="font-mono text-stone-700">agentPolicy</span> — your declared capability policy as a Lean struct.</p>
          <p><span className="font-mono text-stone-700">by decide</span> — Lean's kernel evaluates the predicate at compile time over finite lists. No proof steps: it's decidable.</p>
        </div>
      </div>
    </div>
  );
}

// ── Op detail panel ──────────────────────────────────────────────────────────

function OpsPanel({ ops }: { ops: Array<{ kind: string; target: string; line: number }> }) {
  const kindStyle: Record<string, string> = {
    read:  "bg-sky-100 text-sky-700",
    write: "bg-amber-100 text-amber-700",
    fetch: "bg-violet-100 text-violet-700",
    call:  "bg-emerald-100 text-emerald-700",
  };
  if (ops.length === 0) return <p className="text-xs text-stone-400 py-2">No SDK ops found (empty agent).</p>;
  return (
    <div className="mt-3 space-y-1">
      {ops.map((op, i) => (
        <div key={i} className="flex items-center gap-2 text-xs">
          <span className="text-stone-400 font-mono w-10 text-right flex-shrink-0">L{op.line}</span>
          <span className={`px-1.5 py-0.5 rounded font-mono font-medium flex-shrink-0 ${kindStyle[op.kind] ?? "bg-stone-100 text-stone-600"}`}>
            {op.kind}
          </span>
          <span className="font-mono text-stone-600 break-all">{op.target}</span>
        </div>
      ))}
    </div>
  );
}

// ── Step circle ──────────────────────────────────────────────────────────────

function StepCircle({
  stage, onClick,
}: {
  stage: Stage;
  onClick?: () => void;
  active?: boolean;
}) {
  const base = "relative flex items-center justify-center rounded-full transition-all duration-300 flex-shrink-0";
  const sz = "w-10 h-10";

  const circle =
    stage.status === "ok"
      ? `${base} ${sz} bg-emerald-500 shadow-lg shadow-emerald-200 cursor-pointer hover:bg-emerald-600 ring-2 ring-emerald-300`
      : stage.status === "fail"
      ? `${base} ${sz} bg-red-500 shadow-lg shadow-red-200 ring-2 ring-red-300`
      : stage.status === "running"
      ? `${base} ${sz} bg-teal-500 shadow-lg shadow-teal-200 ring-2 ring-teal-300`
      : `${base} ${sz} bg-white border-2 border-stone-200`;

  // Number for pending/running
  const num = STAGE_DEFS.findIndex((d) => d.id === stage.id) + 1;

  return (
    <button
      className={circle + (onClick && stage.status === "ok" ? " cursor-pointer" : " cursor-default")}
      onClick={onClick}
      disabled={!onClick || stage.status !== "ok"}
      title={onClick ? "Click to view Lean proof" : undefined}
    >
      {stage.status === "ok" && (
        <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
        </svg>
      )}
      {stage.status === "fail" && (
        <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
        </svg>
      )}
      {stage.status === "running" && (
        <svg className="w-5 h-5 text-white animate-spin" fill="none" viewBox="0 0 24 24">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4l3-3-3-3v4a8 8 0 00-8 8h4l-3 3-3-3h4z" />
        </svg>
      )}
      {(stage.status === "pending" || stage.status === "skipped") && (
        <span className="text-sm font-medium text-stone-400">{num}</span>
      )}

      {/* Pulse ring while running */}
      {stage.status === "running" && (
        <span className="absolute inset-0 rounded-full animate-ping bg-teal-400 opacity-40" />
      )}
    </button>
  );
}

// ── Connector line ───────────────────────────────────────────────────────────

function Connector({ fromStatus }: { fromStatus: StageStatus }) {
  const filled = fromStatus === "ok";
  const broken = fromStatus === "fail";
  return (
    <div className="flex-1 h-0.5 mx-1 relative overflow-hidden rounded-full" style={{ minWidth: 24 }}>
      <div className="absolute inset-0 bg-stone-200" />
      {filled && (
        <div className="absolute inset-0 bg-emerald-400 transition-all duration-500" />
      )}
      {broken && (
        <div
          className="absolute inset-0"
          style={{
            background: "repeating-linear-gradient(90deg, #fca5a5 0px, #fca5a5 6px, transparent 6px, transparent 12px)",
          }}
        />
      )}
    </div>
  );
}

// ── Detail panel below circles ───────────────────────────────────────────────

function DetailPanel({ stages, setLeanOpen }: {
  stages: Stage[];
  leanOpen?: boolean;
  setLeanOpen: (v: boolean) => void;
}) {
  const okStages = stages.filter((s) => s.status === "ok");
  const active = stages.find((s) => s.status === "running")
    ?? (okStages.length > 0 ? okStages[okStages.length - 1] : undefined)
    ?? stages.find((s) => s.status === "fail");

  if (!active || active.status === "pending") return null;

  const leanStage = stages.find((s) => s.lean_text);

  return (
    <div className="mt-5 pt-4 border-t border-stone-100 text-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <p className="text-xs uppercase tracking-wider text-stone-400 mb-1">{active.label}</p>
          <p className="text-xs text-stone-600 leading-relaxed">{STAGE_EXPLAINERS[active.id]}</p>
          {active.status === "fail" && active.detail && (
            <p className="mt-2 text-xs font-mono text-red-600 bg-red-50 rounded px-2 py-1.5 break-all">{active.detail}</p>
          )}
          {active.status === "ok" && active.id === "extract" && active.ops && (
            <OpsPanel ops={active.ops} />
          )}
          {active.status === "ok" && active.detail && active.id !== "extract" && (
            <p className="mt-1.5 text-xs text-stone-400">{active.detail}</p>
          )}
        </div>
        {leanStage && leanStage.lean_text && (
          <button
            onClick={() => setLeanOpen(true)}
            className="flex items-center gap-1.5 text-xs border border-stone-200 text-stone-600 rounded-lg px-3 py-2 hover:bg-stone-50 hover:border-stone-300 transition-colors flex-shrink-0 font-medium"
          >
            <Code2 size={13} />
            View Lean proof
          </button>
        )}
      </div>
    </div>
  );
}

// ── Main export ──────────────────────────────────────────────────────────────

export function PipelineCard({ stages }: Props) {
  const [leanOpen, setLeanOpen] = useState(false);
  const leanText = stages.find((s) => s.lean_text)?.lean_text;

  return (
    <>
      <div className="bg-white border border-stone-200 rounded-xl p-5 shadow-sm">
        <p className="text-xs uppercase tracking-widest text-stone-400 mb-5">Verification pipeline</p>

        {/* Horizontal stepper */}
        <div className="flex items-center">
          {stages.map((stage, i) => (
            <div key={stage.id} className="flex items-center flex-1 last:flex-none">
              <div className="flex flex-col items-center gap-1">
                <StepCircle
                  stage={stage}
                  onClick={leanText && (stage.id === "lean_proof" || stage.id === "emit_lean")
                    ? () => setLeanOpen(true)
                    : undefined}
                />
                <span className={`text-[10px] font-medium text-center leading-tight whitespace-nowrap ${
                  stage.status === "ok" ? "text-emerald-700"
                  : stage.status === "fail" ? "text-red-600"
                  : stage.status === "running" ? "text-teal-700"
                  : "text-stone-400"
                }`}>
                  {stage.label}
                </span>
                {leanText && (stage.id === "emit_lean" || stage.id === "lean_proof") && stage.status === "ok" && (
                  <button
                    onClick={() => setLeanOpen(true)}
                    className="text-[9px] text-teal-600 hover:text-teal-800 font-medium leading-none underline underline-offset-2"
                  >
                    view proof
                  </button>
                )}
              </div>
              {i < stages.length - 1 && (
                <div className="flex-1 flex items-center" style={{ marginBottom: 36 }}>
                  <Connector fromStatus={stage.status} />
                </div>
              )}
            </div>
          ))}
        </div>

        {/* Contextual detail panel */}
        <DetailPanel stages={stages} leanOpen={leanOpen} setLeanOpen={setLeanOpen} />
      </div>

      {leanOpen && leanText && (
        <LeanDrawer text={leanText} onClose={() => setLeanOpen(false)} />
      )}
    </>
  );
}

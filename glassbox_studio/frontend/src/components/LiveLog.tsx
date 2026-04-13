import { useEffect, useRef, useState } from "react";
import type { StageEvent } from "../api";

interface LogEntry {
  key: string;
  status: "running" | "ok" | "fail" | "info";
  text: string;
  sub?: string;
  code?: string;  // full code for animated reveal
}

const STAGE_START: Record<string, string> = {
  extract:      "$ glassbox scan  # walking AST, recording I/O ops...",
  subset_check: "# checking boundary — all I/O must route through glassbox_sdk...",
  emit_lean:    "$ glassbox autoformalize  # translating ops → Lean 4 theorem...",
  lean_proof:   "$ lake build  # Lean kernel type-checking Agent/Proof.lean...",
};

const STAGE_DONE: Record<string, string> = {
  subset_check: "boundary OK · all ops route through glassbox_sdk",
  lean_proof:   "lake build exited 0 · ∀ op ∈ agentOps, opAllowed(policy, op) = true",
};

const STAGE_FAIL: Record<string, string> = {
  extract:      "error: forbidden import detected · agent outside verifiable subset",
  subset_check: "error: op not declared in policy · subset check failed",
  emit_lean:    "error: failed to emit Lean theorem",
  lean_proof:   "Build failed · theorem does not hold for this policy",
};

function buildEntries(events: StageEvent[], phase: string): LogEntry[] {
  const done: Record<string, "ok" | "fail"> = {};
  for (const e of events) {
    if (e.status === "ok" || e.status === "fail") done[e.stage] = e.status;
  }

  const entries: LogEntry[] = [];

  for (const e of events) {
    if (e.status === "running") {
      if (!done[e.stage]) {
        entries.push({
          key: `${e.stage}-run`,
          status: "running",
          text: STAGE_START[e.stage] ?? `Running ${e.stage}...`,
        });
        if (e.stage === "lean_proof") {
          entries.push({
            key: "lean-hint",
            status: "info",
            text: "  (first build fetches toolchain — may take ~30 s)",
          });
        }
      }
    } else if (e.status === "ok") {
      if (e.stage === "extract" && e.ops !== undefined) {
        const count = e.ops.length;
        const txt =
          count === 0 ? "no SDK ops found" : `found ${count} I/O op${count !== 1 ? "s" : ""}`;
        const sub = e.ops
          .map((o) => `  ${o.kind.padEnd(6)} ${JSON.stringify(o.target).padEnd(30)} L${o.line}`)
          .join("\n");
        entries.push({ key: `${e.stage}-ok`, status: "ok", text: txt, sub: sub || undefined });
      } else if (e.stage === "emit_lean" && e.lean_text) {
        entries.push({
          key: `${e.stage}-ok`,
          status: "ok",
          text: `autoformalized → Agent/Proof.lean (${e.lean_text.split("\n").length} lines)`,
          code: e.lean_text,
        });
      } else {
        const baseText = STAGE_DONE[e.stage] ?? `${e.stage} passed`;
        // For lean_proof, append the actual Lean version from the server
        const text = e.stage === "lean_proof" && e.detail
          ? `${baseText}\n  kernel: ${e.detail}`
          : baseText;
        entries.push({ key: `${e.stage}-ok`, status: "ok", text });
      }
    } else if (e.status === "fail") {
      entries.push({
        key: `${e.stage}-fail`,
        status: "fail",
        text: STAGE_FAIL[e.stage] ?? `${e.stage} failed`,
        sub: e.detail ?? undefined,
      });
    }
  }

  if (phase === "certified") {
    entries.push({
      key: "cert",
      status: "ok",
      text: "certificate issued · ed25519 signature appended ✓",
    });
  } else if (phase === "violated") {
    entries.push({ key: "violated", status: "fail", text: "policy violations detected — see report below" });
  }

  return entries;
}

// ── Animated line-by-line code reveal ────────────────────────────────────────

function AnimatedCode({ code }: { code: string }) {
  const lines = code.split("\n");
  const [visible, setVisible] = useState(0);

  useEffect(() => {
    if (visible >= lines.length) return;
    // Faster for comment/blank lines, slower for substantive lines
    const line = lines[visible];
    const delay = line.trim() === "" || line.trim().startsWith("--") ? 40 : 70;
    const t = setTimeout(() => setVisible((v) => v + 1), delay);
    return () => clearTimeout(t);
  }, [visible, lines]);

  const shown = lines.slice(0, visible);
  const done = visible >= lines.length;

  return (
    <pre className="text-teal-300 text-[10px] mt-1.5 pl-5 whitespace-pre leading-snug border-l-2 border-teal-800 ml-4">
      {shown.join("\n")}
      {!done && <span className="animate-pulse text-teal-500">▋</span>}
    </pre>
  );
}

// ── Main component ────────────────────────────────────────────────────────────

export function LiveLog({ stageEvents, phase }: { stageEvents: StageEvent[]; phase: string }) {
  const bottomRef = useRef<HTMLDivElement>(null);
  const entries = buildEntries(stageEvents, phase);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [entries.length]);

  if (entries.length === 0) return null;

  return (
    <div className="bg-stone-950 rounded-xl overflow-hidden border border-stone-800 shadow-lg">
      {/* Terminal chrome */}
      <div className="flex items-center gap-2 px-4 py-2 border-b border-stone-800 bg-stone-900">
        <span className="w-2.5 h-2.5 rounded-full bg-stone-700" />
        <span className="w-2.5 h-2.5 rounded-full bg-stone-700" />
        <span className="w-2.5 h-2.5 rounded-full bg-stone-700" />
        <span className="text-[10px] text-stone-500 font-mono ml-2 tracking-wider">glassbox · verification log</span>
      </div>

      <div className="p-4 font-mono text-[11px] leading-relaxed space-y-1.5 max-h-96 overflow-y-auto">
        {entries.map((entry) => (
          <div key={entry.key}>
            <div
              className={`flex items-start gap-2 ${
                entry.status === "ok"
                  ? "text-emerald-400"
                  : entry.status === "fail"
                  ? "text-red-400"
                  : entry.status === "running"
                  ? "text-amber-300"
                  : "text-stone-500"
              }`}
            >
              {entry.status === "running" ? (
                <svg className="w-3 h-3 mt-0.5 flex-shrink-0 animate-spin text-amber-300" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4l3-3-3-3v4a8 8 0 00-8 8h4l-3 3-3-3h4z" />
                </svg>
              ) : entry.status === "ok" ? (
                <span className="flex-shrink-0 mt-0.5">✓</span>
              ) : entry.status === "fail" ? (
                <span className="flex-shrink-0 mt-0.5">✗</span>
              ) : (
                <span className="flex-shrink-0 mt-0.5 text-stone-600">·</span>
              )}
              <span>{entry.text}</span>
            </div>

            {entry.sub && (
              <pre className="text-stone-400 text-[10px] mt-0.5 pl-5 whitespace-pre leading-snug">
                {entry.sub}
              </pre>
            )}

            {/* Lean code: animated line-by-line reveal */}
            {entry.code && <AnimatedCode code={entry.code} />}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}

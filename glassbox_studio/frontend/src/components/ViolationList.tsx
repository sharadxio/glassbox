import { useState } from "react";
import { XCircle, ChevronDown, ChevronUp, Copy, Check } from "lucide-react";
import type { Violation } from "../api";

interface Props {
  violations: Violation[];
  agentName: string;
  runId: number;
}

function SeverityBadge({ severity }: { severity: string }) {
  const cfg: Record<string, { bg: string; text: string; label: string }> = {
    error: { bg: "bg-red-100", text: "text-red-700", label: "error" },
    rejected: { bg: "bg-amber-100", text: "text-amber-700", label: "rejected" },
    "proof-failed": { bg: "bg-violet-100", text: "text-violet-700", label: "proof failed" },
  };
  const c = cfg[severity] ?? cfg.error;
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${c.bg} ${c.text}`}>
      {c.label}
    </span>
  );
}

function ViolationRow({ v }: { v: Violation }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="border border-stone-200 rounded-lg overflow-hidden">
      <div className="flex items-start gap-3 p-4">
        <XCircle size={16} className="text-red-400 mt-0.5 flex-shrink-0" />
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <SeverityBadge severity={v.severity} />
            {v.location && (
              <span className="text-xs font-mono text-stone-400">{v.location}</span>
            )}
          </div>
          <p className="text-sm font-medium text-stone-800 mt-1">{v.summary}</p>
          <p className="text-sm text-stone-500 mt-1 leading-relaxed">{v.reason}</p>
        </div>
        {v.lean_stderr && (
          <button
            onClick={() => setOpen((o) => !o)}
            className="flex items-center gap-1 text-xs text-stone-400 hover:text-stone-600 flex-shrink-0"
          >
            Details {open ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
          </button>
        )}
      </div>
      {open && v.lean_stderr && (
        <div className="border-t border-stone-100 p-4 bg-stone-50">
          <p className="text-xs uppercase tracking-wide text-stone-400 mb-2">lake build stderr</p>
          <pre className="text-xs font-mono text-stone-600 whitespace-pre-wrap overflow-x-auto max-h-48">
            {v.lean_stderr}
          </pre>
        </div>
      )}
    </div>
  );
}

export function ViolationList({ violations, agentName }: Props) {
  const [copied, setCopied] = useState(false);

  const isRejected = violations.some((v) => v.severity === "rejected");

  const copyReport = async () => {
    const lines = [`# Glassbox Report — ${agentName}`, ""];
    for (const v of violations) {
      lines.push(`## ${v.severity.toUpperCase()}: ${v.summary}`);
      if (v.location) lines.push(`**Location:** ${v.location}`);
      lines.push(`**Reason:** ${v.reason}`);
      lines.push("");
    }
    await navigator.clipboard.writeText(lines.join("\n"));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          {isRejected ? (
            <div>
              <h2 className="text-base font-semibold text-amber-700">
                Agent is outside the verifiable subset
              </h2>
              <p className="text-sm text-stone-500 mt-0.5">
                This is a scope limit of v0, not a judgment about the agent.{" "}
                <a
                  href="https://github.com/glassbox-ai/glassbox#verifiable-subset"
                  className="underline"
                  target="_blank"
                  rel="noreferrer"
                >
                  Learn about the SDK model →
                </a>
              </p>
            </div>
          ) : (
            <h2 className="text-base font-semibold text-red-700">
              {violations.length} violation{violations.length !== 1 ? "s" : ""}
            </h2>
          )}
        </div>
        <button
          onClick={copyReport}
          className="flex items-center gap-1.5 text-xs text-stone-500 hover:text-stone-700 border border-stone-200 rounded px-2.5 py-1.5 hover:bg-stone-50 transition-colors"
        >
          {copied ? <Check size={13} className="text-emerald-600" /> : <Copy size={13} />}
          {copied ? "Copied" : "Copy report"}
        </button>
      </div>

      <div className="space-y-2">
        {violations.map((v, i) => (
          <ViolationRow key={i} v={v} />
        ))}
      </div>
    </div>
  );
}

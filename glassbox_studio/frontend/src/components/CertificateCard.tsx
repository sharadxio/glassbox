import { useState } from "react";
import { Check, Copy, Download, CheckCircle } from "lucide-react";
import type { Certificate } from "../api";
import { certificateJsonUrl, certificatePdfUrl } from "../api";

interface Props {
  cert: Certificate;
  runId: number;
}

function Hash({ value, label }: { value: string; label: string }) {
  const [copied, setCopied] = useState(false);
  const short = value.slice(0, 16) + "…";

  const copy = async () => {
    await navigator.clipboard.writeText(value);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="flex items-center justify-between py-2 border-b border-emerald-100/60 last:border-0">
      <span className="text-xs text-emerald-700/60 uppercase tracking-wider">{label}</span>
      <div className="flex items-center gap-2">
        <span className="font-mono text-xs text-emerald-900">{short}</span>
        <button
          onClick={copy}
          className="text-emerald-600/50 hover:text-emerald-700 transition-colors"
          title="Copy full hash"
        >
          {copied ? <Check size={11} /> : <Copy size={11} />}
        </button>
      </div>
    </div>
  );
}

const GUARANTEES = [
  { key: "reads", label: "Data access bounds: all reads within declared policy" },
  { key: "writes", label: "No exfiltration paths: all writes, fetches, and calls within policy" },
  { key: "compose", label: "Composition: union of capabilities within policy" },
];

export function CertificateCard({ cert, runId }: Props) {
  const ts = (() => {
    try {
      const d = new Date(cert.timestamp);
      return d.toLocaleString();
    } catch {
      return cert.timestamp;
    }
  })();

  return (
    <div className="cert-reveal">
      <div className="relative bg-white border-2 border-emerald-700 rounded-lg overflow-hidden guilloche">
        {/* Header */}
        <div className="relative px-8 pt-8 pb-6 border-b border-emerald-100">
          <div className="flex items-start justify-between">
            <div>
              <h2 className="font-serif text-2xl font-light text-emerald-900 tracking-tight">
                Certificate of Non-Exfiltration
              </h2>
              <p className="text-xs text-emerald-600/70 mt-1 tracking-wide">
                Issued by Glassbox · Lean 4 machine-checked proof
              </p>
            </div>
            <div className="stamp-in">
              <div className="flex items-center justify-center w-14 h-14 rounded-full border-2 border-emerald-600 text-emerald-600">
                <CheckCircle size={28} strokeWidth={1.5} />
              </div>
            </div>
          </div>
        </div>

        {/* Fields */}
        <div className="px-8 py-5">
          <Hash value={cert.agent_sha256} label="Agent SHA-256" />
          <Hash value={cert.policy_sha256} label="Policy SHA-256" />
          <Hash value={cert.lean_sha256} label="Lean proof SHA-256" />
          <div className="flex items-center justify-between py-2 border-b border-emerald-100/60">
            <span className="text-xs text-emerald-700/60 uppercase tracking-wider">Lean toolchain</span>
            <span className="font-mono text-xs text-emerald-900">{cert.lean_version.replace("Lean (version ", "").replace(/,.*/, "")}</span>
          </div>
          <div className="flex items-center justify-between py-2 border-b border-emerald-100/60">
            <span className="text-xs text-emerald-700/60 uppercase tracking-wider">Issued at</span>
            <span className="font-mono text-xs text-emerald-900">{ts}</span>
          </div>
          <div className="flex items-center justify-between py-2 border-b border-emerald-100/60">
            <span className="text-xs text-emerald-700/60 uppercase tracking-wider">Operations verified</span>
            <span className="font-mono text-xs text-emerald-900">{cert.ops_count}</span>
          </div>
          <Hash value={cert.public_key} label="Signing key fingerprint" />
        </div>

        {/* Guarantees */}
        <div className="px-8 pb-5">
          <div className="bg-emerald-50/60 rounded-md p-4 space-y-2.5">
            {GUARANTEES.map((g) => (
              <div key={g.key} className="flex items-start gap-3">
                <CheckCircle size={15} className="text-emerald-600 mt-0.5 flex-shrink-0" />
                <span className="text-sm text-emerald-800">{g.label}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Actions */}
        <div className="px-8 pb-6 flex gap-3">
          <a
            href={certificateJsonUrl(runId)}
            download="certificate.json"
            className="flex items-center gap-2 text-xs border border-emerald-700/30 text-emerald-700 rounded px-3 py-2 hover:bg-emerald-50 transition-colors"
          >
            <Download size={13} /> Download certificate.json
          </a>
          <a
            href={certificatePdfUrl(runId)}
            download="certificate.pdf"
            target="_blank"
            rel="noreferrer"
            className="flex items-center gap-2 text-xs border border-emerald-700/30 text-emerald-700 rounded px-3 py-2 hover:bg-emerald-50 transition-colors"
          >
            <Download size={13} /> Download PDF
          </a>
        </div>

        {/* Disclaimer */}
        <div className="px-8 pb-6">
          <p className="text-xs text-stone-400 leading-relaxed">
            This certificate proves the agent's I/O is a subset of the declared policy, assuming the
            glassbox_sdk capability layer and the Python interpreter are sound. It does not prove
            prompt-injection resistance, termination, or correctness of the policy itself.
          </p>
        </div>
      </div>
    </div>
  );
}

import { useState } from "react";
import { Copy, Check, Terminal } from "lucide-react";

function CodeBlock({ code }: { code: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="relative group">
      <pre className="bg-stone-900 text-stone-200 text-xs font-mono p-4 rounded-lg overflow-x-auto leading-relaxed whitespace-pre">
        {code}
      </pre>
      <button
        onClick={() => {
          navigator.clipboard.writeText(code);
          setCopied(true);
          setTimeout(() => setCopied(false), 2000);
        }}
        className="absolute top-2 right-2 p-1.5 rounded text-stone-600 hover:text-stone-300 transition-colors opacity-0 group-hover:opacity-100"
        title="Copy"
      >
        {copied ? <Check size={12} className="text-emerald-400" /> : <Copy size={12} />}
      </button>
    </div>
  );
}

function Section({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <div>
        <p className="text-xs font-semibold text-stone-500 uppercase tracking-wider">{title}</p>
        {note && <p className="text-xs text-stone-400 mt-0.5 leading-relaxed">{note}</p>}
      </div>
      {children}
    </div>
  );
}

export function CLIGuide() {
  return (
    <div className="space-y-7">
      {/* Header */}
      <div className="flex items-center gap-3 pb-5 border-b border-stone-100">
        <div className="w-9 h-9 bg-stone-900 rounded-xl flex items-center justify-center flex-shrink-0">
          <Terminal size={16} className="text-emerald-400" />
        </div>
        <div>
          <h2 className="text-sm font-semibold text-stone-800">Glassbox CLI</h2>
          <p className="text-xs text-stone-400 mt-0.5">Same pipeline as Studio — runs in your terminal or CI.</p>
        </div>
      </div>

      <Section title="Install">
        <CodeBlock code="pip install glassbox" />
      </Section>

      <Section
        title="Verify an agent"
        note="Full pipeline: extract → subset check → Lean proof → certificate."
      >
        <CodeBlock code="glassbox verify agent.py --policy policy.yaml" />
        <CodeBlock
          code={`✓ Extract          2 ops found
✓ Subset           all ops route through glassbox_sdk
✓ Autoformalize    Agent/Proof.lean generated (42 lines)
✓ lake build       theorem verified by Lean kernel

Certificate → ./glassbox-cert.json`}
        />
      </Section>

      <Section
        title="Inspect I/O surface"
        note="Extract ops without running the proof. Useful for auditing before writing a policy."
      >
        <CodeBlock code="glassbox inspect agent.py" />
        <CodeBlock
          code={`kind    target                   line
──────  ───────────────────────  ────
read    ./data/input.txt           4
write   ./out/result.json          5`}
        />
      </Section>

      <Section
        title="Check a certificate"
        note="Verify the ed25519 signature. Optionally check that agent and policy match the cert."
      >
        <CodeBlock
          code={`glassbox check glassbox-cert.json \\
  --agent agent.py \\
  --policy policy.yaml`}
        />
      </Section>

      <Section
        title="Write a verifiable agent"
        note="Route all I/O through glassbox_sdk. No raw open(), requests, or subprocess."
      >
        <CodeBlock
          code={`from glassbox_sdk import Resource, read, write

def run():
    data = read(Resource("./data/input.txt"))
    write(Resource("./out/result.json"), data)`}
        />
      </Section>

      <Section title="Policy YAML">
        <CodeBlock
          code={`name: my-agent-policy
reads:
  - "./data/input.txt"
writes:
  - "./out/result.json"
fetches:
  - "https://api.example.com/v1/infer"
calls:
  - "summarizer"`}
        />
      </Section>

      {/* What gets checked */}
      <div className="bg-stone-50 border border-stone-200 rounded-xl p-4 space-y-3">
        <p className="text-xs font-semibold text-stone-600 uppercase tracking-wider">What gets checked</p>
        <ul className="space-y-1.5 text-xs text-stone-500 leading-relaxed">
          {[
            ["read(Resource(…))", "target is in the declared read-set"],
            ["write(Resource(…))", "target is in the declared write-set"],
            ["fetch(Url(…))", "URL is in the declared fetch-set"],
            ["call_tool(ToolId(…))", "tool name is in the declared call-set"],
            ["import requests / os / subprocess", "forbidden — agent is outside verifiable subset"],
          ].map(([call, desc]) => (
            <li key={call} className="flex gap-2">
              <code className="font-mono bg-white border border-stone-200 px-1 rounded text-stone-600 text-[10px] flex-shrink-0 self-start mt-0.5">
                {call}
              </code>
              <span>— {desc}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

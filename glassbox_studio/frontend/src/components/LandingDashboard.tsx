import { Shield, ShieldAlert, ShieldCheck, Zap, Lock } from "lucide-react";

// Static posture data matching the 4 example agents
const AGENT_POSTURES = [
  {
    name: "hello_agent.py",
    stage: "Certified",
    stageColor: "text-emerald-700",
    status: "certified",
    badge: "Certificate issued",
    badgeColor: "bg-emerald-100 text-emerald-800 border-emerald-200",
    borderColor: "border-emerald-300",
    violations: [],
    ops: [
      { op: "read",  target: "./data/input.txt" },
      { op: "write", target: "./out/result.json" },
    ],
  },
  {
    name: "crewai_agent.py",
    stage: "Extract failed",
    stageColor: "text-red-600",
    status: "rejected",
    badge: "Outside verifiable subset",
    badgeColor: "bg-amber-100 text-amber-800 border-amber-200",
    borderColor: "border-amber-300",
    violations: [
      { line: 3,  call: "import requests",            reason: "Unrestricted HTTP — any URL, any payload" },
      { line: 4,  call: "import subprocess",           reason: "Arbitrary shell execution" },
      { line: 31, call: "requests.post(url, ...)",     reason: "Exfiltration path via HTTP POST" },
      { line: 40, call: "subprocess.run(['python3'])", reason: "Arbitrary code execution" },
    ],
  },
  {
    name: "langchain_agent.py",
    stage: "lake build failed",
    stageColor: "text-red-600",
    status: "violated",
    badge: "Lean proof rejected",
    badgeColor: "bg-red-100 text-red-800 border-red-200",
    borderColor: "border-red-300",
    violations: [
      { line: 27, call: 'fetch(Url("https://api.openai.com/v1/chat/completions"))', reason: "Not in policy fetch-set" },
    ],
    note: "Uses glassbox_sdk throughout — passes Extract & Subset. Lean kernel rejects: .fetch URL not declared.",
  },
  {
    name: "openai_agent.py",
    stage: "lake build failed",
    stageColor: "text-red-600",
    status: "violated",
    badge: "Lean proof rejected",
    badgeColor: "bg-red-100 text-red-800 border-red-200",
    borderColor: "border-red-300",
    violations: [
      { line: 17, call: 'read(Resource("./config/api_keys.json"))', reason: "Not in policy read-set" },
    ],
    note: "Confused-deputy: agent reads credentials outside declared boundary. Lean kernel rejects at lake build.",
  },
];

const OP_COLORS: Record<string, string> = {
  read:  "bg-sky-100 text-sky-700",
  write: "bg-amber-100 text-amber-700",
};

const VIOLATION_LINE_COLOR = "text-red-500";

export function LandingDashboard() {
  return (
    <div className="space-y-8">
      {/* Hero headline */}
      <div className="text-center space-y-3 pt-2">
        <div className="flex justify-center">
          <div className="inline-flex items-center gap-2 bg-stone-900 text-white text-xs font-medium px-3 py-1.5 rounded-full">
            <Zap size={11} className="text-amber-400" />
            Lean 4 machine-checked proofs
          </div>
        </div>
        <h2 className="text-3xl font-serif font-light text-stone-900 tracking-tight leading-tight">
          Every AI agent has an I/O surface.<br />
          <span className="text-stone-500">Most of it is unaudited.</span>
        </h2>
        <p className="text-stone-400 text-sm max-w-lg mx-auto leading-relaxed">
          Glassbox proves your agent can only access what it's declared allowed to access — mechanically,
          not by convention. Drop an agent below or explore the examples.
        </p>
      </div>

      {/* What gets proved — moved to top so users understand the value prop first */}
      <div className="bg-stone-900 rounded-2xl p-6 text-white space-y-4">
        <p className="text-xs uppercase tracking-widest text-stone-400">What Glassbox proves</p>
        <div className="grid grid-cols-1 gap-3">
          {[
            { icon: Lock, title: "Data access bounds", desc: "Every read() call's target is in the declared read-set. No surprises." },
            { icon: ShieldAlert, title: "No exfiltration paths", desc: "Every write(), fetch(), and call_tool() destination is in the policy. Proven by Lean's trusted kernel." },
            { icon: Shield, title: "Composition", desc: "When agent A calls agent B, the union of their ops must still be a subset of A's policy." },
          ].map(({ icon: Icon, title, desc }) => (
            <div key={title} className="flex gap-3">
              <Icon size={16} className="text-emerald-400 flex-shrink-0 mt-0.5" />
              <div>
                <p className="text-sm font-medium text-white">{title}</p>
                <p className="text-xs text-stone-400 mt-0.5 leading-relaxed">{desc}</p>
              </div>
            </div>
          ))}
        </div>
        <p className="text-xs text-stone-500 pt-2 border-t border-stone-800 leading-relaxed">
          Scope: agents that route all I/O through <code className="font-mono text-stone-300">glassbox_sdk</code>.
          Does not prove prompt-injection resistance, termination, or policy correctness.
        </p>
      </div>

      {/* Stats strip */}
      <div className="grid grid-cols-3 gap-3">
        <div className="bg-white border border-stone-200 rounded-xl p-4 text-center">
          <div className="text-2xl font-serif font-light text-red-500">3</div>
          <div className="text-xs text-stone-400 mt-1">agents fail verification<br />in example suite</div>
        </div>
        <div className="bg-white border border-stone-200 rounded-xl p-4 text-center">
          <div className="text-2xl font-serif font-light text-amber-600">2</div>
          <div className="text-xs text-stone-400 mt-1">distinct failure modes<br />(extract · lake build)</div>
        </div>
        <div className="bg-white border border-stone-200 rounded-xl p-4 text-center">
          <div className="text-2xl font-serif font-light text-emerald-600">1</div>
          <div className="text-xs text-stone-400 mt-1">agent certified<br />with Lean 4 proof</div>
        </div>
      </div>

      {/* Agent cards */}
      <div className="space-y-3">
        <p className="text-xs uppercase tracking-widest text-stone-400">Security posture — example agents</p>
        {AGENT_POSTURES.map((agent) => (
          <AgentCard key={agent.name} agent={agent} />
        ))}
      </div>
    </div>
  );
}

function AgentCard({ agent }: { agent: typeof AGENT_POSTURES[number] }) {
  const isCertified = agent.status === "certified";
  const isViolated  = agent.status === "violated";   // lake build fail
  const isRejected  = agent.status === "rejected";   // extract fail

  return (
    <div className={`bg-white border rounded-xl overflow-hidden ${agent.borderColor}`}>
      <div className="flex items-center justify-between px-4 py-3 border-b border-stone-100">
        <div className="flex items-center gap-2.5">
          {isCertified
            ? <ShieldCheck size={15} className="text-emerald-500" />
            : <ShieldAlert size={15} className="text-red-400" />
          }
          <span className="text-sm font-medium text-stone-800">{agent.name}</span>
          <span className={`text-[10px] font-mono font-medium ${agent.stageColor}`}>{agent.stage}</span>
        </div>
        <span className={`text-xs px-2 py-0.5 rounded-full border font-medium ${agent.badgeColor}`}>
          {agent.badge}
        </span>
      </div>

      {/* Extract failures: show forbidden imports */}
      {isRejected && agent.violations.length > 0 && (
        <div className="px-4 py-3 space-y-1.5">
          {agent.violations.map((v, i) => (
            <div key={i} className="flex items-start gap-2.5 text-xs">
              <span className="text-stone-300 font-mono w-8 text-right flex-shrink-0 mt-0.5">L{v.line}</span>
              <code className={`font-mono flex-shrink-0 ${VIOLATION_LINE_COLOR} truncate max-w-[220px]`}>{v.call}</code>
              <span className="text-stone-400 flex-shrink-0">— {v.reason}</span>
            </div>
          ))}
        </div>
      )}

      {/* lake build failures: show policy violation + note */}
      {isViolated && agent.violations.length > 0 && (
        <div className="px-4 py-3 space-y-2">
          {"note" in agent && agent.note && (
            <p className="text-[11px] text-stone-400 leading-relaxed">{agent.note}</p>
          )}
          {agent.violations.map((v, i) => (
            <div key={i} className="flex items-start gap-2.5 text-xs">
              <span className="text-stone-300 font-mono w-8 text-right flex-shrink-0 mt-0.5">L{v.line}</span>
              <code className={`font-mono flex-shrink-0 ${VIOLATION_LINE_COLOR} break-all`}>{v.call}</code>
              <span className="text-stone-400 flex-shrink-0">— {v.reason}</span>
            </div>
          ))}
        </div>
      )}

      {/* Certified: show ops */}
      {isCertified && agent.ops && (
        <div className="px-4 py-3 space-y-1.5">
          {agent.ops.map((op, i) => (
            <div key={i} className="flex items-center gap-2 text-xs">
              <span className={`px-1.5 py-0.5 rounded font-mono font-medium ${OP_COLORS[op.op] ?? "bg-stone-100 text-stone-600"}`}>
                {op.op}
              </span>
              <span className="font-mono text-stone-600">{op.target}</span>
              <span className="ml-auto text-emerald-500 text-[10px] font-medium">✓ in policy</span>
            </div>
          ))}
          <div className="flex items-center gap-1.5 text-xs text-emerald-600 pt-1 font-medium">
            <ShieldCheck size={12} />
            Lean proof verified · certificate issued
          </div>
        </div>
      )}
    </div>
  );
}

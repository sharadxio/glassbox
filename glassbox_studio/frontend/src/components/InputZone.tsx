import React, { useCallback, useRef, useState } from "react";
import { Upload, FolderOpen, FileCode, ChevronDown, ChevronUp, RotateCcw } from "lucide-react";
import Editor from "@monaco-editor/react";
import { fetchExample, fetchDefaultPolicy } from "../api";

interface Props {
  onVerify: (agentSource: string, agentName: string, policyYaml: string) => void;
  disabled: boolean;
}

const DEFAULT_PASTE = `from glassbox_sdk import Resource, read, write

def run():
    data = read(Resource("./data/input.txt"))
    write(Resource("./out/result.json"), data)
`;

const EXAMPLES = [
  { agent: "hello_agent.py",     policy: "policy.yaml", label: "hello_agent — certified ✓" },
  { agent: "crewai_agent.py",    policy: "policy.yaml", label: "CrewAI agent — fails at Extract (forbidden imports)" },
  { agent: "langchain_agent.py", policy: "policy.yaml", label: "LangChain agent — fails at lake build (fetch not in policy)" },
  { agent: "openai_agent.py",    policy: "policy.yaml", label: "OpenAI agent — fails at lake build (reads outside policy)" },
];

export function InputZone({ onVerify, disabled }: Props) {
  const [tab, setTab] = useState<"upload" | "path" | "paste">("paste");
  const [agentSource, setAgentSource] = useState<string | null>(null);
  const [agentName, setAgentName] = useState("agent.py");
  const [pasteSource, setPasteSource] = useState(DEFAULT_PASTE);
  const [pathValue, setPathValue] = useState("");
  const [policyOpen, setPolicyOpen] = useState(false);
  const [policyYaml, setPolicyYaml] = useState("");
  const [defaultPolicy, setDefaultPolicy] = useState("");
  const [dragging, setDragging] = useState(false);
  const [selectedExample, setSelectedExample] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  React.useEffect(() => {
    fetchDefaultPolicy().then((y) => {
      setDefaultPolicy(y);
      setPolicyYaml(y);
    });
  }, []);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      setAgentSource(ev.target?.result as string);
      setAgentName(file.name);
      setTab("upload");
    };
    reader.readAsText(file);
  }, []);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      setAgentSource(ev.target?.result as string);
      setAgentName(file.name);
    };
    reader.readAsText(file);
  };

  const handleExampleChange = async (value: string) => {
    setSelectedExample(value);
    if (!value) return;
    const ex = EXAMPLES.find((e) => e.agent === value);
    if (!ex) return;
    const [src, pol] = await Promise.all([
      fetchExample(ex.agent),
      fetchExample(ex.policy),
    ]);
    setPasteSource(src);
    setPolicyYaml(pol);
    setAgentName(ex.agent);
    setTab("paste");
  };

  const getSource = (): { source: string; name: string } | null => {
    if (tab === "upload") return agentSource ? { source: agentSource, name: agentName } : null;
    if (tab === "path") return pathValue ? { source: pathValue, name: pathValue.split("/").pop() ?? "agent.py" } : null;
    return { source: pasteSource, name: agentName };
  };

  const handleVerify = () => {
    const src = getSource();
    if (!src) return;
    onVerify(src.source, src.name, policyYaml || defaultPolicy);
  };

  const canVerify = !disabled && (() => {
    if (tab === "upload") return agentSource != null;
    if (tab === "path") return pathValue.trim() !== "";
    return pasteSource.trim() !== "";
  })();

  return (
    <div className="space-y-3">
      {/* Example dropdown */}
      <div className="relative">
        <select
          value={selectedExample}
          onChange={(e) => handleExampleChange(e.target.value)}
          disabled={disabled}
          className="w-full appearance-none bg-white border border-stone-200 rounded-lg px-4 py-2.5 pr-9 text-sm text-stone-700 focus:outline-none focus:ring-2 focus:ring-stone-300 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
        >
          <option value="">Load an example…</option>
          {EXAMPLES.map((ex) => (
            <option key={ex.agent} value={ex.agent}>{ex.label}</option>
          ))}
        </select>
        <ChevronDown size={15} className="absolute right-3 top-1/2 -translate-y-1/2 text-stone-400 pointer-events-none" />
      </div>

      {/* Tabs */}
      <div className="flex border border-stone-200 rounded-lg overflow-hidden bg-white">
        {(["paste", "upload", "path"] as const).map((t) => {
          const icons = { upload: Upload, path: FolderOpen, paste: FileCode };
          const labels = { upload: "Upload", path: "Path", paste: "Paste" };
          const Icon = icons[t];
          return (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`flex-1 flex items-center justify-center gap-2 py-2.5 text-sm font-medium transition-colors ${
                tab === t ? "bg-stone-900 text-white" : "text-stone-500 hover:text-stone-800 hover:bg-stone-50"
              }`}
            >
              <Icon size={14} />
              {labels[t]}
            </button>
          );
        })}
      </div>

      {/* Tab content */}
      <div className="bg-white border border-stone-200 rounded-lg overflow-hidden">
        {tab === "upload" && (
          <div
            className={`flex flex-col items-center justify-center p-10 transition-colors cursor-pointer ${
              dragging ? "bg-stone-100" : "hover:bg-stone-50"
            }`}
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            onClick={() => fileRef.current?.click()}
          >
            <input ref={fileRef} type="file" accept=".py" className="hidden" onChange={handleFileChange} />
            <Upload size={28} className="text-stone-300 mb-2" />
            {agentSource ? (
              <p className="text-sm font-medium text-stone-700">{agentName}</p>
            ) : (
              <>
                <p className="text-sm text-stone-500">Drop a <code className="font-mono bg-stone-100 px-1 rounded">.py</code> file</p>
                <p className="text-xs text-stone-400 mt-1">or click to browse</p>
              </>
            )}
          </div>
        )}

        {tab === "path" && (
          <div className="p-4">
            <label className="block text-xs text-stone-500 mb-2 uppercase tracking-wide">Absolute path</label>
            <input
              type="text"
              value={pathValue}
              onChange={(e) => setPathValue(e.target.value)}
              placeholder="/Users/you/project/agent.py"
              className="w-full font-mono text-sm border border-stone-200 rounded px-3 py-2 focus:outline-none focus:ring-1 focus:ring-stone-400"
            />
          </div>
        )}

        {tab === "paste" && (
          <div className="h-56">
            <Editor
              height="100%"
              defaultLanguage="python"
              value={pasteSource}
              onChange={(v) => setPasteSource(v ?? "")}
              theme="light"
              options={{ minimap: { enabled: false }, fontSize: 13, lineNumbers: "on", scrollBeyondLastLine: false, renderLineHighlight: "none" }}
            />
          </div>
        )}
      </div>

      {/* Policy panel */}
      <div className="border border-stone-200 rounded-lg bg-white overflow-hidden">
        <button
          onClick={() => setPolicyOpen((o) => !o)}
          className="w-full flex items-center justify-between px-4 py-2.5 text-sm hover:bg-stone-50 transition-colors"
        >
          <span className="text-stone-500 text-sm">Capability policy</span>
          {policyOpen ? <ChevronUp size={14} className="text-stone-400" /> : <ChevronDown size={14} className="text-stone-400" />}
        </button>
        {policyOpen && (
          <div className="border-t border-stone-100">
            <div className="h-44">
              <Editor
                height="100%"
                defaultLanguage="yaml"
                value={policyYaml}
                onChange={(v) => setPolicyYaml(v ?? "")}
                theme="light"
                options={{ minimap: { enabled: false }, fontSize: 12, lineNumbers: "off", scrollBeyondLastLine: false }}
              />
            </div>
            <div className="flex gap-2 p-2 border-t border-stone-100">
              <button
                onClick={() => setPolicyYaml(defaultPolicy)}
                className="flex items-center gap-1 text-xs text-stone-500 hover:text-stone-700 px-2 py-1 rounded hover:bg-stone-50"
              >
                <RotateCcw size={11} /> Reset to default
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Verify button */}
      <button
        onClick={handleVerify}
        disabled={!canVerify}
        className={`w-full py-3 rounded-lg text-sm font-semibold transition-all ${
          canVerify
            ? "bg-stone-900 text-white hover:bg-stone-800 active:scale-[0.99] shadow-sm"
            : "bg-stone-100 text-stone-400 cursor-not-allowed"
        }`}
      >
        {disabled ? "Verifying…" : "Verify agent"}
      </button>
    </div>
  );
}

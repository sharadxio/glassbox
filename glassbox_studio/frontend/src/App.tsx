import { useCallback, useRef, useState } from "react";
import { InputZone } from "./components/InputZone";
import { PipelineCard, buildStages } from "./components/PipelineCard";
import { ViolationList } from "./components/ViolationList";
import { CertificateCard } from "./components/CertificateCard";
import { HistoryTable } from "./components/HistoryTable";
import { LandingDashboard } from "./components/LandingDashboard";
import { LiveLog } from "./components/LiveLog";
import { CLIGuide } from "./components/CLIGuide";
import {
  postVerify,
  streamRun,
  type StageEvent,
  type Violation,
  type Certificate,
  type Run,
} from "./api";

type RunState =
  | { phase: "idle" }
  | { phase: "running"; runId: number; stageEvents: StageEvent[]; agentName: string }
  | { phase: "violated"; runId: number; stageEvents: StageEvent[]; violations: Violation[]; agentName: string }
  | { phase: "certified"; runId: number; stageEvents: StageEvent[]; cert: Certificate }
  | { phase: "errored"; message: string };

type LeftTab = "results" | "history" | "cli";

const TAB_LABELS: Record<LeftTab, string> = {
  results: "Results",
  history: "Run history",
  cli: "CLI guide",
};

export default function App() {
  const [runState, setRunState] = useState<RunState>({ phase: "idle" });
  const [historyRefresh, setHistoryRefresh] = useState(0);
  const [leftTab, setLeftTab] = useState<LeftTab>("results");

  // Stage event queue — ensures circles animate one-by-one even when
  // the server sends several events at once (fast / already-complete runs).
  const pendingStages = useRef<StageEvent[]>([]);
  const stageTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const scheduleFlush = useCallback(() => {
    if (stageTimer.current !== null) return;
    const tick = () => {
      const event = pendingStages.current.shift();
      if (!event) { stageTimer.current = null; return; }
      setRunState((prev) => {
        if (prev.phase !== "running") return prev;
        return { ...prev, stageEvents: [...prev.stageEvents, event] };
      });
      stageTimer.current = setTimeout(tick, 300);
    };
    stageTimer.current = setTimeout(tick, 0);
  }, []);

  const flushPendingNow = useCallback((): StageEvent[] => {
    const remaining = [...pendingStages.current];
    pendingStages.current = [];
    if (stageTimer.current !== null) { clearTimeout(stageTimer.current); stageTimer.current = null; }
    return remaining;
  }, []);

  const handleVerify = useCallback(
    async (agentSource: string, agentName: string, policyYaml: string) => {
      // Reset queue for fresh run
      pendingStages.current = [];
      if (stageTimer.current !== null) { clearTimeout(stageTimer.current); stageTimer.current = null; }

      setRunState({ phase: "running", runId: -1, stageEvents: [], agentName });
      setLeftTab("results");

      try {
        const form = new FormData();
        form.append("agent_source", agentSource);
        form.append("agent_name", agentName);
        form.append("policy_yaml", policyYaml);

        const { run_id } = await postVerify(form);
        setRunState({ phase: "running", runId: run_id, stageEvents: [], agentName });

        streamRun(
          run_id,
          (event) => {
            if (event.type === "stage") {
              // Queue the event; the scheduler releases them 300 ms apart
              pendingStages.current.push(event);
              scheduleFlush();
            } else if (event.type === "violations") {
              // Flush any queued stage events immediately before the final state
              const remaining = flushPendingNow();
              setRunState((prev) => ({
                phase: "violated",
                runId: run_id,
                stageEvents: prev.phase === "running"
                  ? [...prev.stageEvents, ...remaining]
                  : [],
                violations: event.items,
                agentName,
              }));
              setHistoryRefresh((n) => n + 1);
            } else if (event.type === "certificate") {
              const remaining = flushPendingNow();
              setRunState((prev) => ({
                phase: "certified",
                runId: run_id,
                stageEvents: prev.phase === "running"
                  ? [...prev.stageEvents, ...remaining]
                  : [],
                cert: event.bundle,
              }));
              setHistoryRefresh((n) => n + 1);
            }
          },
          () => setHistoryRefresh((n) => n + 1)
        );
      } catch (err) {
        setRunState({ phase: "errored", message: String(err) });
      }
    },
    [scheduleFlush, flushPendingNow]
  );

  const handleSelectRun = useCallback((run: Run) => {
    // Synthesise stage events so pipeline circles show correct colours for historical runs
    const isRejected = run.violations.some((v) => v.severity === "rejected");
    const hasProofFail = run.violations.some((v) => v.severity === "proof-failed");

    let stageEvents: StageEvent[] = [];
    if (run.status === "certified") {
      stageEvents = [
        { stage: "extract",      status: "ok", ops: run.ops },
        { stage: "subset_check", status: "ok" },
        { stage: "emit_lean",    status: "ok" },
        { stage: "lean_proof",   status: "ok" },
      ];
    } else if (isRejected) {
      stageEvents = [{ stage: "extract", status: "fail" }];
    } else if (hasProofFail) {
      stageEvents = [
        { stage: "extract",      status: "ok", ops: run.ops },
        { stage: "subset_check", status: "ok" },
        { stage: "emit_lean",    status: "ok" },
        { stage: "lean_proof",   status: "fail" },
      ];
    } else if (run.violations.length > 0) {
      stageEvents = [
        { stage: "extract",      status: "ok", ops: run.ops },
        { stage: "subset_check", status: "fail" },
      ];
    }

    setLeftTab("results");
    if (run.status === "certified" && run.certificate) {
      setRunState({ phase: "certified", runId: run.id, stageEvents, cert: run.certificate });
    } else if (run.violations.length > 0) {
      setRunState({
        phase: "violated",
        runId: run.id,
        stageEvents,
        violations: run.violations,
        agentName: run.agent_name,
      });
    }
  }, []);

  const isRunning = runState.phase === "running" && runState.runId !== -1;
  const stageEvents =
    runState.phase !== "idle" && runState.phase !== "errored" ? runState.stageEvents : [];
  const showPipeline = runState.phase !== "idle" && runState.phase !== "errored";
  const showLog =
    runState.phase === "running" ||
    runState.phase === "violated" ||
    runState.phase === "certified";

  return (
    <div className="min-h-screen bg-stone-50">
      {/* Header */}
      <header className="border-b border-stone-200 bg-white sticky top-0 z-30">
        <div className="max-w-5xl mx-auto px-6 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <GlasswingLogo />
            <div>
              <h1 className="font-serif text-lg font-light tracking-tight text-stone-900 leading-none">
                Glassbox Studio
              </h1>
              <p className="text-[11px] text-stone-400 mt-0.5">Machine-checked non-exfiltration proofs</p>
            </div>
          </div>
          <span className="text-xs text-stone-400 font-mono bg-stone-100 px-2 py-0.5 rounded">v0</span>
        </div>
      </header>

      {/* Two-column layout */}
      <div className="max-w-5xl mx-auto px-6 py-8">
        <div className="grid grid-cols-[1fr_380px] gap-8 items-start">

          {/* Left column — tabbed */}
          <div>
            {/* Tab bar */}
            <div className="flex gap-0 border-b border-stone-200 mb-6">
              {(Object.keys(TAB_LABELS) as LeftTab[]).map((t) => (
                <button
                  key={t}
                  onClick={() => setLeftTab(t)}
                  className={`px-4 py-2.5 text-xs font-medium transition-colors border-b-2 -mb-px ${
                    leftTab === t
                      ? "border-stone-800 text-stone-800"
                      : "border-transparent text-stone-400 hover:text-stone-600"
                  }`}
                >
                  {TAB_LABELS[t]}
                </button>
              ))}
            </div>

            {/* Results tab */}
            {leftTab === "results" && (
              <div className="space-y-5">
                {runState.phase === "idle" && <LandingDashboard />}

                {showPipeline && (
                  <div className="space-y-4">
                    <PipelineCard stages={buildStages(stageEvents)} />

                    {showLog && (
                      <LiveLog stageEvents={stageEvents} phase={runState.phase} />
                    )}

                    {runState.phase === "violated" && (
                      <ViolationList
                        violations={runState.violations}
                        agentName={runState.agentName}
                        runId={runState.runId}
                      />
                    )}

                    {runState.phase === "certified" && (
                      <CertificateCard cert={runState.cert} runId={runState.runId} />
                    )}
                  </div>
                )}

                {runState.phase === "errored" && (
                  <div className="bg-red-50 border border-red-200 rounded-xl p-4 text-sm text-red-700">
                    {runState.message}
                  </div>
                )}
              </div>
            )}

            {/* History tab */}
            {leftTab === "history" && (
              <div className="bg-white border border-stone-200 rounded-xl overflow-hidden">
                <HistoryTable
                  refreshTrigger={historyRefresh}
                  onSelectRun={handleSelectRun}
                />
              </div>
            )}

            {/* CLI guide tab */}
            {leftTab === "cli" && (
              <div className="bg-white border border-stone-200 rounded-xl p-6">
                <CLIGuide />
              </div>
            )}
          </div>

          {/* Right — input panel (sticky) */}
          <div className="sticky top-20">
            <p className="text-xs uppercase tracking-widest text-stone-400 mb-3">Agent</p>
            <InputZone onVerify={handleVerify} disabled={isRunning} />
          </div>
        </div>
      </div>
    </div>
  );
}

function GlasswingLogo() {
  return (
    <svg width="32" height="26" viewBox="0 0 80 64" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path d="M40 32 C30 24, 8 18, 4 28 C0 38, 18 48, 40 40"
        stroke="#0d9488" strokeWidth="2" fill="rgba(20,184,166,0.12)" strokeLinecap="round" />
      <path d="M40 40 C24 44, 10 54, 14 60 C18 66, 36 58, 40 48"
        stroke="#0d9488" strokeWidth="2" fill="rgba(20,184,166,0.08)" strokeLinecap="round" />
      <path d="M40 32 C50 24, 72 18, 76 28 C80 38, 62 48, 40 40"
        stroke="#0d9488" strokeWidth="2" fill="rgba(20,184,166,0.12)" strokeLinecap="round" />
      <path d="M40 40 C56 44, 70 54, 66 60 C62 66, 44 58, 40 48"
        stroke="#0d9488" strokeWidth="2" fill="rgba(20,184,166,0.08)" strokeLinecap="round" />
      <line x1="40" y1="20" x2="40" y2="56" stroke="#0d9488" strokeWidth="2.5" strokeLinecap="round" />
    </svg>
  );
}

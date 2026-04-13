import { useEffect, useState } from "react";
import { CheckCircle, XCircle, Eye, Trash2 } from "lucide-react";
import { fetchRuns, clearRuns, type Run } from "../api";

interface Props {
  refreshTrigger: number;
  onSelectRun: (run: Run) => void;
}

function StatusIcon({ status }: { status: string }) {
  if (status === "certified") return <CheckCircle size={14} className="text-emerald-600" />;
  if (["violated", "rejected", "error", "timeout"].includes(status))
    return <XCircle size={14} className="text-red-500" />;
  return <span className="inline-block w-3 h-3 rounded-full bg-stone-200 animate-pulse" />;
}

function StatusLabel({ status }: { status: string }) {
  const map: Record<string, { text: string; cls: string }> = {
    certified: { text: "Certified", cls: "text-emerald-700" },
    violated: { text: "Violations", cls: "text-red-600" },
    rejected: { text: "Outside subset", cls: "text-amber-600" },
    timeout: { text: "Timeout", cls: "text-stone-500" },
    error: { text: "Error", cls: "text-stone-500" },
    running: { text: "Running…", cls: "text-stone-400" },
    pending: { text: "Pending", cls: "text-stone-400" },
  };
  const c = map[status] ?? { text: status, cls: "text-stone-400" };
  return <span className={`text-xs ${c.cls}`}>{c.text}</span>;
}

export function HistoryTable({ refreshTrigger, onSelectRun }: Props) {
  const [runs, setRuns] = useState<Run[]>([]);
  const [clearing, setClearing] = useState(false);

  const load = async () => {
    const data = await fetchRuns();
    setRuns(data);
  };

  const handleClear = async () => {
    if (!window.confirm("Delete all run history? This cannot be undone.")) return;
    setClearing(true);
    await clearRuns();
    setRuns([]);
    setClearing(false);
  };

  useEffect(() => {
    load();
  }, [refreshTrigger]);

  if (runs.length === 0) {
    return (
      <div className="text-center py-8 text-stone-400 text-sm">
        No verification runs yet.
      </div>
    );
  }

  return (
    <div>
      {/* Clear button */}
      <div className="flex justify-end px-3 py-2 border-b border-stone-100">
        <button
          onClick={handleClear}
          disabled={clearing}
          className="flex items-center gap-1.5 text-xs text-stone-400 hover:text-red-500 transition-colors disabled:opacity-50"
        >
          <Trash2 size={12} />
          {clearing ? "Clearing…" : "Clear history"}
        </button>
      </div>
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-stone-200">
            <th className="text-left py-2 px-3 text-xs uppercase tracking-wide text-stone-400 font-medium">Time</th>
            <th className="text-left py-2 px-3 text-xs uppercase tracking-wide text-stone-400 font-medium">Agent</th>
            <th className="text-left py-2 px-3 text-xs uppercase tracking-wide text-stone-400 font-medium">Policy</th>
            <th className="text-left py-2 px-3 text-xs uppercase tracking-wide text-stone-400 font-medium">Result</th>
            <th className="py-2 px-3" />
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => {
            const ts = new Date(run.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
            const date = new Date(run.created_at).toLocaleDateString([], { month: "short", day: "numeric" });
            return (
              <tr key={run.id} className="border-b border-stone-100 hover:bg-stone-50 transition-colors">
                <td className="py-2.5 px-3 text-xs text-stone-400 font-mono whitespace-nowrap">{date} {ts}</td>
                <td className="py-2.5 px-3 text-stone-700 max-w-[160px] truncate">{run.agent_name}</td>
                <td className="py-2.5 px-3 text-stone-500 text-xs">{run.policy_name}</td>
                <td className="py-2.5 px-3">
                  <div className="flex items-center gap-1.5">
                    <StatusIcon status={run.status} />
                    <StatusLabel status={run.status} />
                  </div>
                </td>
                <td className="py-2.5 px-3">
                  <button
                    onClick={() => onSelectRun(run)}
                    className="flex items-center gap-1 text-xs text-stone-400 hover:text-stone-700 transition-colors"
                  >
                    <Eye size={13} /> View
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
    </div>
  );
}

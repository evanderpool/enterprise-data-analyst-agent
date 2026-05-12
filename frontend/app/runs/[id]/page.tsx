"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, RunDetail } from "@/lib/api";
import { StepTrace } from "@/components/StepTrace";
import { SqlDisplay } from "@/components/SqlDisplay";
import { cn } from "@/lib/cn";

const STATUS_STYLES: Record<string, string> = {
  success: "bg-emerald-50 text-emerald-700 border-emerald-200",
  failed: "bg-red-50 text-red-700 border-red-200",
  blocked: "bg-amber-50 text-amber-700 border-amber-200",
};

export default function RunDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<RunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    api.runs.get(id).then(setData).catch((e) => setError(String(e)));
  }, [id]);

  if (error) return (
    <div className="max-w-3xl mx-auto">
      <p className="text-red-500 text-sm">{error}</p>
      <Link href="/runs" className="text-blue-600 hover:underline text-sm mt-2 inline-block">← Back to Runs</Link>
    </div>
  );

  if (!data) return <p className="text-slate-400 text-sm">Loading…</p>;

  const { run, steps } = data;

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex items-center gap-2 text-sm text-slate-400">
        <Link href="/runs" className="hover:text-slate-600 transition-colors">Runs</Link>
        <span>/</span>
        <span className="font-mono text-slate-600">{run.run_id.slice(0, 8)}…</span>
      </div>

      {/* Run summary card */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex items-start justify-between gap-4">
          <p className="text-base font-semibold text-slate-900 flex-1">{run.question}</p>
          <span className={cn("text-xs font-medium px-2.5 py-1 rounded-full border shrink-0", STATUS_STYLES[run.status] ?? "bg-slate-50 text-slate-500 border-slate-200")}>
            {run.status}
          </span>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 pt-2 border-t border-slate-100">
          {[
            { label: "Latency", value: run.total_latency_ms != null ? `${run.total_latency_ms.toLocaleString()} ms` : "—" },
            { label: "Cost", value: run.cost_usd != null ? `$${run.cost_usd.toFixed(5)}` : "—" },
            { label: "Input Tokens", value: run.input_tokens?.toLocaleString() ?? "—" },
            { label: "Output Tokens", value: run.output_tokens?.toLocaleString() ?? "—" },
          ].map(({ label, value }) => (
            <div key={label}>
              <p className="text-xs text-slate-400 uppercase tracking-wider font-semibold">{label}</p>
              <p className="text-sm font-semibold text-slate-800 mt-0.5">{value}</p>
            </div>
          ))}
        </div>

        <div className="grid grid-cols-2 md:grid-cols-3 gap-4 pt-2 border-t border-slate-100">
          <div>
            <p className="text-xs text-slate-400 uppercase tracking-wider font-semibold">Model</p>
            <p className="text-sm font-mono text-slate-700 mt-0.5">{run.model_used}</p>
          </div>
          <div>
            <p className="text-xs text-slate-400 uppercase tracking-wider font-semibold">Prompt Version</p>
            <p className="text-sm font-mono text-slate-700 mt-0.5">{run.prompt_version}</p>
          </div>
          <div>
            <p className="text-xs text-slate-400 uppercase tracking-wider font-semibold">Retries</p>
            <p className={cn("text-sm font-semibold mt-0.5", run.retry_count > 0 ? "text-amber-600" : "text-slate-700")}>{run.retry_count}</p>
          </div>
        </div>

        {run.tables_accessed && run.tables_accessed.length > 0 && (
          <div className="pt-2 border-t border-slate-100">
            <p className="text-xs text-slate-400 uppercase tracking-wider font-semibold mb-1.5">Tables Accessed</p>
            <div className="flex flex-wrap gap-1.5">
              {run.tables_accessed.map((t) => (
                <span key={t} className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-600 font-mono">{t}</span>
              ))}
            </div>
          </div>
        )}

        {run.error_category && (
          <div className="pt-2 border-t border-slate-100">
            <p className="text-xs text-slate-400 uppercase tracking-wider font-semibold mb-1">Error Category</p>
            <p className="text-sm text-red-600">{run.error_category}</p>
          </div>
        )}
      </div>

      {/* SQL */}
      {run.sql_generated && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <SqlDisplay
            sql={run.sql_generated}
            valid={run.sql_valid}
            tables={run.tables_accessed}
          />
        </div>
      )}

      {/* Step trace */}
      {steps.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-sm font-semibold text-slate-700 mb-3">Agent Step Trace</p>
          <StepTrace steps={steps} />
        </div>
      )}
    </div>
  );
}

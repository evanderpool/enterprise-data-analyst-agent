"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, RunListItem, RunListResponse } from "@/lib/api";
import { cn } from "@/lib/cn";

const STATUS_STYLES: Record<string, string> = {
  success: "bg-emerald-50 text-emerald-700 border-emerald-200",
  failed: "bg-red-50 text-red-700 border-red-200",
  blocked: "bg-amber-50 text-amber-700 border-amber-200",
};

export default function RunsPage() {
  const [data, setData] = useState<RunListResponse | null>(null);
  const [filter, setFilter] = useState<string>("");
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const PAGE_SIZE = 20;

  useEffect(() => {
    setLoading(true);
    setError(null);
    api.runs
      .list({ limit: PAGE_SIZE, offset: page * PAGE_SIZE, ...(filter ? { status: filter } : {}) })
      .then(setData)
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  }, [page, filter]);

  return (
    <div className="max-w-5xl mx-auto">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Runs</h2>
          <p className="text-slate-500 mt-1">Every agent run, with status and key metrics.</p>
        </div>
        <div className="flex gap-2">
          {["", "success", "failed", "blocked"].map((s) => (
            <button
              key={s}
              onClick={() => { setFilter(s); setPage(0); }}
              className={cn(
                "px-3 py-1.5 rounded-lg text-sm font-medium border transition-colors",
                filter === s
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-white text-slate-600 border-slate-200 hover:border-slate-300"
              )}
            >
              {s || "All"}
            </button>
          ))}
        </div>
      </div>

      {loading && <p className="text-slate-400 text-sm">Loading…</p>}
      {error && <p className="text-red-500 text-sm">{error}</p>}

      {data && (
        <>
          <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 border-b border-slate-200">
                <tr>
                  {["Question", "Status", "SQL Valid", "Latency", "Cost", "Tokens", "Created"].map((h) => (
                    <th key={h} className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.runs.map((run: RunListItem) => (
                  <tr key={run.run_id} className="hover:bg-slate-50 transition-colors">
                    <td className="px-4 py-3 max-w-xs">
                      <Link href={`/runs/${run.run_id}`} className="text-blue-600 hover:underline text-sm">
                        {run.question.length > 60 ? run.question.slice(0, 60) + "…" : run.question}
                      </Link>
                      <p className="text-xs text-slate-400 font-mono mt-0.5">{run.run_id.slice(0, 8)}</p>
                    </td>
                    <td className="px-4 py-3">
                      <span className={cn("text-xs font-medium px-2 py-0.5 rounded-full border", STATUS_STYLES[run.status] ?? "bg-slate-50 text-slate-500 border-slate-200")}>
                        {run.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      {run.sql_valid === true ? "✓" : run.sql_valid === false ? "✗" : "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {run.total_latency_ms != null ? `${run.total_latency_ms.toLocaleString()} ms` : "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {run.cost_usd != null ? `$${run.cost_usd.toFixed(5)}` : "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {run.input_tokens != null ? `${run.input_tokens.toLocaleString()} in` : "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400">
                      {run.created_at.slice(0, 16).replace("T", " ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between mt-4 text-sm text-slate-500">
            <span>{data.total.toLocaleString()} total runs</span>
            <div className="flex gap-2">
              <button onClick={() => setPage((p) => Math.max(0, p - 1))} disabled={page === 0} className="px-3 py-1.5 rounded-lg border border-slate-200 disabled:opacity-40 hover:bg-white">‹ Prev</button>
              <span className="px-3 py-1.5">Page {page + 1}</span>
              <button onClick={() => setPage((p) => p + 1)} disabled={(page + 1) * PAGE_SIZE >= data.total} className="px-3 py-1.5 rounded-lg border border-slate-200 disabled:opacity-40 hover:bg-white">Next ›</button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

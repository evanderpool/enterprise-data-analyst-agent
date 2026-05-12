"use client";

import { useEffect, useState } from "react";
import { api, GovernanceResponse } from "@/lib/api";
import { cn } from "@/lib/cn";

export default function GovernancePage() {
  const [data, setData] = useState<GovernanceResponse | null>(null);
  const [blockedOnly, setBlockedOnly] = useState(false);
  const [page, setPage] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const PAGE_SIZE = 50;

  useEffect(() => {
    setData(null);
    api.governance
      .get({ limit: PAGE_SIZE, offset: page * PAGE_SIZE, blocked_only: blockedOnly })
      .then(setData)
      .catch((e) => setError(String(e)));
  }, [page, blockedOnly]);

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Governance / Audit Log</h2>
          <p className="text-slate-500 mt-1">Every query attempt — including blocked operations.</p>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-sm text-slate-500">Blocked only</span>
          <button
            onClick={() => { setBlockedOnly((b) => !b); setPage(0); }}
            className={cn(
              "relative inline-flex h-6 w-11 items-center rounded-full transition-colors",
              blockedOnly ? "bg-blue-600" : "bg-slate-200"
            )}
          >
            <span className={cn("inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform", blockedOnly ? "translate-x-6" : "translate-x-1")} />
          </button>
        </div>
      </div>

      {error && <p className="text-red-500 text-sm">{error}</p>}
      {!data && !error && <p className="text-slate-400 text-sm">Loading…</p>}

      {data && (
        <>
          <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 border-b border-slate-200">
                <tr>
                  {["Question", "Status", "SQL Valid", "Tables", "Model", "Retries", "Created"].map((h) => (
                    <th key={h} className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.entries.map((entry, i) => (
                  <tr key={i} className={cn("hover:bg-slate-50 transition-colors", entry.is_blocked && "bg-red-50 hover:bg-red-50")}>
                    <td className="px-4 py-3 max-w-xs">
                      <p className="text-slate-800 text-sm truncate">{entry.question}</p>
                      {entry.run_id && (
                        <p className="text-xs text-slate-400 font-mono mt-0.5">{entry.run_id.slice(0, 8)}</p>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span className={cn(
                        "text-xs font-medium px-2 py-0.5 rounded-full border",
                        entry.status === "success" ? "bg-emerald-50 text-emerald-700 border-emerald-200" :
                        entry.status === "blocked" ? "bg-red-50 text-red-700 border-red-200" :
                        "bg-amber-50 text-amber-700 border-amber-200"
                      )}>
                        {entry.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs text-center">
                      {entry.sql_valid === true ? <span className="text-emerald-600">✓</span> :
                       entry.sql_valid === false ? <span className="text-red-500">✗</span> : "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500 max-w-[140px] truncate">
                      {entry.tables_accessed?.join(", ") ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-xs font-mono text-slate-500">
                      {entry.model_used ? entry.model_used.replace("claude-", "") : "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-center text-slate-500">
                      {entry.retry_count > 0 ? <span className="text-amber-600 font-medium">{entry.retry_count}</span> : "0"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400">
                      {entry.created_at.slice(0, 16).replace("T", " ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between text-sm text-slate-500">
            <span>{data.total.toLocaleString()} total entries</span>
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

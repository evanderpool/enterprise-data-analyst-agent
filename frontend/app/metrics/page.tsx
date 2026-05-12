"use client";

import { useEffect, useState } from "react";
import { api, MetricsResponse } from "@/lib/api";
import { AgentChart } from "@/components/AgentChart";

function StatCard({ label, value, sub }: { label: string; value: string | number; sub?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">{label}</p>
      <p className="text-2xl font-bold text-slate-900 mt-1">{value}</p>
      {sub && <p className="text-xs text-slate-400 mt-0.5">{sub}</p>}
    </div>
  );
}

export default function MetricsPage() {
  const [data, setData] = useState<MetricsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.metrics.get().then(setData).catch((e) => setError(String(e)));
  }, []);

  if (error) return <p className="text-red-500 text-sm">{error}</p>;
  if (!data) return <p className="text-slate-400 text-sm">Loading…</p>;

  const pct = (n: number) => `${(n * 100).toFixed(1)}%`;

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">Metrics</h2>
        <p className="text-slate-500 mt-1">Aggregate performance across all agent runs.</p>
      </div>

      {/* Totals */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard label="Total Questions" value={data.totals.questions.toLocaleString()} />
        <StatCard label="Success" value={data.totals.success.toLocaleString()} sub={pct(data.rates.overall_success_rate)} />
        <StatCard label="Failed" value={data.totals.failed.toLocaleString()} />
        <StatCard label="Blocked" value={data.totals.blocked.toLocaleString()} />
      </div>

      {/* Rates & Averages */}
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        <StatCard label="SQL Success Rate" value={pct(data.rates.sql_success_rate)} />
        <StatCard label="Execution Success Rate" value={pct(data.rates.execution_success_rate)} />
        <StatCard label="Avg Latency" value={`${data.averages.latency_ms.toFixed(0)} ms`} />
        <StatCard label="Avg Cost / Run" value={`$${data.averages.cost_usd.toFixed(5)}`} />
        <StatCard label="Avg Input Tokens" value={data.averages.input_tokens.toFixed(0)} />
        <StatCard label="Avg Retry Count" value={data.averages.retry_count.toFixed(2)} />
      </div>

      {/* Charts row */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {data.daily_volume.length > 0 && (
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-sm font-semibold text-slate-700 mb-3">Daily Question Volume (30 days)</p>
            <AgentChart
              type="line"
              data={data.daily_volume}
              x_key="date"
              y_key="count"
              title=""
            />
          </div>
        )}
        {data.table_frequency.length > 0 && (
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-sm font-semibold text-slate-700 mb-3">Most Queried Tables</p>
            <AgentChart
              type="bar"
              data={data.table_frequency}
              x_key="table"
              y_key="count"
              title=""
            />
          </div>
        )}
      </div>

      {/* Failure categories */}
      {data.failure_categories.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-sm font-semibold text-slate-700 mb-3">Failure Categories</p>
          <div className="space-y-2">
            {data.failure_categories.map(({ category, count }) => (
              <div key={category} className="flex items-center gap-3">
                <span className="text-sm text-slate-600 w-52 shrink-0">{category}</span>
                <div className="flex-1 h-2 rounded-full bg-slate-100 overflow-hidden">
                  <div
                    className="h-full bg-red-400 rounded-full"
                    style={{ width: `${(count / data.totals.failed) * 100}%` }}
                  />
                </div>
                <span className="text-xs text-slate-400 w-8 text-right">{count}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

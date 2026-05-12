"use client";

import { useEffect, useState } from "react";
import { api, CostResponse } from "@/lib/api";
import { AgentChart } from "@/components/AgentChart";

function StatCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">{label}</p>
      <p className="text-2xl font-bold text-slate-900 mt-1">{value}</p>
      {sub && <p className="text-xs text-slate-400 mt-0.5">{sub}</p>}
    </div>
  );
}

export default function CostPage() {
  const [data, setData] = useState<CostResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.cost.get().then(setData).catch((e) => setError(String(e)));
  }, []);

  if (error) return <p className="text-red-500 text-sm">{error}</p>;
  if (!data) return <p className="text-slate-400 text-sm">Loading…</p>;

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">Cost Center</h2>
        <p className="text-slate-500 mt-1">Token and dollar cost breakdown by model, step, and day.</p>
      </div>

      {/* Summary cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <StatCard label="Total Spend" value={`$${data.total_usd.toFixed(4)}`} />
        <StatCard label="Monthly Projection" value={`$${data.monthly_projected_usd.toFixed(4)}`} sub="based on daily avg" />
        <StatCard label="Retry Waste" value={`$${data.retry_waste_usd.toFixed(4)}`} sub="cost from runs with retries" />
      </div>

      {/* Daily spend chart */}
      {data.daily.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-sm font-semibold text-slate-700 mb-3">Daily Spend ($)</p>
          <AgentChart
            type="line"
            data={data.daily}
            x_key="date"
            y_key="cost_usd"
            title=""
          />
        </div>
      )}

      {/* By model */}
      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm">
        <div className="px-5 py-3 border-b border-slate-100">
          <p className="text-sm font-semibold text-slate-700">Cost by Model</p>
        </div>
        <table className="w-full text-sm">
          <thead className="bg-slate-50 border-b border-slate-100">
            <tr>
              {["Model", "Total Cost", "Calls", "Input Tokens", "Output Tokens"].map((h) => (
                <th key={h} className="px-5 py-2.5 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-50">
            {data.by_model.map((row) => (
              <tr key={row.model} className="hover:bg-slate-50">
                <td className="px-5 py-3 font-mono text-xs text-slate-700">{row.model}</td>
                <td className="px-5 py-3 text-slate-700">${row.cost_usd.toFixed(5)}</td>
                <td className="px-5 py-3 text-slate-600">{row.calls.toLocaleString()}</td>
                <td className="px-5 py-3 text-slate-600">{row.input_tokens.toLocaleString()}</td>
                <td className="px-5 py-3 text-slate-600">{row.output_tokens.toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* By step */}
      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm">
        <div className="px-5 py-3 border-b border-slate-100">
          <p className="text-sm font-semibold text-slate-700">Cost by Step</p>
        </div>
        <table className="w-full text-sm">
          <thead className="bg-slate-50 border-b border-slate-100">
            <tr>
              {["Step", "Total Cost", "Calls", "Input Tokens", "Output Tokens"].map((h) => (
                <th key={h} className="px-5 py-2.5 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-50">
            {data.by_step.map((row) => (
              <tr key={row.step} className="hover:bg-slate-50">
                <td className="px-5 py-3 text-slate-700">{row.step}</td>
                <td className="px-5 py-3 text-slate-700">${row.cost_usd.toFixed(5)}</td>
                <td className="px-5 py-3 text-slate-600">{row.calls.toLocaleString()}</td>
                <td className="px-5 py-3 text-slate-600">{row.input_tokens.toLocaleString()}</td>
                <td className="px-5 py-3 text-slate-600">{row.output_tokens.toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

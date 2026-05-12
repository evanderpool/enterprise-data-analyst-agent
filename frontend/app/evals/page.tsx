"use client";

import { useEffect, useState, useCallback } from "react";
import { api, EvalCase, EvalResultItem } from "@/lib/api";
import { cn } from "@/lib/cn";

interface EvalRun {
  eval_run_id: string;
  created_at: string;
  total: number;
  passed: number;
  failed: number;
}

export default function EvalsPage() {
  const [cases, setCases] = useState<EvalCase[]>([]);
  const [runs, setRuns] = useState<EvalRun[]>([]);
  const [results, setResults] = useState<EvalResultItem[]>([]);
  const [aggregate, setAggregate] = useState<Record<string, number>>({});
  const [selectedRun, setSelectedRun] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadRuns = useCallback(() => {
    api.evals.runs().then((r) => {
      setRuns(r.runs ?? []);
      if (r.runs?.length > 0 && !selectedRun) {
        setSelectedRun(r.runs[0].eval_run_id);
      }
    }).catch((e) => setError(String(e)));
  }, [selectedRun]);

  useEffect(() => {
    api.evals.cases().then((r) => setCases(r.cases ?? [])).catch((e) => setError(String(e)));
    loadRuns();
  }, []);

  useEffect(() => {
    if (!selectedRun) return;
    api.evals.results(selectedRun).then((r) => {
      setResults(r.results ?? []);
      setAggregate(r.aggregate ?? {});
    }).catch((e) => setError(String(e)));
  }, [selectedRun]);

  const runAll = async () => {
    setRunning(true);
    setError(null);
    try {
      await api.evals.run([]);
      await new Promise((r) => setTimeout(r, 2000));
      loadRuns();
    } catch (e) {
      setError(String(e));
    } finally {
      setRunning(false);
    }
  };

  const resultsByCase = Object.fromEntries(results.map((r) => [r.eval_case_id, r]));

  const DIFF_COLORS: Record<string, string> = {
    easy: "bg-emerald-50 text-emerald-700",
    medium: "bg-amber-50 text-amber-700",
    hard: "bg-red-50 text-red-700",
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Evals</h2>
          <p className="text-slate-500 mt-1">Benchmark — 50 questions across 5 categories.</p>
        </div>
        <button
          onClick={runAll}
          disabled={running}
          className="px-4 py-2 rounded-lg bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 disabled:opacity-50 transition-colors"
        >
          {running ? "Running…" : "Run All Evals"}
        </button>
      </div>

      {error && <p className="text-red-500 text-sm">{error}</p>}

      {/* Aggregate scores */}
      {Object.keys(aggregate).length > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[
            { key: "pass_rate", label: "Pass Rate" },
            { key: "avg_sql_correctness", label: "Avg SQL Correctness" },
            { key: "avg_faithfulness", label: "Avg Faithfulness" },
            { key: "avg_hallucination_risk", label: "Avg Hallucination Risk" },
          ].map(({ key, label }) => (
            aggregate[key] != null && (
              <div key={key} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">{label}</p>
                <p className="text-xl font-bold text-slate-900 mt-1">
                  {(aggregate[key] * 100).toFixed(1)}%
                </p>
              </div>
            )
          ))}
        </div>
      )}

      {/* Eval run selector */}
      {runs.length > 0 && (
        <div className="flex items-center gap-3">
          <span className="text-sm text-slate-500">Viewing run:</span>
          <select
            value={selectedRun ?? ""}
            onChange={(e) => setSelectedRun(e.target.value)}
            className="text-sm border border-slate-200 rounded-lg px-3 py-1.5 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {runs.map((r) => (
              <option key={r.eval_run_id} value={r.eval_run_id}>
                {r.created_at.slice(0, 16).replace("T", " ")} — {r.passed}/{r.total} passed
              </option>
            ))}
          </select>
        </div>
      )}

      {/* Cases table */}
      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 border-b border-slate-200">
            <tr>
              {["#", "Question", "Category", "Difficulty", "Pass/Fail", "SQL Score", "Faithfulness", "Hall. Risk"].map((h) => (
                <th key={h} className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {cases.map((c) => {
              const result = resultsByCase[c.id];
              const passed = result?.pass_fail === "pass";
              return (
                <tr key={c.id} className="hover:bg-slate-50 transition-colors">
                  <td className="px-4 py-3 text-xs text-slate-400">{c.id}</td>
                  <td className="px-4 py-3 max-w-xs">
                    <p className="text-slate-700 text-sm truncate" title={c.question}>{c.question}</p>
                  </td>
                  <td className="px-4 py-3">
                    <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-600 capitalize">{c.category}</span>
                  </td>
                  <td className="px-4 py-3">
                    <span className={cn("text-xs px-2 py-0.5 rounded font-medium capitalize", DIFF_COLORS[c.difficulty] ?? "bg-slate-50 text-slate-500")}>
                      {c.difficulty}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    {result ? (
                      <span className={cn("text-xs font-semibold", passed ? "text-emerald-600" : "text-red-500")}>
                        {passed ? "PASS" : "FAIL"}
                      </span>
                    ) : <span className="text-xs text-slate-300">—</span>}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {result?.sql_correctness != null ? `${(result.sql_correctness * 100).toFixed(0)}%` : "—"}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {result?.answer_faithfulness != null ? `${(result.answer_faithfulness * 100).toFixed(0)}%` : "—"}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {result?.hallucination_risk != null ? (
                      <span className={result.hallucination_risk > 0.5 ? "text-red-500" : ""}>
                        {(result.hallucination_risk * 100).toFixed(0)}%
                      </span>
                    ) : "—"}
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

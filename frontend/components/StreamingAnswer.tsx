"use client";

import { useState, useCallback } from "react";
import { openAskStream, SqlEvent, ResultEvent, SummaryEvent, ChartEvent, DoneEvent } from "@/lib/stream";
import { SqlDisplay } from "./SqlDisplay";
import { ResultTable } from "./ResultTable";
import { AgentChart } from "./AgentChart";
import { LiveStepTrace } from "./StepTrace";
import { cn } from "@/lib/cn";
import Link from "next/link";

interface AnswerState {
  completedSteps: string[];
  currentStep?: string;
  sql?: SqlEvent;
  result?: ResultEvent;
  summary?: SummaryEvent;
  chart?: ChartEvent;
  done?: DoneEvent;
  error?: string;
  running: boolean;
}

const EXAMPLE_QUESTIONS = [
  "What was total revenue last quarter?",
  "Who are our top 10 customers by lifetime value?",
  "Which products are below reorder level?",
  "Show monthly revenue trend for the past 12 months",
  "Which sales reps are above quota?",
];

export function StreamingAnswer() {
  const [question, setQuestion] = useState("");
  const [state, setState] = useState<AnswerState>({ completedSteps: [], running: false });
  const [cancelFn, setCancelFn] = useState<(() => void) | null>(null);

  const handleSubmit = useCallback(() => {
    if (!question.trim() || state.running) return;

    setState({ completedSteps: [], running: true });

    const cancel = openAskStream(question.trim(), {
      onStep: (e) =>
        setState((s) => ({
          ...s,
          completedSteps: [...s.completedSteps, e.step_name],
          currentStep: e.step_name,
        })),
      onSql: (e) => setState((s) => ({ ...s, sql: e })),
      onResult: (e) => setState((s) => ({ ...s, result: e })),
      onSummary: (e) => setState((s) => ({ ...s, summary: e })),
      onChart: (e) => setState((s) => ({ ...s, chart: e })),
      onDone: (e) => setState((s) => ({ ...s, done: e, running: false, currentStep: undefined })),
      onError: (e) => setState((s) => ({ ...s, error: e.message, running: false, currentStep: undefined })),
    });

    setCancelFn(() => cancel);
  }, [question, state.running]);

  const reset = () => {
    cancelFn?.();
    setQuestion("");
    setState({ completedSteps: [], running: false });
    setCancelFn(null);
  };

  return (
    <div className="space-y-6">
      {/* Input */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <label className="block text-sm font-semibold text-slate-700 mb-2">Ask a business question</label>
        <div className="flex gap-2">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleSubmit()}
            placeholder="e.g. What was total revenue last quarter?"
            disabled={state.running}
            className="flex-1 rounded-lg border border-slate-200 px-4 py-2.5 text-sm placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent disabled:bg-slate-50"
          />
          {state.running ? (
            <button
              onClick={reset}
              className="px-4 py-2.5 rounded-lg bg-slate-100 text-slate-600 text-sm font-medium hover:bg-slate-200 transition-colors"
            >
              Cancel
            </button>
          ) : (
            <button
              onClick={handleSubmit}
              disabled={!question.trim()}
              className="px-5 py-2.5 rounded-lg bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              Ask
            </button>
          )}
        </div>
        <div className="flex flex-wrap gap-2 mt-3">
          {EXAMPLE_QUESTIONS.map((q) => (
            <button
              key={q}
              onClick={() => setQuestion(q)}
              disabled={state.running}
              className="text-xs px-2.5 py-1 rounded-full border border-slate-200 text-slate-500 hover:border-blue-300 hover:text-blue-600 transition-colors disabled:opacity-40"
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      {/* Step progress */}
      {(state.running || state.completedSteps.length > 0) && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3">Agent Pipeline</p>
          <LiveStepTrace completedSteps={state.completedSteps} currentStep={state.currentStep} />
        </div>
      )}

      {/* Error */}
      {state.error && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4">
          <p className="text-sm font-semibold text-red-700">Error</p>
          <p className="text-sm text-red-600 mt-1">{state.error}</p>
        </div>
      )}

      {/* SQL */}
      {state.sql && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <SqlDisplay
            sql={state.sql.sql}
            valid={state.sql.valid}
            reason={state.sql.reason}
            tables={state.sql.tables_accessed}
          />
        </div>
      )}

      {/* Summary */}
      {state.summary && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Executive Summary</p>
            <span className="text-xs text-slate-400">
              Confidence: {Math.round((state.summary.confidence ?? 0) * 100)}%
            </span>
          </div>
          <p className="text-base text-slate-800 leading-relaxed">{state.summary.text}</p>
        </div>
      )}

      {/* Chart */}
      {state.chart && state.result && state.result.rows.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <AgentChart
            type={state.chart.type}
            data={state.result.rows.map((row) =>
              Object.fromEntries(state.result!.columns.map((col, i) => [col, row[i]]))
            )}
            x_key={state.chart.x_key}
            y_key={state.chart.y_key}
            title={state.chart.title}
          />
        </div>
      )}

      {/* Result table */}
      {state.result && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3">
            Query Results — {state.result.row_count.toLocaleString()} rows in {state.result.execution_time_ms} ms
          </p>
          <ResultTable columns={state.result.columns} rows={state.result.rows} />
        </div>
      )}

      {/* Done footer */}
      {state.done && (
        <div className="rounded-xl border border-slate-100 bg-slate-50 p-4 flex flex-wrap items-center gap-4 text-xs text-slate-500">
          <span>Run ID: <Link href={`/runs/${state.done.run_id}`} className="text-blue-600 hover:underline font-mono">{state.done.run_id.slice(0, 8)}…</Link></span>
          <span>{state.done.total_latency_ms.toLocaleString()} ms</span>
          <span>{state.done.input_tokens.toLocaleString()} in / {state.done.output_tokens.toLocaleString()} out tokens</span>
          <span>${state.done.cost_usd.toFixed(5)}</span>
          {state.done.retry_count > 0 && <span className="text-amber-600">{state.done.retry_count} retries</span>}
        </div>
      )}
    </div>
  );
}

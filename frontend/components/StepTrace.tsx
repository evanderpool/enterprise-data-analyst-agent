"use client";

import { cn } from "@/lib/cn";
import { StepDetail } from "@/lib/api";

const STEP_LABELS: Record<string, string> = {
  receive_question: "Receive Question",
  inspect_schema: "Inspect Schema",
  select_tables: "Select Tables",
  generate_sql: "Generate SQL",
  validate_sql: "Validate SQL",
  execute_query: "Execute Query",
  generate_summary: "Generate Summary",
  recommend_chart: "Recommend Chart",
  log_and_finalize: "Finalize & Log",
};

interface StepTraceProps {
  steps: StepDetail[];
}

export function StepTrace({ steps }: StepTraceProps) {
  return (
    <div className="space-y-2">
      {steps.map((step, i) => (
        <div
          key={i}
          className="flex items-start gap-3 p-3 rounded-lg border border-slate-100 bg-white"
        >
          <div className="flex-shrink-0 mt-0.5">
            <span
              className={cn(
                "flex items-center justify-center w-6 h-6 rounded-full text-xs font-semibold",
                step.status === "completed"
                  ? "bg-emerald-100 text-emerald-700"
                  : step.status === "failed"
                  ? "bg-red-100 text-red-700"
                  : "bg-slate-100 text-slate-500"
              )}
            >
              {step.step_order}
            </span>
          </div>
          <div className="flex-1 min-w-0">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-medium text-slate-800">
                {STEP_LABELS[step.step_name] ?? step.step_name}
              </span>
              <span
                className={cn(
                  "text-xs font-medium px-1.5 py-0.5 rounded",
                  step.status === "completed"
                    ? "bg-emerald-50 text-emerald-600"
                    : step.status === "failed"
                    ? "bg-red-50 text-red-600"
                    : "bg-slate-50 text-slate-500"
                )}
              >
                {step.status}
              </span>
            </div>
            <div className="flex items-center gap-4 mt-1 text-xs text-slate-400">
              {step.latency_ms !== undefined && (
                <span>{step.latency_ms.toLocaleString()} ms</span>
              )}
              {(step.input_tokens > 0 || step.output_tokens > 0) && (
                <span>
                  {step.input_tokens.toLocaleString()} in / {step.output_tokens.toLocaleString()} out tokens
                </span>
              )}
              {step.model_used && (
                <span className="font-mono">{step.model_used.replace("claude-", "")}</span>
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

// Lightweight version for live streaming — shows step names as they complete
interface LiveStepProps {
  completedSteps: string[];
  currentStep?: string;
}

export function LiveStepTrace({ completedSteps, currentStep }: LiveStepProps) {
  const allSteps = Object.keys(STEP_LABELS);

  return (
    <div className="flex flex-wrap gap-2">
      {allSteps.map((key) => {
        const done = completedSteps.includes(key);
        const active = currentStep === key;
        return (
          <span
            key={key}
            className={cn(
              "text-xs px-2 py-1 rounded-full border transition-all",
              done
                ? "bg-emerald-50 border-emerald-200 text-emerald-700"
                : active
                ? "bg-blue-50 border-blue-200 text-blue-700 animate-pulse"
                : "bg-slate-50 border-slate-200 text-slate-400"
            )}
          >
            {STEP_LABELS[key] ?? key}
          </span>
        );
      })}
    </div>
  );
}

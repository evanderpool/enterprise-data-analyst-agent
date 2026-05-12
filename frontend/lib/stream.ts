"use client";

import { BASE, API_KEY } from "./api";

export interface StepEvent { step_name: string; status: string; elapsed_ms: number }
export interface SqlEvent { sql: string; valid: boolean; tables_accessed: string[]; reason?: string }
export interface ResultEvent { columns: string[]; rows: unknown[][]; row_count: number; execution_time_ms: number }
export interface SummaryEvent { text: string; confidence: number }
export interface ChartEvent { type: string; x_key: string; y_key: string; title: string }
export interface DoneEvent { run_id: string; total_latency_ms: number; input_tokens: number; output_tokens: number; cost_usd: number; retry_count: number }
export interface ErrorEvent { message: string; step: string; run_id: string }

export interface StreamCallbacks {
  onStep?: (e: StepEvent) => void;
  onSql?: (e: SqlEvent) => void;
  onResult?: (e: ResultEvent) => void;
  onSummary?: (e: SummaryEvent) => void;
  onChart?: (e: ChartEvent) => void;
  onDone?: (e: DoneEvent) => void;
  onError?: (e: ErrorEvent) => void;
}

export function openAskStream(question: string, callbacks: StreamCallbacks): () => void {
  const controller = new AbortController();

  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (API_KEY) headers["X-API-Key"] = API_KEY;

  fetch(`${BASE}/api/ask`, {
    method: "POST",
    headers,
    body: JSON.stringify({ question, stream: true }),
    signal: controller.signal,
  })
    .then(async (res) => {
      if (!res.ok || !res.body) {
        callbacks.onError?.({ message: `${res.status} ${res.statusText}`, step: "request", run_id: "" });
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const chunks = buffer.split("\n\n");
        buffer = chunks.pop() ?? "";

        for (const chunk of chunks) {
          if (!chunk.trim()) continue;

          let eventType = "message";
          let dataLine = "";

          for (const line of chunk.split("\n")) {
            if (line.startsWith("event:")) eventType = line.slice(6).trim();
            else if (line.startsWith("data:")) dataLine = line.slice(5).trim();
          }

          if (!dataLine) continue;

          try {
            const parsed = JSON.parse(dataLine);
            switch (eventType) {
              case "step":    callbacks.onStep?.(parsed);    break;
              case "sql":     callbacks.onSql?.(parsed);     break;
              case "result":  callbacks.onResult?.(parsed);  break;
              case "summary": callbacks.onSummary?.(parsed); break;
              case "chart":   callbacks.onChart?.(parsed);   break;
              case "done":    callbacks.onDone?.(parsed);    break;
              case "error":   callbacks.onError?.(parsed);   break;
            }
          } catch {
            // malformed SSE chunk — skip
          }
        }
      }
    })
    .catch((err) => {
      if (err.name !== "AbortError") {
        callbacks.onError?.({ message: String(err), step: "network", run_id: "" });
      }
    });

  return () => controller.abort();
}

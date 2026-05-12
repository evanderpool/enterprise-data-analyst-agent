"use client";

import dynamic from "next/dynamic";
import { cn } from "@/lib/cn";

const MonacoEditor = dynamic(() => import("@monaco-editor/react"), { ssr: false });

interface SqlDisplayProps {
  sql: string;
  valid?: boolean;
  reason?: string;
  tables?: string[];
}

export function SqlDisplay({ sql, valid, reason, tables }: SqlDisplayProps) {
  return (
    <div className="rounded-lg border border-slate-200 overflow-hidden">
      <div className="flex items-center justify-between px-4 py-2 bg-slate-50 border-b border-slate-200">
        <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">Generated SQL</span>
        <div className="flex items-center gap-2">
          {tables && tables.length > 0 && (
            <span className="text-xs text-slate-400">
              Tables: {tables.join(", ")}
            </span>
          )}
          {valid !== undefined && (
            <span
              className={cn(
                "inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full",
                valid
                  ? "bg-emerald-100 text-emerald-700"
                  : "bg-red-100 text-red-700"
              )}
            >
              <span className={cn("w-1.5 h-1.5 rounded-full", valid ? "bg-emerald-500" : "bg-red-500")} />
              {valid ? "VALID" : "BLOCKED"}
            </span>
          )}
        </div>
      </div>
      {reason && !valid && (
        <div className="px-4 py-2 bg-red-50 border-b border-red-100 text-xs text-red-600">
          {reason}
        </div>
      )}
      <div className="h-40">
        <MonacoEditor
          value={sql}
          language="sql"
          theme="vs"
          options={{
            readOnly: true,
            minimap: { enabled: false },
            scrollBeyondLastLine: false,
            fontSize: 13,
            lineNumbers: "off",
            padding: { top: 8, bottom: 8 },
            scrollbar: { vertical: "auto", horizontal: "auto" },
          }}
        />
      </div>
    </div>
  );
}

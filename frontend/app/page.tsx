import { StreamingAnswer } from "@/components/StreamingAnswer";

export default function AskPage() {
  return (
    <div className="max-w-3xl mx-auto">
      <div className="mb-8">
        <h2 className="text-2xl font-bold text-slate-900">Ask a Question</h2>
        <p className="text-slate-500 mt-1">
          Type a business question in plain English. The agent generates validated SQL, runs it, and returns a chart, table, and executive summary.
        </p>
      </div>
      <StreamingAnswer />
    </div>
  );
}

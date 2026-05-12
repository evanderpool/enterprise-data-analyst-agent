"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/cn";

const NAV_ITEMS = [
  { href: "/", label: "Ask", icon: "✦" },
  { href: "/runs", label: "Runs", icon: "⊟" },
  { href: "/metrics", label: "Metrics", icon: "◈" },
  { href: "/evals", label: "Evals", icon: "◉" },
  { href: "/cost", label: "Cost", icon: "◎" },
  { href: "/governance", label: "Governance", icon: "⊛" },
];

export function Nav() {
  const pathname = usePathname();

  return (
    <aside className="fixed inset-y-0 left-0 w-56 bg-slate-900 flex flex-col z-10">
      <div className="px-5 py-5 border-b border-slate-800">
        <p className="text-xs font-semibold text-slate-500 uppercase tracking-widest mb-0.5">Enterprise</p>
        <h1 className="text-base font-bold text-white leading-tight">Data Analyst<br />Agent</h1>
      </div>
      <nav className="flex-1 py-4 px-3 space-y-0.5">
        {NAV_ITEMS.map(({ href, label, icon }) => {
          const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors",
                active
                  ? "bg-blue-600 text-white"
                  : "text-slate-400 hover:text-white hover:bg-slate-800"
              )}
            >
              <span className="text-base leading-none">{icon}</span>
              {label}
            </Link>
          );
        })}
      </nav>
      <div className="px-5 py-4 border-t border-slate-800">
        <p className="text-xs text-slate-500">v1.0.0 · Claude Haiku</p>
      </div>
    </aside>
  );
}

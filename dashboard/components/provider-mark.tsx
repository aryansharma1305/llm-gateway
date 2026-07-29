import Image from "next/image";
import type { ProviderName } from "@/lib/types";

const marks: Record<ProviderName, { label: string; icon: string; className: string }> = {
  openai: { label: "OpenAI", icon: "/providers/openai.svg", className: "bg-emerald-50" },
  anthropic: { label: "Anthropic", icon: "/providers/anthropic.png", className: "bg-stone-100" },
  gemini: { label: "Gemini", icon: "/providers/gemini.svg", className: "bg-blue-50" },
  groq: { label: "Groq", icon: "/providers/groq.svg", className: "bg-orange-50" },
};

export function ProviderMark({ provider, showName = true }: { provider: string; showName?: boolean }) {
  const key = provider.toLowerCase() as ProviderName;
  const config = marks[key];
  return (
    <span className="inline-flex min-w-0 items-center gap-2">
      <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-md text-xs font-bold ${config?.className ?? "bg-slate-100 text-slate-700"}`} aria-hidden="true">
        {config ? <Image src={config.icon} alt="" width={16} height={16} className="h-4 w-4 object-contain" /> : provider.slice(0, 1).toUpperCase()}
      </span>
      {showName ? <span className="truncate font-medium text-slate-800">{config?.label ?? provider}</span> : null}
    </span>
  );
}

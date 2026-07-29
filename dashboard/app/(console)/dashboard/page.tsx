"use client";

import Link from "next/link";
import { ArrowRight, CircleCheck, Clock3, Coins, DatabaseZap, Gauge, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { RequestVolumeChart } from "@/components/charts/request-volume";
import { PageHeader } from "@/components/page-header";
import { ProviderMark } from "@/components/provider-mark";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { apiRequest } from "@/lib/api";
import { formatMoney, formatNumber } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { DashboardSummary } from "@/lib/types";

export default function OverviewPage() {
  const { session, organizationId } = useSession();
  const [days, setDays] = useState(7);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    setError("");
    try {
      setSummary(await apiRequest<DashboardSummary>(session.access_token, `/orgs/${organizationId}/dashboard-summary?days=${days}`));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [days, organizationId, session.access_token]);

  const metrics = summary ? [
    { label: "Requests", value: formatNumber(summary.totals.requests), detail: `${days}-day volume`, icon: DatabaseZap },
    { label: "Provider cost", value: formatMoney(summary.totals.cost_usd), detail: "Estimated spend", icon: Coins },
    { label: "Median latency", value: `${Math.round(summary.totals.average_latency_ms)} ms`, detail: "Across providers", icon: Clock3 },
    { label: "Error rate", value: `${(summary.totals.error_rate * 100).toFixed(2)}%`, detail: `${(summary.totals.cache_hit_rate * 100).toFixed(1)}% cache hit`, icon: Gauge },
  ] : [];

  return (
    <div className="grid gap-6">
      <PageHeader
        title="Overview"
        description="Traffic, reliability, and spend for this workspace."
        actions={
          <>
            <div className="flex rounded-md border border-slate-300 bg-white p-0.5">
              {[1, 7, 30].map((value) => (
                <button key={value} className={`h-8 rounded px-3 text-xs font-medium ${days === value ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"}`} onClick={() => setDays(value)}>{value === 1 ? "24h" : `${value}d`}</button>
              ))}
            </div>
            <Button onClick={() => void load()} title="Refresh"><RefreshCw size={15} />Refresh</Button>
          </>
        }
      />

      {error ? <Panel><ErrorState message={error} retry={() => void load()} /></Panel> : null}

      {!error && loading && !summary ? <Panel><LoadingState rows={4} /></Panel> : null}

      {summary ? (
        <>
          <section className="grid border border-slate-200 bg-white sm:grid-cols-2 xl:grid-cols-4">
            {metrics.map((metric, index) => {
              const Icon = metric.icon;
              return (
                <div className={`p-4 sm:p-5 ${index ? "border-t border-slate-200 sm:border-l sm:border-t-0" : ""}`} key={metric.label}>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-500">{metric.label}</span>
                    <Icon size={16} className="text-slate-400" />
                  </div>
                  <strong className="mt-3 block text-2xl font-semibold text-slate-950">{metric.value}</strong>
                  <span className="mt-1 block text-xs text-slate-500">{metric.detail}</span>
                </div>
              );
            })}
          </section>

          <Panel>
            <PanelHeader title="Request volume" description={`Daily completed requests during the last ${days} days`} />
            {summary.by_day.length ? <div className="px-3 py-4 sm:px-5"><RequestVolumeChart data={summary.by_day} /></div> : <EmptyState title="No request traffic yet" description="Send your first completion through a workspace API key to populate usage." />}
          </Panel>

          <div className="grid gap-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(360px,0.9fr)]">
            <Panel className="min-w-0 overflow-hidden">
              <PanelHeader title="Provider performance" description="Volume, cost, and observed latency" />
              {summary.by_provider.length ? (
                <div className="overflow-x-auto">
                  <table className="data-table">
                    <thead><tr><th>Provider</th><th>Requests</th><th>Cost</th><th>Latency</th></tr></thead>
                    <tbody>
                      {summary.by_provider.map((row) => (
                        <tr key={row.provider}>
                          <td><ProviderMark provider={row.provider} /></td>
                          <td>{formatNumber(row.requests)}</td>
                          <td>{formatMoney(row.cost_usd)}</td>
                          <td>{Math.round(row.average_latency_ms ?? 0)} ms</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <EmptyState title="No provider activity" description="Provider performance appears after requests are routed." />}
            </Panel>

            <Panel className="min-w-0 overflow-hidden">
              <PanelHeader title="API key activity" description="Highest-volume keys" action={<Link className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700" href="/api-keys">View all <ArrowRight size={13} /></Link>} />
              {summary.api_keys.length ? (
                <div className="divide-y divide-slate-100">
                  {summary.api_keys.slice(0, 5).map((key) => (
                    <div className="flex items-center gap-3 px-5 py-3" key={key.id}>
                      <CircleCheck size={16} className={key.enabled ? "text-teal-700" : "text-slate-400"} />
                      <div className="min-w-0 flex-1">
                        <strong className="block truncate text-sm font-medium">{key.name}</strong>
                        <span className="block truncate font-mono text-xs text-slate-500">{key.prefix}....</span>
                      </div>
                      <span className="text-xs text-slate-500">{key.team}</span>
                    </div>
                  ))}
                </div>
              ) : <EmptyState title="No API keys" description="Create a key before connecting an application." action={<Link className="inline-flex h-9 items-center rounded-md border border-teal-700 bg-teal-700 px-3 text-sm font-semibold text-white hover:bg-teal-800" href="/api-keys">Create API key</Link>} />}
            </Panel>
          </div>
        </>
      ) : null}
    </div>
  );
}

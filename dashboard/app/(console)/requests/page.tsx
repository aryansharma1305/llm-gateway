"use client";

import { FormEvent, useEffect, useState } from "react";
import { Filter, RefreshCw, Search, X } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { ProviderMark } from "@/components/provider-mark";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input, Select } from "@/components/ui/form";
import { Panel } from "@/components/ui/panel";
import { apiRequest } from "@/lib/api";
import { formatDateTime, formatMoney, formatNumber, titleCase } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { RequestLog, RequestLogDetail } from "@/lib/types";

export default function RequestsPage() {
  const { session, organizationId } = useSession();
  const [logs, setLogs] = useState<RequestLog[]>([]);
  const [detail, setDetail] = useState<RequestLogDetail | null>(null);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [provider, setProvider] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    const params = new URLSearchParams({ limit: "100" });
    if (query.trim()) params.set("q", query.trim());
    if (status) params.set("status", status);
    if (provider) params.set("provider", provider);
    try {
      const response = await apiRequest<{ data: RequestLog[] }>(session.access_token, `/orgs/${organizationId}/request-logs?${params}`);
      setLogs(response.data);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [organizationId, session.access_token]);

  async function inspect(log: RequestLog) {
    try {
      setDetail(await apiRequest<RequestLogDetail>(session.access_token, `/orgs/${organizationId}/request-logs/${log.id}`));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load request details");
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void load();
  }

  function clearFilters() {
    setQuery("");
    setStatus("");
    setProvider("");
    queueMicrotask(() => void load());
  }

  return (
    <div className="grid gap-6">
      <PageHeader title="Requests" description="Search and inspect gateway traffic without leaving the request timeline." actions={<Button onClick={() => void load()}><RefreshCw size={15} />Refresh</Button>} />

      <Panel>
        <form className="flex flex-col gap-2 border-b border-slate-200 p-3 sm:flex-row" onSubmit={submit}>
          <div className="relative min-w-0 flex-1">
            <Search className="absolute left-3 top-2.5 text-slate-400" size={15} />
            <Input className="pl-9" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Request ID, model, key, provider, or error" />
          </div>
          <Select className="sm:w-36" value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="">All statuses</option><option value="success">Success</option><option value="error">Error</option><option value="blocked">Blocked</option>
          </Select>
          <Select className="sm:w-36" value={provider} onChange={(event) => setProvider(event.target.value)}>
            <option value="">All providers</option><option value="openai">OpenAI</option><option value="anthropic">Anthropic</option><option value="gemini">Gemini</option><option value="groq">Groq</option>
          </Select>
          <Button type="submit" variant="primary"><Filter size={15} />Apply</Button>
          {(query || status || provider) ? <Button type="button" variant="ghost" onClick={clearFilters} title="Clear filters"><X size={15} /></Button> : null}
        </form>

        {error ? <ErrorState message={error} retry={() => void load()} /> : loading ? <LoadingState rows={8} /> : logs.length ? (
          <div className="overflow-x-auto">
            <table className="data-table min-w-[950px]">
              <thead><tr><th>Time</th><th>Status</th><th>Model</th><th>Provider</th><th>API key</th><th>Tokens</th><th>Latency</th><th>Cost</th></tr></thead>
              <tbody>
                {logs.map((log) => (
                  <tr className="cursor-pointer hover:bg-slate-50" key={log.id} onClick={() => void inspect(log)}>
                    <td className="whitespace-nowrap text-slate-500">{formatDateTime(log.created_at)}</td>
                    <td><Status status={log.status} /></td>
                    <td><strong className="block font-medium text-slate-900">{log.model_alias}</strong><span className="font-mono text-[11px] text-slate-500">{log.request_id ?? log.id.slice(0, 12)}</span></td>
                    <td><ProviderMark provider={log.provider} /></td>
                    <td><span className="block">{log.api_key_name}</span><span className="text-xs text-slate-500">{log.team}</span></td>
                    <td>{formatNumber(log.input_tokens + log.output_tokens)}</td>
                    <td>{log.latency_ms} ms</td>
                    <td>{formatMoney(log.estimated_cost_usd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <EmptyState title="No requests found" description={query || status || provider ? "No traffic matches the current filters." : "Requests will appear here after an application calls the gateway."} />}
      </Panel>

      <Dialog open={Boolean(detail)} onClose={() => setDetail(null)} title="Request details" description={detail?.log.request_id ?? undefined} wide>
        {detail ? (
          <div className="grid gap-6">
            <dl className="grid grid-cols-2 gap-x-6 gap-y-4 text-sm sm:grid-cols-4">
              <Detail label="Status" value={titleCase(detail.log.status)} />
              <Detail label="Provider" value={titleCase(detail.log.provider)} />
              <Detail label="Latency" value={`${detail.log.latency_ms} ms`} />
              <Detail label="Cost" value={formatMoney(detail.log.estimated_cost_usd)} />
              <Detail label="Model alias" value={detail.log.model_alias} />
              <Detail label="Provider model" value={detail.log.provider_model} />
              <Detail label="Input tokens" value={formatNumber(detail.log.input_tokens)} />
              <Detail label="Output tokens" value={formatNumber(detail.log.output_tokens)} />
            </dl>
            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase text-slate-500">Provider attempts</h3>
              <div className="divide-y divide-slate-200 border border-slate-200">
                {detail.attempts.length ? detail.attempts.map((attempt) => (
                  <div className="flex items-center gap-3 px-3 py-2 text-sm" key={attempt.id}>
                    <ProviderMark provider={attempt.provider} />
                    <span className="min-w-0 flex-1 truncate font-mono text-xs text-slate-500">{attempt.provider_model}</span>
                    <Status status={attempt.status} />
                    <span className="w-16 text-right text-slate-500">{attempt.latency_ms} ms</span>
                  </div>
                )) : <div className="px-3 py-5 text-sm text-slate-500">No provider attempts recorded.</div>}
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Payload title="Redacted request" value={detail.redacted_request} />
              <Payload title="Redacted response" value={detail.redacted_response} />
            </div>
          </div>
        ) : null}
      </Dialog>
    </div>
  );
}

function Status({ status }: { status: string }) {
  const className = status === "success" ? "bg-emerald-50 text-emerald-700" : status === "blocked" ? "bg-amber-50 text-amber-700" : "bg-red-50 text-red-700";
  return <span className={`inline-flex rounded px-2 py-0.5 text-[11px] font-semibold ${className}`}>{titleCase(status)}</span>;
}

function Detail({ label, value }: { label: string; value: string }) {
  return <div><dt className="text-xs text-slate-500">{label}</dt><dd className="mt-1 truncate font-medium text-slate-900">{value}</dd></div>;
}

function Payload({ title, value }: { title: string; value: string | null }) {
  return <div><h3 className="mb-2 text-xs font-semibold uppercase text-slate-500">{title}</h3><pre className="max-h-52 overflow-auto rounded-md bg-slate-950 p-3 text-xs leading-5 text-slate-200">{value || "Not captured"}</pre></div>;
}

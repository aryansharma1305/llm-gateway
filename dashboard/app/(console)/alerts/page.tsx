"use client";

import { FormEvent, useEffect, useState } from "react";
import { BellRing, Play, Plus, RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Toggle } from "@/components/ui/form";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { apiRequest, jsonBody } from "@/lib/api";
import { formatDateTime, titleCase } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { AlertEvent, AlertPolicy } from "@/lib/types";

type Draft = { name: string; metric: string; threshold: string; window_minutes: number; channel: string; target: string; enabled: boolean };
const emptyDraft: Draft = { name: "", metric: "error_rate", threshold: "5", window_minutes: 60, channel: "email", target: "", enabled: true };

export default function AlertsPage() {
  const { session, organizationId, organization } = useSession();
  const canEdit = organization.role !== "viewer";
  const [policies, setPolicies] = useState<AlertPolicy[]>([]);
  const [events, setEvents] = useState<AlertEvent[]>([]);
  const [editing, setEditing] = useState<AlertPolicy | null>(null);
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true); setError("");
    try {
      const [policyResult, eventResult] = await Promise.all([
        apiRequest<{ data: AlertPolicy[] }>(session.access_token, `/orgs/${organizationId}/alert-policies`),
        apiRequest<{ data: AlertEvent[] }>(session.access_token, `/orgs/${organizationId}/alert-events`),
      ]);
      setPolicies(policyResult.data); setEvents(eventResult.data);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load alerts"); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [organizationId, session.access_token]);

  function edit(policy?: AlertPolicy) {
    setEditing(policy ?? null); setDraft(policy ? { ...policy, target: policy.target ?? "" } : emptyDraft); setOpen(true); setError("");
  }
  async function save(event: FormEvent) {
    event.preventDefault();
    try {
      const payload = { ...draft, threshold: Number(draft.threshold), target: draft.target || null };
      await apiRequest(session.access_token, `/orgs/${organizationId}/alert-policies${editing ? `/${editing.id}` : ""}`, { method: editing ? "PUT" : "POST", ...jsonBody(payload) });
      setOpen(false); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not save alert"); }
  }
  async function evaluate() {
    try { await apiRequest(session.access_token, `/orgs/${organizationId}/alerts/evaluate`, { method: "POST" }); await load(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Evaluation failed"); }
  }

  return <div className="grid gap-6">
    <PageHeader title="Alerts" description="Notify operators when cost, reliability, or provider health crosses a threshold." actions={<><Button onClick={() => void load()}><RefreshCw size={15} />Refresh</Button>{canEdit ? <Button onClick={() => void evaluate()}><Play size={15} />Evaluate</Button> : null}{canEdit ? <Button variant="primary" onClick={() => edit()}><Plus size={15} />New alert</Button> : null}</>} />
    {error && !open ? <ErrorState message={error} retry={() => void load()} /> : loading ? <Panel><LoadingState /></Panel> : <>
      <Panel><PanelHeader title="Policies" description={`${policies.length} configured`} />{policies.length ? <div className="overflow-x-auto"><table className="data-table min-w-[720px]"><thead><tr><th>Name</th><th>Metric</th><th>Threshold</th><th>Window</th><th>Channel</th><th>Status</th><th></th></tr></thead><tbody>{policies.map((policy) => <tr key={policy.id}><td className="font-medium text-slate-950">{policy.name}</td><td>{titleCase(policy.metric)}</td><td>{policy.threshold}</td><td>{policy.window_minutes} min</td><td>{titleCase(policy.channel)}</td><td className={policy.enabled ? "text-emerald-700" : "text-slate-500"}>{policy.enabled ? "Active" : "Disabled"}</td><td className="text-right">{canEdit ? <Button size="sm" onClick={() => edit(policy)}>Edit</Button> : null}</td></tr>)}</tbody></table></div> : <EmptyState title="No alert policies" description="Create an alert for cost, errors, latency, or provider failures." action={canEdit ? <Button variant="primary" onClick={() => edit()}><BellRing size={15} />Create alert</Button> : undefined} />}</Panel>
      <Panel><PanelHeader title="Recent events" description={`${events.length} recorded`} />{events.length ? <div className="overflow-x-auto"><table className="data-table min-w-[640px]"><thead><tr><th>Time</th><th>Metric</th><th>Value</th><th>Threshold</th><th>Channel</th><th>Status</th></tr></thead><tbody>{events.map((event) => <tr key={event.id}><td className="whitespace-nowrap">{formatDateTime(event.created_at)}</td><td>{titleCase(event.metric)}</td><td>{event.value}</td><td>{event.threshold}</td><td>{titleCase(event.channel)}</td><td>{titleCase(event.status)}</td></tr>)}</tbody></table></div> : <EmptyState title="No alert events" description="Triggered notifications and delivery results will appear here." />}</Panel>
    </>}
    <Dialog open={open} onClose={() => setOpen(false)} title={editing ? "Edit alert" : "Create alert"} footer={<><Button onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary" form="alert-form" type="submit">Save alert</Button></>}>
      <form id="alert-form" className="grid gap-4" onSubmit={save}>
        {error ? <p className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p> : null}
        <Field label="Name"><Input required value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></Field>
        <div className="grid gap-4 sm:grid-cols-2"><Field label="Metric"><Select value={draft.metric} onChange={(e) => setDraft({ ...draft, metric: e.target.value })}><option value="budget">Budget</option><option value="error_rate">Error rate</option><option value="latency">Latency</option><option value="provider_failures">Provider failures</option></Select></Field><Field label="Threshold"><Input min={0} required type="number" step="0.01" value={draft.threshold} onChange={(e) => setDraft({ ...draft, threshold: e.target.value })} /></Field></div>
        <div className="grid gap-4 sm:grid-cols-2"><Field label="Window (minutes)"><Input min={5} required type="number" value={draft.window_minutes} onChange={(e) => setDraft({ ...draft, window_minutes: Number(e.target.value) })} /></Field><Field label="Channel"><Select value={draft.channel} onChange={(e) => setDraft({ ...draft, channel: e.target.value })}><option value="email">Email</option><option value="slack">Slack</option><option value="webhook">Webhook</option></Select></Field></div>
        <Field label="Destination" hint="Email, Slack webhook, or HTTP webhook target."><Input value={draft.target} onChange={(e) => setDraft({ ...draft, target: e.target.value })} /></Field>
        <div className="flex items-center justify-between"><span className="text-sm font-medium">Alert enabled</span><Toggle checked={draft.enabled} onChange={(enabled) => setDraft({ ...draft, enabled })} label="Alert enabled" /></div>
      </form>
    </Dialog>
  </div>;
}

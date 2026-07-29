"use client";

import { FormEvent, useEffect, useState } from "react";
import { GitBranch, Plus, RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { ProviderMark } from "@/components/provider-mark";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea, Toggle } from "@/components/ui/form";
import { Panel } from "@/components/ui/panel";
import { apiRequest, jsonBody } from "@/lib/api";
import { titleCase } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { ModelAlias } from "@/lib/types";

type Draft = { alias: string; routing_strategy: ModelAlias["routing_strategy"]; primary_provider: string; primary_model: string; fallback: string; enabled: boolean };
const emptyDraft: Draft = { alias: "", routing_strategy: "fallback", primary_provider: "openai", primary_model: "", fallback: "", enabled: true };

export default function RoutingPage() {
  const { session, organizationId, organization } = useSession();
  const canEdit = organization.role !== "viewer";
  const [aliases, setAliases] = useState<ModelAlias[]>([]);
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true); setError("");
    try {
      const response = await apiRequest<{ data: ModelAlias[] }>(session.access_token, `/orgs/${organizationId}/routing/model-aliases`);
      setAliases(response.data);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load routing rules"); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [organizationId, session.access_token]);

  function edit(alias?: ModelAlias) {
    setDraft(alias ? {
      alias: alias.alias, routing_strategy: alias.routing_strategy, primary_provider: alias.primary_provider,
      primary_model: alias.primary_model, enabled: alias.enabled,
      fallback: alias.fallback.map((target) => `${target.provider}:${target.model}`).join("\n"),
    } : emptyDraft);
    setOpen(true); setError("");
  }

  async function save(event: FormEvent) {
    event.preventDefault(); setSaving(true); setError("");
    try {
      const fallback = draft.fallback.split(/\r?\n/).map((line) => line.trim()).filter(Boolean).map((line, index) => {
        const separator = line.indexOf(":");
        if (separator < 1) throw new Error(`Invalid fallback "${line}". Use provider:model.`);
        return { provider: line.slice(0, separator), model: line.slice(separator + 1), priority: index + 1, weight: 100 };
      });
      await apiRequest(session.access_token, `/orgs/${organizationId}/routing/model-aliases/${encodeURIComponent(draft.alias)}`, { method: "PUT", ...jsonBody({ ...draft, fallback }) });
      setOpen(false); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not save routing rule"); }
    finally { setSaving(false); }
  }

  return <div className="grid gap-6">
    <PageHeader title="Routing" description="Map stable model aliases to provider targets and fallback chains." actions={<><Button onClick={() => void load()}><RefreshCw size={15} />Refresh</Button>{canEdit ? <Button variant="primary" onClick={() => edit()}><Plus size={15} />Add alias</Button> : null}</>} />
    <Panel>
      {error && !open ? <ErrorState message={error} retry={() => void load()} /> : loading ? <LoadingState /> : aliases.length ? <div className="overflow-x-auto">
        <table className="data-table min-w-[800px]"><thead><tr><th>Alias</th><th>Strategy</th><th>Primary target</th><th>Fallback chain</th><th>Status</th><th></th></tr></thead>
          <tbody>{aliases.map((alias) => <tr key={alias.id}>
            <td className="font-mono font-medium text-slate-950">{alias.alias}</td>
            <td>{titleCase(alias.routing_strategy)}</td>
            <td><ProviderMark provider={alias.primary_provider} /><span className="ml-8 block font-mono text-xs text-slate-500">{alias.primary_model}</span></td>
            <td>{alias.fallback.length ? alias.fallback.map((target) => `${target.provider}/${target.model}`).join(" -> ") : <span className="text-slate-400">None</span>}</td>
            <td><span className={alias.enabled ? "text-emerald-700" : "text-slate-500"}>{alias.enabled ? "Active" : "Disabled"}</span></td>
            <td className="text-right">{canEdit ? <Button size="sm" onClick={() => edit(alias)}>Edit</Button> : null}</td>
          </tr>)}</tbody></table>
      </div> : <EmptyState title="No routing aliases" description="Create a stable model name and map it to an upstream provider." action={canEdit ? <Button variant="primary" onClick={() => edit()}><GitBranch size={15} />Create alias</Button> : undefined} />}
    </Panel>
    <Dialog open={open} onClose={() => setOpen(false)} title="Routing alias" description="Applications call the alias while providers can change behind it." footer={<><Button onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary" form="routing-form" type="submit" disabled={saving}>{saving ? "Saving..." : "Save alias"}</Button></>}>
      <form id="routing-form" className="grid gap-4" onSubmit={save}>
        {error ? <p className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p> : null}
        <Field label="Alias"><Input required value={draft.alias} onChange={(e) => setDraft({ ...draft, alias: e.target.value })} placeholder="fast-chat" /></Field>
        <Field label="Strategy"><Select value={draft.routing_strategy} onChange={(e) => setDraft({ ...draft, routing_strategy: e.target.value as Draft["routing_strategy"] })}><option value="fallback">Fallback</option><option value="weighted">Weighted</option><option value="cheapest">Cheapest</option><option value="fastest">Fastest</option></Select></Field>
        <div className="grid gap-4 sm:grid-cols-2"><Field label="Primary provider"><Select value={draft.primary_provider} onChange={(e) => setDraft({ ...draft, primary_provider: e.target.value })}><option>openai</option><option>anthropic</option><option>gemini</option><option>groq</option></Select></Field><Field label="Primary model"><Input required value={draft.primary_model} onChange={(e) => setDraft({ ...draft, primary_model: e.target.value })} placeholder="gpt-4o-mini" /></Field></div>
        <Field label="Fallback targets" hint="One provider:model target per line, in priority order."><Textarea value={draft.fallback} onChange={(e) => setDraft({ ...draft, fallback: e.target.value })} placeholder={"anthropic:claude-3-5-sonnet\ngemini:gemini-1.5-pro"} /></Field>
        <div className="flex items-center justify-between"><span className="text-sm font-medium">Alias enabled</span><Toggle checked={draft.enabled} onChange={(enabled) => setDraft({ ...draft, enabled })} label="Alias enabled" /></div>
      </form>
    </Dialog>
  </div>;
}

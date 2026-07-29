"use client";

import { FormEvent, useEffect, useState } from "react";
import { Plus, RefreshCw, ShieldCheck } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Textarea, Toggle } from "@/components/ui/form";
import { Panel } from "@/components/ui/panel";
import { apiRequest, jsonBody } from "@/lib/api";
import { splitList } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { GuardrailPolicy } from "@/lib/types";

type Draft = { name: string; enabled: boolean; block_pii: boolean; block_secrets: boolean; blocked_keywords: string; max_prompt_chars: string };
const emptyDraft: Draft = { name: "", enabled: true, block_pii: false, block_secrets: true, blocked_keywords: "", max_prompt_chars: "" };

export default function GuardrailsPage() {
  const { session, organizationId, organization } = useSession();
  const canEdit = organization.role !== "viewer";
  const [policies, setPolicies] = useState<GuardrailPolicy[]>([]);
  const [editing, setEditing] = useState<GuardrailPolicy | null>(null);
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true); setError("");
    try { setPolicies((await apiRequest<{ data: GuardrailPolicy[] }>(session.access_token, `/orgs/${organizationId}/guardrail-policies`)).data); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load guardrails"); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [organizationId, session.access_token]);

  function edit(policy?: GuardrailPolicy) {
    setEditing(policy ?? null); setDraft(policy ? { ...policy, blocked_keywords: policy.blocked_keywords.join(", "), max_prompt_chars: policy.max_prompt_chars?.toString() ?? "" } : emptyDraft); setOpen(true); setError("");
  }
  async function save(event: FormEvent) {
    event.preventDefault();
    try {
      const payload = { ...draft, blocked_keywords: splitList(draft.blocked_keywords), max_prompt_chars: draft.max_prompt_chars ? Number(draft.max_prompt_chars) : null };
      await apiRequest(session.access_token, `/orgs/${organizationId}/guardrail-policies${editing ? `/${editing.id}` : ""}`, { method: editing ? "PUT" : "POST", ...jsonBody(payload) });
      setOpen(false); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not save policy"); }
  }

  return <div className="grid gap-6">
    <PageHeader title="Guardrails" description="Apply deterministic prompt checks before requests reach a provider." actions={<><Button onClick={() => void load()}><RefreshCw size={15} />Refresh</Button>{canEdit ? <Button variant="primary" onClick={() => edit()}><Plus size={15} />New policy</Button> : null}</>} />
    <Panel>{error && !open ? <ErrorState message={error} retry={() => void load()} /> : loading ? <LoadingState /> : policies.length ? <div className="overflow-x-auto"><table className="data-table min-w-[760px]"><thead><tr><th>Policy</th><th>PII</th><th>Secrets</th><th>Keywords</th><th>Prompt limit</th><th>Status</th><th></th></tr></thead><tbody>{policies.map((policy) => <tr key={policy.id}><td className="font-medium text-slate-950">{policy.name}</td><td>{policy.block_pii ? "Block" : "Allow"}</td><td>{policy.block_secrets ? "Block" : "Allow"}</td><td>{policy.blocked_keywords.length || "None"}</td><td>{policy.max_prompt_chars?.toLocaleString() ?? "No limit"}</td><td className={policy.enabled ? "text-emerald-700" : "text-slate-500"}>{policy.enabled ? "Active" : "Disabled"}</td><td className="text-right">{canEdit ? <Button size="sm" onClick={() => edit(policy)}>Edit</Button> : null}</td></tr>)}</tbody></table></div> : <EmptyState title="No guardrail policies" description="Add a policy to block secrets, PII, keywords, or oversized prompts." action={canEdit ? <Button variant="primary" onClick={() => edit()}><ShieldCheck size={15} />Create policy</Button> : undefined} />}</Panel>
    <Dialog open={open} onClose={() => setOpen(false)} title={editing ? "Edit guardrail" : "Create guardrail"} footer={<><Button onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary" type="submit" form="guardrail-form">Save policy</Button></>}>
      <form id="guardrail-form" className="grid gap-5" onSubmit={save}>
        {error ? <p className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p> : null}
        <Field label="Policy name"><Input required value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></Field>
        {[["block_pii", "Block personally identifiable information"], ["block_secrets", "Block detected secrets"], ["enabled", "Policy enabled"]].map(([key, label]) => <div className="flex items-center justify-between" key={key}><span className="text-sm font-medium">{label}</span><Toggle checked={Boolean(draft[key as keyof Draft])} onChange={(checked) => setDraft({ ...draft, [key]: checked })} label={label} /></div>)}
        <Field label="Blocked keywords" hint="Comma or line separated."><Textarea value={draft.blocked_keywords} onChange={(e) => setDraft({ ...draft, blocked_keywords: e.target.value })} /></Field>
        <Field label="Maximum prompt characters"><Input min={1} type="number" value={draft.max_prompt_chars} onChange={(e) => setDraft({ ...draft, max_prompt_chars: e.target.value })} placeholder="No limit" /></Field>
      </form>
    </Dialog>
  </div>;
}

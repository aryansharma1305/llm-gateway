"use client";

import { FormEvent, useEffect, useState } from "react";
import { Copy, KeyRound, MoreHorizontal, Plus, RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Textarea, Toggle } from "@/components/ui/form";
import { Panel } from "@/components/ui/panel";
import { apiRequest, jsonBody } from "@/lib/api";
import { formatDateTime, formatMoney, splitList } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { ApiKey } from "@/lib/types";

type KeyDraft = {
  name: string; team: string; requests_per_minute: number; requests_per_day: number;
  tokens_per_day: string; daily_cost_limit_usd: string; monthly_cost_limit_usd: string;
  model_allowlist: string; provider_allowlist: string; enabled: boolean;
};

const emptyDraft: KeyDraft = {
  name: "", team: "default", requests_per_minute: 100, requests_per_day: 10000,
  tokens_per_day: "", daily_cost_limit_usd: "50", monthly_cost_limit_usd: "1000",
  model_allowlist: "", provider_allowlist: "", enabled: true,
};

export default function ApiKeysPage() {
  const { session, organizationId, organization } = useSession();
  const canEdit = organization.role !== "viewer";
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [editing, setEditing] = useState<ApiKey | null>(null);
  const [draft, setDraft] = useState<KeyDraft>(emptyDraft);
  const [secret, setSecret] = useState("");
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true); setError("");
    try {
      const response = await apiRequest<{ data: ApiKey[] }>(session.access_token, `/orgs/${organizationId}/api-keys`);
      setKeys(response.data);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load API keys");
    } finally { setLoading(false); }
  }

  useEffect(() => { void load(); }, [organizationId, session.access_token]);

  function create() {
    setEditing(null); setDraft(emptyDraft); setSecret(""); setOpen(true);
  }

  function edit(key: ApiKey) {
    setEditing(key);
    setDraft({
      name: key.name, team: key.team, requests_per_minute: key.requests_per_minute,
      requests_per_day: key.requests_per_day, tokens_per_day: key.tokens_per_day?.toString() ?? "",
      daily_cost_limit_usd: key.daily_cost_limit_usd,
      monthly_cost_limit_usd: key.monthly_cost_limit_usd ?? "",
      model_allowlist: key.model_allowlist.join(", "), provider_allowlist: key.provider_allowlist.join(", "),
      enabled: key.enabled,
    });
    setSecret(""); setOpen(true);
  }

  async function save(event: FormEvent) {
    event.preventDefault(); setSaving(true); setError("");
    const payload = {
      ...draft,
      tokens_per_day: draft.tokens_per_day ? Number(draft.tokens_per_day) : null,
      daily_cost_limit_usd: Number(draft.daily_cost_limit_usd),
      monthly_cost_limit_usd: draft.monthly_cost_limit_usd ? Number(draft.monthly_cost_limit_usd) : null,
      model_allowlist: splitList(draft.model_allowlist),
      provider_allowlist: splitList(draft.provider_allowlist),
    };
    try {
      if (editing) {
        await apiRequest(session.access_token, `/orgs/${organizationId}/api-keys/${editing.id}`, { method: "PUT", ...jsonBody(payload) });
        setOpen(false);
      } else {
        const response = await apiRequest<{ api_key: ApiKey; secret_key: string }>(session.access_token, `/orgs/${organizationId}/api-keys`, { method: "POST", ...jsonBody(payload) });
        setSecret(response.secret_key);
      }
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save API key");
    } finally { setSaving(false); }
  }

  async function revoke(key: ApiKey) {
    if (!window.confirm(`Revoke ${key.name}? Applications using it will stop working immediately.`)) return;
    try {
      await apiRequest(session.access_token, `/orgs/${organizationId}/api-keys/${key.id}/revoke`, { method: "POST" });
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not revoke API key"); }
  }

  return (
    <div className="grid gap-6">
      <PageHeader title="API keys" description="Issue scoped gateway credentials and control their usage limits." actions={<><Button onClick={() => void load()} title="Refresh"><RefreshCw size={15} /></Button>{canEdit ? <Button variant="primary" onClick={create}><Plus size={15} />Create key</Button> : null}</>} />
      <Panel>
        {error && !open ? <ErrorState message={error} retry={() => void load()} /> : loading ? <LoadingState rows={6} /> : keys.length ? (
          <div className="overflow-x-auto">
            <table className="data-table min-w-[900px]">
              <thead><tr><th>Name</th><th>Credential</th><th>Status</th><th>Rate limit</th><th>Spend limit</th><th>Access</th><th>Created</th><th><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>{keys.map((key) => (
                <tr key={key.id}>
                  <td><strong className="block font-medium text-slate-950">{key.name}</strong><span className="text-xs text-slate-500">{key.team}</span></td>
                  <td className="font-mono text-xs">{key.prefix}...</td>
                  <td><Status enabled={key.enabled} revoked={Boolean(key.revoked_at)} /></td>
                  <td><span className="block">{key.requests_per_minute.toLocaleString()} / min</span><span className="text-xs text-slate-500">{key.requests_per_day.toLocaleString()} / day</span></td>
                  <td><span className="block">{formatMoney(key.daily_cost_limit_usd)} / day</span><span className="text-xs text-slate-500">{key.monthly_cost_limit_usd ? `${formatMoney(key.monthly_cost_limit_usd)} / month` : "No monthly limit"}</span></td>
                  <td><span className="block">{key.model_allowlist.length || "All"} models</span><span className="text-xs text-slate-500">{key.provider_allowlist.length || "All"} providers</span></td>
                  <td className="whitespace-nowrap text-slate-500">{formatDateTime(key.created_at)}</td>
                  <td>{canEdit ? <div className="flex justify-end gap-1"><Button size="sm" variant="ghost" title="Edit key" onClick={() => edit(key)}><MoreHorizontal size={15} /></Button>{key.enabled ? <Button size="sm" variant="danger" onClick={() => void revoke(key)}>Revoke</Button> : null}</div> : null}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : <EmptyState title="No API keys" description="Create a scoped key before connecting an application to the gateway." action={canEdit ? <Button variant="primary" onClick={create}><KeyRound size={15} />Create first key</Button> : undefined} />}
      </Panel>

      <Dialog open={open} onClose={() => setOpen(false)} title={editing ? "Edit API key" : "Create API key"} description={editing ? "Changes apply immediately to future requests." : "The secret is shown once after creation."} wide footer={secret ? <Button variant="primary" onClick={() => setOpen(false)}>Done</Button> : <><Button onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary" form="key-form" type="submit" disabled={saving}>{saving ? "Saving..." : editing ? "Save changes" : "Create key"}</Button></>}>
        {secret ? <div className="grid gap-4"><div className="rounded-md border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">Store this key securely. It cannot be displayed again.</div><div className="flex gap-2"><Input readOnly value={secret} className="font-mono" /><Button title="Copy secret" onClick={() => void navigator.clipboard.writeText(secret)}><Copy size={15} /></Button></div></div> : (
          <form id="key-form" className="grid gap-5" onSubmit={save}>
            {error ? <p className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p> : null}
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Key name"><Input required value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} placeholder="Production API" /></Field>
              <Field label="Team"><Input required value={draft.team} onChange={(e) => setDraft({ ...draft, team: e.target.value })} /></Field>
              <Field label="Requests per minute"><Input required min={1} type="number" value={draft.requests_per_minute} onChange={(e) => setDraft({ ...draft, requests_per_minute: Number(e.target.value) })} /></Field>
              <Field label="Requests per day"><Input required min={1} type="number" value={draft.requests_per_day} onChange={(e) => setDraft({ ...draft, requests_per_day: Number(e.target.value) })} /></Field>
              <Field label="Daily spend limit (USD)"><Input required min={0} step="0.01" type="number" value={draft.daily_cost_limit_usd} onChange={(e) => setDraft({ ...draft, daily_cost_limit_usd: e.target.value })} /></Field>
              <Field label="Monthly spend limit (USD)"><Input min={0} step="0.01" type="number" value={draft.monthly_cost_limit_usd} onChange={(e) => setDraft({ ...draft, monthly_cost_limit_usd: e.target.value })} /></Field>
            </div>
            <Field label="Model allowlist" hint="Comma or line separated. Leave empty to allow every configured model."><Textarea value={draft.model_allowlist} onChange={(e) => setDraft({ ...draft, model_allowlist: e.target.value })} placeholder="gpt-4o, claude-3-5-sonnet" /></Field>
            <Field label="Provider allowlist" hint="Leave empty to allow every configured provider."><Input value={draft.provider_allowlist} onChange={(e) => setDraft({ ...draft, provider_allowlist: e.target.value })} placeholder="openai, anthropic" /></Field>
            {editing ? <div className="flex items-center justify-between border-t border-slate-200 pt-4"><div><p className="text-sm font-medium">Key enabled</p><p className="text-xs text-slate-500">Disabled keys cannot call the gateway.</p></div><Toggle checked={draft.enabled} onChange={(enabled) => setDraft({ ...draft, enabled })} label="Key enabled" /></div> : null}
          </form>
        )}
      </Dialog>
    </div>
  );
}

function Status({ enabled, revoked }: { enabled: boolean; revoked: boolean }) {
  const label = revoked ? "Revoked" : enabled ? "Active" : "Disabled";
  const color = enabled && !revoked ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600";
  return <span className={`rounded px-2 py-1 text-[11px] font-semibold ${color}`}>{label}</span>;
}

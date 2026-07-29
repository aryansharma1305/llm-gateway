"use client";

import { FormEvent, useEffect, useState } from "react";
import { CheckCircle2, KeyRound, RefreshCw, Settings2, TestTube2 } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { ProviderMark } from "@/components/provider-mark";
import { ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Toggle } from "@/components/ui/form";
import { Panel } from "@/components/ui/panel";
import { apiRequest, jsonBody } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { ProviderCredential, ProviderName } from "@/lib/types";

const providers: Array<{ id: ProviderName; description: string; baseUrl: string }> = [
  { id: "openai", description: "GPT models and OpenAI-compatible endpoints", baseUrl: "https://api.openai.com/v1" },
  { id: "anthropic", description: "Claude models through the Messages API", baseUrl: "https://api.anthropic.com" },
  { id: "gemini", description: "Google Gemini model endpoints", baseUrl: "https://generativelanguage.googleapis.com" },
  { id: "groq", description: "Low-latency open model inference", baseUrl: "https://api.groq.com/openai/v1" },
];

export default function ProvidersPage() {
  const { session, organizationId, organization } = useSession();
  const canEdit = organization.role !== "viewer";
  const [credentials, setCredentials] = useState<ProviderCredential[]>([]);
  const [selected, setSelected] = useState<ProviderName | null>(null);
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [enabled, setEnabled] = useState(true);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function load() {
    setLoading(true); setError("");
    try {
      const response = await apiRequest<{ data: ProviderCredential[] }>(session.access_token, `/orgs/${organizationId}/provider-credentials`);
      setCredentials(response.data);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load providers"); }
    finally { setLoading(false); }
  }

  useEffect(() => { void load(); }, [organizationId, session.access_token]);

  function configure(provider: ProviderName) {
    const saved = credentials.find((item) => item.provider === provider);
    setSelected(provider); setApiKey(""); setBaseUrl(saved?.base_url ?? ""); setEnabled(saved?.enabled ?? true); setMessage(""); setError("");
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!selected) return;
    setSaving(true); setError("");
    try {
      const path = `/orgs/${organizationId}/provider-credentials/${selected}${credentials.some((item) => item.provider === selected) ? "/rotate" : ""}`;
      await apiRequest(session.access_token, path, { method: credentials.some((item) => item.provider === selected) ? "POST" : "PUT", ...jsonBody({ provider: selected, api_key: apiKey, base_url: baseUrl || null, enabled }) });
      setSelected(null); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not save provider credential"); }
    finally { setSaving(false); }
  }

  async function test(provider: ProviderName) {
    setTesting(provider); setMessage(""); setError("");
    try {
      const result = await apiRequest<{ status: string; mode: string }>(session.access_token, `/orgs/${organizationId}/provider-credentials/${provider}/test`, { method: "POST" });
      setMessage(`${provider} connection ${result.status} (${result.mode})`);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Provider test failed"); }
    finally { setTesting(""); }
  }

  return (
    <div className="grid gap-6">
      <PageHeader title="Providers" description="Manage encrypted upstream credentials and verify provider connectivity." actions={<Button onClick={() => void load()}><RefreshCw size={15} />Refresh</Button>} />
      {message ? <div className="flex items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"><CheckCircle2 size={16} />{message}</div> : null}
      <Panel>
        {error && !selected ? <ErrorState message={error} retry={() => void load()} /> : loading ? <LoadingState rows={4} /> : (
          <div className="divide-y divide-slate-200">
            {providers.map((provider) => {
              const credential = credentials.find((item) => item.provider === provider.id);
              return <div className="flex flex-col gap-4 px-5 py-4 sm:flex-row sm:items-center" key={provider.id}>
                <div className="min-w-0 flex-1"><ProviderMark provider={provider.id} /><p className="mt-1 pl-8 text-sm text-slate-500">{provider.description}</p></div>
                <div className="grid min-w-48 gap-1 text-sm sm:text-right">
                  <span className={credential?.enabled ? "text-emerald-700" : "text-slate-500"}>{credential?.enabled ? "Connected" : credential ? "Disabled" : "Not configured"}</span>
                  <span className="font-mono text-xs text-slate-500">{credential?.key_hint || "No credential"}</span>
                  {credential ? <span className="text-xs text-slate-400">Updated {formatDateTime(credential.updated_at)}</span> : null}
                </div>
                {canEdit ? <div className="flex w-full gap-2 sm:w-48 sm:justify-end">
                  {credential ? <Button size="sm" onClick={() => void test(provider.id)} disabled={testing === provider.id}><TestTube2 size={14} />{testing === provider.id ? "Testing" : "Test"}</Button> : null}
                  <Button size="sm" variant={credential ? "secondary" : "primary"} onClick={() => configure(provider.id)}>{credential ? <Settings2 size={14} /> : <KeyRound size={14} />}{credential ? "Configure" : "Connect"}</Button>
                </div> : null}
              </div>;
            })}
          </div>
        )}
      </Panel>

      <Dialog open={Boolean(selected)} onClose={() => setSelected(null)} title={`Configure ${selected ?? ""}`} description="Credentials are encrypted before storage." footer={<><Button onClick={() => setSelected(null)}>Cancel</Button><Button variant="primary" form="provider-form" type="submit" disabled={saving}>{saving ? "Saving..." : credentials.some((item) => item.provider === selected) ? "Rotate credential" : "Save credential"}</Button></>}>
        <form id="provider-form" className="grid gap-5" onSubmit={save}>
          {error ? <p className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p> : null}
          <Field label="API key" hint="The existing key cannot be recovered. Enter a new key to update this provider."><Input autoComplete="off" required minLength={3} type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder="Provider secret" /></Field>
          <Field label="Custom base URL" hint="Leave empty to use the provider default."><Input type="url" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder={providers.find((item) => item.id === selected)?.baseUrl} /></Field>
          <div className="flex items-center justify-between border-t border-slate-200 pt-4"><div><p className="text-sm font-medium">Provider enabled</p><p className="text-xs text-slate-500">Enabled providers can receive routed requests.</p></div><Toggle checked={enabled} onChange={setEnabled} label="Provider enabled" /></div>
        </form>
      </Dialog>
    </div>
  );
}

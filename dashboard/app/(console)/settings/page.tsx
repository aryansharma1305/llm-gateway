"use client";

import { FormEvent, useEffect, useState } from "react";
import { RefreshCw, Save } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { ErrorState, LoadingState, PermissionState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea, Toggle } from "@/components/ui/form";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { ApiError, apiRequest, jsonBody } from "@/lib/api";
import { formatDateTime, splitList, titleCase } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { AuditLog, EnterpriseSettings } from "@/lib/types";

export default function SettingsPage() {
  const { session, organizationId } = useSession();
  const [settings, setSettings] = useState<EnterpriseSettings | null>(null);
  const [audit, setAudit] = useState<AuditLog[]>([]);
  const [ipList, setIpList] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [forbidden, setForbidden] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true); setError(""); setForbidden(false);
    try {
      const [settingResult, auditResult] = await Promise.all([
        apiRequest<EnterpriseSettings>(session.access_token, `/orgs/${organizationId}/enterprise/settings`),
        apiRequest<{ data: AuditLog[] }>(session.access_token, `/orgs/${organizationId}/audit-logs`),
      ]);
      setSettings(settingResult); setIpList(settingResult.ip_allowlist.join("\n")); setAudit(auditResult.data);
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 403) setForbidden(true);
      else setError(reason instanceof Error ? reason.message : "Could not load settings");
    } finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [organizationId, session.access_token]);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!settings) return;
    setSaving(true); setError(""); setSaved(false);
    try {
      const result = await apiRequest<EnterpriseSettings>(session.access_token, `/orgs/${organizationId}/enterprise/settings`, { method: "PUT", ...jsonBody({ ...settings, ip_allowlist: splitList(ipList) }) });
      setSettings(result); setSaved(true); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not save settings"); }
    finally { setSaving(false); }
  }

  return <div className="grid gap-6">
    <PageHeader title="Settings" description="Control organization-wide security, retention, and access policy." actions={<Button onClick={() => void load()}><RefreshCw size={15} />Refresh</Button>} />
    {forbidden ? <Panel><PermissionState /></Panel> : error && !settings ? <ErrorState message={error} retry={() => void load()} /> : loading || !settings ? <Panel><LoadingState /></Panel> : <>
      <Panel><PanelHeader title="Enterprise controls" description="Owner and admin access only." />
        <form className="grid gap-6 p-5" onSubmit={save}>
          {error ? <p className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p> : null}
          {saved ? <p className="rounded-md bg-emerald-50 p-3 text-sm text-emerald-700">Organization settings saved.</p> : null}
          <div className="grid gap-5 lg:grid-cols-2">
            <Field label="IP allowlist" hint="One IPv4, IPv6, or CIDR range per line. Empty allows all source addresses."><Textarea className="min-h-36 font-mono" value={ipList} onChange={(e) => setIpList(e.target.value)} placeholder={"203.0.113.0/24\n2001:db8::/32"} /></Field>
            <div className="grid content-start gap-5">
              <Field label="Data retention (days)"><Input min={1} max={3650} type="number" value={settings.data_retention_days} onChange={(e) => setSettings({ ...settings, data_retention_days: Number(e.target.value) })} /></Field>
              <SettingToggle title="No-log mode" description="Do not retain request or response payloads." checked={settings.no_log_mode} onChange={(no_log_mode) => setSettings({ ...settings, no_log_mode })} />
              <SettingToggle title="SAML SSO" description="Require enterprise identity provider authentication." checked={settings.sso_enabled} onChange={(sso_enabled) => setSettings({ ...settings, sso_enabled })} />
            </div>
          </div>
          <div className="flex justify-end border-t border-slate-200 pt-4"><Button variant="primary" type="submit" disabled={saving}><Save size={15} />{saving ? "Saving..." : "Save settings"}</Button></div>
        </form>
      </Panel>
      <Panel><PanelHeader title="Audit log" description={`${audit.length} recent organization actions`} />{audit.length ? <div className="overflow-x-auto"><table className="data-table min-w-[760px]"><thead><tr><th>Time</th><th>Action</th><th>Resource</th><th>Actor</th><th>Resource ID</th></tr></thead><tbody>{audit.map((row) => <tr key={row.id}><td className="whitespace-nowrap">{formatDateTime(row.created_at)}</td><td className="font-medium text-slate-950">{titleCase(row.action)}</td><td>{titleCase(row.resource_type)}</td><td className="font-mono text-xs">{row.user_id?.slice(0, 12) ?? "System"}</td><td className="max-w-56 truncate font-mono text-xs text-slate-500">{row.resource_id ?? "-"}</td></tr>)}</tbody></table></div> : <div className="px-5 py-10 text-center text-sm text-slate-500">No audit events have been recorded.</div>}</Panel>
    </>}
  </div>;
}

function SettingToggle({ title, description, checked, onChange }: { title: string; description: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return <div className="flex items-center justify-between gap-6 border-b border-slate-200 pb-4"><div><p className="text-sm font-medium text-slate-900">{title}</p><p className="mt-1 text-xs text-slate-500">{description}</p></div><Toggle checked={checked} onChange={onChange} label={title} /></div>;
}

"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight, CreditCard, RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { apiRequest, jsonBody } from "@/lib/api";
import { formatMoney, formatNumber, titleCase } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { BillingPlan, BillingSummary } from "@/lib/types";

export default function BillingPage() {
  const { session, organizationId, organization } = useSession();
  const [summary, setSummary] = useState<BillingSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");

  async function load() {
    setLoading(true); setError("");
    try { setSummary(await apiRequest<BillingSummary>(session.access_token, `/orgs/${organizationId}/billing/summary`)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load billing"); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [organizationId, session.access_token]);

  async function openBilling(plan?: string) {
    setWorking(plan ?? "portal"); setError("");
    try {
      const endpoint = plan ? "checkout" : "portal";
      const result = await apiRequest<{ url: string }>(session.access_token, `/orgs/${organizationId}/billing/${endpoint}`, { method: "POST", ...(plan ? jsonBody({ plan }) : {}) });
      window.location.assign(result.url);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not open billing"); }
    finally { setWorking(""); }
  }

  return <div className="grid gap-6">
    <PageHeader title="Billing" description="Review plan limits, metered usage, and subscription status." actions={<Button onClick={() => void load()}><RefreshCw size={15} />Refresh</Button>} />
    {error ? <ErrorState message={error} retry={() => void load()} /> : loading || !summary ? <Panel><LoadingState /></Panel> : <>
      <Panel>
        <PanelHeader title={`${summary.current_plan.name} plan`} description={`${titleCase(summary.organization.billing_status)} | current billing period`} action={organization.role === "owner" && summary.organization.stripe_customer_id ? <Button onClick={() => void openBilling()} disabled={Boolean(working)}><CreditCard size={15} />Manage billing</Button> : undefined} />
        <div className="grid divide-y divide-slate-200 md:grid-cols-4 md:divide-x md:divide-y-0">
          <Usage label="Requests" value={formatNumber(summary.usage.requests)} limit={summary.limits.monthly_requests ? formatNumber(summary.limits.monthly_requests) : "Unlimited"} ratio={summary.utilization.requests} />
          <Usage label="Billable spend" value={formatMoney(summary.usage.billable_cost_usd)} limit={summary.limits.monthly_cost_usd ? formatMoney(summary.limits.monthly_cost_usd) : "Unlimited"} ratio={summary.utilization.cost} />
          <Usage label="API keys" value={String(summary.usage.api_keys)} limit={summary.limits.api_keys?.toString() ?? "Unlimited"} ratio={summary.utilization.api_keys} />
          <Usage label="Providers" value={String(summary.usage.provider_credentials)} limit={summary.limits.provider_credentials?.toString() ?? "Unlimited"} ratio={summary.utilization.provider_credentials} />
        </div>
      </Panel>
      <Panel><PanelHeader title="Plans" description="Limits apply at the organization level." /><div className="divide-y divide-slate-200">{summary.plans.map((plan) => <PlanRow key={plan.id} plan={plan} current={plan.id === summary.organization.plan} owner={organization.role === "owner"} working={working === plan.id} onChoose={() => void openBilling(plan.id)} />)}</div></Panel>
    </>}
  </div>;
}

function Usage({ label, value, limit, ratio }: { label: string; value: string; limit: string; ratio: number }) {
  const percentage = Math.min(100, Math.round(ratio * 100));
  return <div className="p-5"><p className="text-xs font-semibold uppercase text-slate-500">{label}</p><p className="mt-2 text-2xl font-semibold text-slate-950">{value}</p><div className="mt-4 h-1.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full bg-teal-700" style={{ width: `${percentage}%` }} /></div><p className="mt-2 text-xs text-slate-500">{percentage}% of {limit}</p></div>;
}

function PlanRow({ plan, current, owner, working, onChoose }: { plan: BillingPlan; current: boolean; owner: boolean; working: boolean; onChoose: () => void }) {
  return <div className="flex flex-col gap-4 px-5 py-4 md:flex-row md:items-center">
    <div className="w-40"><p className="font-semibold text-slate-950">{plan.name}</p><p className="text-sm text-slate-500">{plan.monthly_price_usd == null ? "Custom" : plan.monthly_price_usd === 0 ? "Free" : `${formatMoney(plan.monthly_price_usd)} / month`}</p></div>
    <p className="min-w-0 flex-1 text-sm text-slate-600">{plan.features.join(" | ")}</p>
    {current ? <span className="text-sm font-semibold text-teal-700">Current plan</span> : owner && plan.id !== "free" ? <Button size="sm" variant="primary" onClick={onChoose} disabled={working}>{working ? "Opening..." : <><span>Choose plan</span><ArrowUpRight size={14} /></>}</Button> : null}
  </div>;
}

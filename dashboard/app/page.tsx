"use client";

import Image from "next/image";
import { FormEvent, ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { gsap } from "gsap";
import {
  Activity,
  AlertTriangle,
  Bell,
  CheckCircle2,
  CircleHelp,
  Command,
  CreditCard,
  ExternalLink,
  Eye,
  Gauge,
  Grid2X2,
  KeyRound,
  Link2,
  LockKeyhole,
  LogOut,
  Network,
  Plus,
  RadioTower,
  Route,
  Save,
  Search,
  Settings,
  Shield,
  ShieldCheck,
  Upload,
  Wallet,
  X
} from "lucide-react";
import {
  Area,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import styles from "./page.module.css";

type Organization = {
  id: string;
  name: string;
  slug: string;
  role: string;
};

type Session = {
  access_token: string;
  token_type: string;
  user: {
    id: string;
    email: string;
    name: string;
    email_verified: boolean;
  };
  organizations: Organization[];
};

type UsageRow = {
  requests: number;
  cost_usd: string;
  average_latency_ms?: number;
};

type DashboardSummary = {
  organization: { id: string; name: string; slug: string };
  range: { days: number; since: string };
  totals: {
    requests: number;
    cost_usd: string;
    input_tokens: number;
    output_tokens: number;
    average_latency_ms: number;
    cache_hit_rate: number;
    error_rate: number;
  };
  by_day: Array<{ date: string; requests: number; cost_usd: string }>;
  by_provider: Array<UsageRow & { provider: string }>;
  by_team: Array<UsageRow & { team: string }>;
  by_model: Array<UsageRow & { model_alias: string }>;
  api_keys: ApiKeySummary[];
  providers: Array<{
    provider: string;
    enabled: boolean;
    base_url: string | null;
    configured: boolean;
  }>;
};

type ApiKeySummary = {
  id: string;
  name: string;
  team: string;
  prefix: string;
  enabled: boolean;
  requests_per_minute: number;
  requests_per_day: number;
  tokens_per_day?: number | null;
  daily_cost_limit_usd: string;
  monthly_cost_limit_usd?: string | null;
  model_allowlist?: string[];
  provider_allowlist?: string[];
};

type RequestLog = {
  id: string;
  request_id: string | null;
  api_key_id: string;
  api_key_name: string;
  api_key_prefix: string;
  team: string;
  model_alias: string;
  provider: string;
  provider_model: string;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: string;
  billable_cost_usd: string;
  latency_ms: number;
  cache_hit: boolean;
  fallback_used: boolean;
  status: string;
  error_message: string | null;
  created_at: string;
};

type RequestLogDetail = {
  log: RequestLog;
  attempts: Array<{
    id: string;
    provider: string;
    provider_model: string;
    status: string;
    latency_ms: number;
    error_message: string | null;
    created_at: string;
  }>;
  redacted_request: string | null;
  redacted_response: string | null;
};

type GuardrailPolicy = {
  id: string;
  name: string;
  enabled: boolean;
  block_pii: boolean;
  block_secrets: boolean;
  blocked_keywords: string[];
  max_prompt_chars: number | null;
  created_at: string;
};

type GuardrailForm = {
  id?: string;
  name: string;
  enabled: boolean;
  block_pii: boolean;
  block_secrets: boolean;
  blocked_keywords: string;
  max_prompt_chars: string;
};

type BillingPlan = {
  id: string;
  name: string;
  monthly_price_usd: number | null;
  monthly_request_limit: number | null;
  monthly_cost_limit_usd: string | null;
  api_key_limit: number | null;
  provider_limit: number | null;
  seat_limit: number | null;
  features: string[];
};

type BillingSummary = {
  organization: {
    id: string;
    name: string;
    slug: string;
    plan: string;
    billing_status: string;
    stripe_customer_id: string | null;
    stripe_subscription_id: string | null;
  };
  current_plan: BillingPlan;
  plans: BillingPlan[];
  period: { start: string; end: string };
  usage: {
    requests: number;
    cost_usd: string;
    provider_cost_usd: string;
    billable_cost_usd: string;
    gross_margin_usd: string;
    api_keys: number;
    provider_credentials: number;
  };
  limits: {
    monthly_requests: number | null;
    monthly_cost_usd: string | null;
    api_keys: number | null;
    provider_credentials: number | null;
    seats: number | null;
  };
  utilization: {
    requests: number;
    cost: number;
    api_keys: number;
    provider_credentials: number;
  };
};

type AlertPolicy = {
  id: string;
  name: string;
  metric: string;
  threshold: string;
  window_minutes: number;
  channel: string;
  target: string | null;
  enabled: boolean;
  last_triggered_at: string | null;
  created_at: string;
};

type AlertEvent = {
  id: string;
  policy_id: string;
  metric: string;
  value: string;
  threshold: string;
  channel: string;
  status: string;
  details: Record<string, unknown>;
  created_at: string;
};

type EnterpriseSettings = {
  organization_id: string;
  ip_allowlist: string[];
  no_log_mode: boolean;
  data_retention_days: number;
  sso_enabled: boolean;
};

type View = "overview" | "apiKeys" | "providers" | "logs" | "guardrails" | "billing" | "alerts" | "settings";

const sessionKey = "llm_gateway_next_session";
const violet = "#4f46e5";
const teal = "#14b8a6";
const blue = "#3b82f6";
const orange = "#f97316";
const providerColors = [violet, teal, blue, orange];

const demoVolume = [
  { date: "Oct 18", requests: 1.1, errors: 0.06 },
  { date: "Oct 19", requests: 1.4, errors: 0.06 },
  { date: "Oct 20", requests: 1.9, errors: 0.08 },
  { date: "Oct 21", requests: 2.5, errors: 0.06 },
  { date: "Oct 22", requests: 2.8, errors: 0.06 },
  { date: "Oct 23", requests: 3.1, errors: 0.09 },
  { date: "Oct 24", requests: 3.2, errors: 0.06 },
  { date: "Oct 25", requests: 2.3, errors: 0.06 },
  { date: "Oct 26", requests: 4.2, errors: 0.06 }
];

const demoModels = [
  { name: "gpt-4o", cost: 3240, color: violet, pct: 85 },
  { name: "claude-3-5-sonnet", cost: 2150, color: teal, pct: 60 },
  { name: "gemini-1.5-pro", cost: 1820, color: blue, pct: 45 },
  { name: "gpt-3.5-turbo", cost: 1210, color: "#8178ec", pct: 30 }
];

const demoProviderCost = [
  { name: "OpenAI", value: 52, color: violet },
  { name: "Anthropic", value: 25, color: teal },
  { name: "Gemini", value: 18, color: blue },
  { name: "Groq", value: 5, color: orange }
];

const demoKeyRows = [
  { name: "Production Main", requests: "12.4M", cost: "$4,250.00", lastUsed: "2 mins ago" },
  { name: "Staging LLM", requests: "8.2M", cost: "$2,810.50", lastUsed: "15 mins ago" },
  { name: "Data Pipeline Batch", requests: "3.1M", cost: "$950.00", lastUsed: "1 hour ago" },
  { name: "Customer Support Bot", requests: "650K", cost: "$310.00", lastUsed: "Just now" },
  { name: "Dev Sandbox (Alice)", requests: "150K", cost: "$100.00", lastUsed: "1 day ago" }
];

const demoLogs: RequestLog[] = [
  {
    id: "demo-log-1",
    request_id: "req_7HX8a2",
    api_key_id: "demo-key-1",
    api_key_name: "Production Main",
    api_key_prefix: "gw_live_prod",
    team: "platform",
    model_alias: "gpt-4o",
    provider: "openai",
    provider_model: "gpt-4o-2024-08-06",
    input_tokens: 1240,
    output_tokens: 540,
    estimated_cost_usd: "0.00680000",
    billable_cost_usd: "0.00810000",
    latency_ms: 418,
    cache_hit: false,
    fallback_used: false,
    status: "success",
    error_message: null,
    created_at: new Date().toISOString()
  },
  {
    id: "demo-log-2",
    request_id: "req_2gLp91",
    api_key_id: "demo-key-2",
    api_key_name: "Customer Support Bot",
    api_key_prefix: "gw_live_bot",
    team: "support",
    model_alias: "claude-3-5-sonnet",
    provider: "anthropic",
    provider_model: "claude-3-5-sonnet-20241022",
    input_tokens: 920,
    output_tokens: 0,
    estimated_cost_usd: "0.00000000",
    billable_cost_usd: "0.00000000",
    latency_ms: 2301,
    cache_hit: false,
    fallback_used: true,
    status: "error",
    error_message: "Provider timeout after 30 seconds",
    created_at: new Date(Date.now() - 1000 * 60 * 14).toISOString()
  },
  {
    id: "demo-log-3",
    request_id: "req_cache_4",
    api_key_id: "demo-key-1",
    api_key_name: "Production Main",
    api_key_prefix: "gw_live_prod",
    team: "platform",
    model_alias: "gemini-1.5-pro",
    provider: "gemini",
    provider_model: "gemini-1.5-pro",
    input_tokens: 500,
    output_tokens: 220,
    estimated_cost_usd: "0.00000000",
    billable_cost_usd: "0.00000000",
    latency_ms: 41,
    cache_hit: true,
    fallback_used: false,
    status: "success",
    error_message: null,
    created_at: new Date(Date.now() - 1000 * 60 * 52).toISOString()
  }
];

const navItems: Array<{ id: View; label: string; icon: ReactNode }> = [
  { id: "overview", label: "Overview", icon: <Grid2X2 size={20} /> },
  { id: "apiKeys", label: "API Keys", icon: <KeyRound size={20} /> },
  { id: "providers", label: "Providers", icon: <Network size={20} /> },
  { id: "logs", label: "Logs", icon: <Command size={20} /> },
  { id: "guardrails", label: "Guardrails", icon: <Shield size={20} /> },
  { id: "billing", label: "Billing", icon: <CreditCard size={20} /> },
  { id: "alerts", label: "Alerts", icon: <Bell size={20} /> },
  { id: "settings", label: "Settings", icon: <Settings size={20} /> }
];

export default function DashboardPage() {
  const [session, setSession] = useState<Session | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [selectedOrgId, setSelectedOrgId] = useState("");
  const [days, setDays] = useState("7");
  const [status, setStatus] = useState("Sign in or create an account to load your dashboard.");
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const raw = window.localStorage.getItem(sessionKey);
    if (!raw) return;
    const parsed = JSON.parse(raw) as Session;
    setSession(parsed);
    setSelectedOrgId(parsed.organizations[0]?.id ?? "");
  }, []);

  useEffect(() => {
    if (session && selectedOrgId) {
      void loadDashboard();
    }
  }, [session, selectedOrgId, days]);

  const selectedOrg = useMemo(
    () => session?.organizations.find((org) => org.id === selectedOrgId),
    [session, selectedOrgId]
  );

  async function authenticate(path: "/auth/login" | "/auth/signup", payload: Record<string, string>) {
    setLoading(true);
    setError(false);
    setStatus("Authenticating...");
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    setLoading(false);

    if (!response.ok) {
      setError(true);
      setStatus(`Authentication failed (${response.status}).`);
      return;
    }

    const nextSession = (await response.json()) as Session;
    window.localStorage.setItem(sessionKey, JSON.stringify(nextSession));
    setSession(nextSession);
    setSelectedOrgId(nextSession.organizations[0]?.id ?? "");
    setStatus("Authenticated.");
  }

  async function loadDashboard() {
    if (!session || !selectedOrgId) return;
    setLoading(true);
    setError(false);
    setStatus("Loading dashboard...");
    const response = await fetch(`/orgs/${selectedOrgId}/dashboard-summary?days=${days}`, {
      headers: { Authorization: `Bearer ${session.access_token}` }
    });
    setLoading(false);

    if (response.status === 401) {
      logout();
      setError(true);
      setStatus("Session expired. Sign in again.");
      return;
    }

    if (!response.ok) {
      setError(true);
      setStatus(`Failed to load dashboard (${response.status}).`);
      return;
    }

    setSummary((await response.json()) as DashboardSummary);
    setStatus(`Loaded ${days} day view for ${selectedOrg?.name ?? "organization"}.`);
  }

  function logout() {
    window.localStorage.removeItem(sessionKey);
    setSession(null);
    setSummary(null);
    setSelectedOrgId("");
  }

  return (
    <AnimatePresence mode="wait">
      {!session ? (
        <AuthExperience key="auth" status={status} error={error} loading={loading} onSubmit={authenticate} />
      ) : (
        <GatewayApp
          key="dashboard"
          session={session}
          selectedOrgId={selectedOrgId}
          days={days}
          summary={summary}
          setSelectedOrgId={setSelectedOrgId}
          setDays={setDays}
          refreshDashboard={() => void loadDashboard()}
          logout={logout}
        />
      )}
    </AnimatePresence>
  );
}

function GatewayApp({
  session,
  selectedOrgId,
  days,
  summary,
  setSelectedOrgId,
  setDays,
  refreshDashboard,
  logout
}: {
  session: Session;
  selectedOrgId: string;
  days: string;
  summary: DashboardSummary | null;
  setSelectedOrgId: (id: string) => void;
  setDays: (days: string) => void;
  refreshDashboard: () => void;
  logout: () => void;
}) {
  const [view, setView] = useState<View>("overview");
  const [showKeyDrawer, setShowKeyDrawer] = useState(false);
  const [showProviderModal, setShowProviderModal] = useState(false);
  const shellRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!shellRef.current) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        "[data-gsap='sidebar-item']",
        { autoAlpha: 0, x: -14 },
        { autoAlpha: 1, x: 0, duration: 0.36, stagger: 0.035, ease: "power3.out" }
      );
      gsap.fromTo(
        "[data-gsap='topbar-action']",
        { autoAlpha: 0, y: -10 },
        { autoAlpha: 1, y: 0, duration: 0.32, stagger: 0.04, ease: "power3.out", delay: 0.08 }
      );
    }, shellRef);
    return () => ctx.revert();
  }, []);

  useEffect(() => {
    if (!shellRef.current) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        "[data-gsap='content-card']",
        { autoAlpha: 0, y: 18, scale: 0.985 },
        { autoAlpha: 1, y: 0, scale: 1, duration: 0.42, stagger: 0.055, ease: "power3.out" }
      );
    }, shellRef);
    return () => ctx.revert();
  }, [view]);

  function createNew() {
    if (view === "providers") {
      setShowProviderModal(true);
      return;
    }
    setView("apiKeys");
    setShowKeyDrawer(true);
  }

  return (
    <motion.main
      ref={shellRef}
      className={`${styles.appShell} min-h-screen bg-gateway-canvas text-gateway-ink`}
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -12 }}
    >
      <aside className={styles.sidebar}>
        <div className={styles.appBrand}>
          <div className={styles.appBrandMark}>G</div>
          <div>
            <strong>GatewayHQ</strong>
            <span>Infrastructure</span>
          </div>
        </div>

        <nav className={styles.sidebarNav}>
          {navItems.map((item) => (
            <button
              key={item.id}
              data-gsap="sidebar-item"
              className={`${styles.navItem} ${view === item.id ? styles.navItemActive : ""}`}
              onClick={() => setView(item.id)}
              type="button"
            >
              {item.icon}
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div className={styles.sidebarFooter}>
          <button className={styles.upgradeButton} type="button">
            <Upload size={16} />
            Upgrade Plan
          </button>
          <button className={styles.logoutButton} type="button" onClick={logout}>
            <LogOut size={16} />
            Log out
          </button>
        </div>
      </aside>

      <section className={styles.workspace}>
        <header className={styles.topbar}>
          <div className={styles.searchBox} data-gsap="topbar-action">
            <Search size={18} />
            <input placeholder="Search logs, keys, providers..." />
            <kbd>⌘</kbd>
            <kbd>K</kbd>
          </div>
          <div className={styles.topActions}>
            <button className={styles.topIconButton} data-gsap="topbar-action" type="button" aria-label="Notifications">
              <Bell size={21} />
              <span />
            </button>
            <button className={styles.topIconButton} data-gsap="topbar-action" type="button" aria-label="Help">
              <CircleHelp size={22} />
            </button>
            <button className={styles.createButton} data-gsap="topbar-action" type="button" onClick={createNew}>
              <Plus size={19} />
              Create New
            </button>
            <select className={styles.orgSelect} value={selectedOrgId} onChange={(event) => setSelectedOrgId(event.target.value)}>
              {session.organizations.map((org) => (
                <option key={org.id} value={org.id}>
                  {org.name}
                </option>
              ))}
            </select>
            <div className={styles.avatar}>{session.user.name?.charAt(0) || "A"}</div>
          </div>
        </header>

        <AnimatePresence mode="wait">
          {view === "overview" ? (
            <OverviewScreen key="overview" summary={summary} days={days} setDays={setDays} />
          ) : view === "apiKeys" ? (
            <ApiKeysScreen
              key="apiKeys"
              summary={summary}
              organizationId={selectedOrgId}
              token={session.access_token}
              onCreate={() => setShowKeyDrawer(true)}
              onSaved={refreshDashboard}
            />
          ) : view === "providers" ? (
            <ProvidersScreen key="providers" summary={summary} onAdd={() => setShowProviderModal(true)} />
          ) : view === "logs" ? (
            <LogsScreen key="logs" organizationId={selectedOrgId} token={session.access_token} />
          ) : view === "guardrails" ? (
            <GuardrailsScreen key="guardrails" organizationId={selectedOrgId} token={session.access_token} />
          ) : view === "billing" ? (
            <BillingScreen key="billing" organizationId={selectedOrgId} token={session.access_token} />
          ) : view === "alerts" ? (
            <AlertsScreen key="alerts" organizationId={selectedOrgId} token={session.access_token} />
          ) : view === "settings" ? (
            <EnterpriseSettingsScreen key="settings" organizationId={selectedOrgId} token={session.access_token} />
          ) : (
            <PlaceholderScreen key={view} view={view} />
          )}
        </AnimatePresence>
      </section>

      <AnimatePresence>
        {showKeyDrawer ? (
          <CreateKeyDrawer
            organizationId={selectedOrgId}
            token={session.access_token}
            onCreated={refreshDashboard}
            onClose={() => setShowKeyDrawer(false)}
          />
        ) : null}
      </AnimatePresence>
      <AnimatePresence>
        {showProviderModal ? (
          <ProviderCredentialModal
            organizationId={selectedOrgId}
            token={session.access_token}
            onSaved={refreshDashboard}
            onClose={() => setShowProviderModal(false)}
          />
        ) : null}
      </AnimatePresence>
    </motion.main>
  );
}

function OverviewScreen({
  summary,
  days,
  setDays
}: {
  summary: DashboardSummary | null;
  days: string;
  setDays: (days: string) => void;
}) {
  const totals = summary?.totals;
  const providerData = buildProviderData(summary);
  const modelData = buildModelData(summary);
  const volumeData = buildVolumeData(summary);
  const keyRows = buildKeyRows(summary);

  return (
    <motion.div className={styles.pageContent} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className={styles.pageHeader}>
        <div>
          <h1>Overview</h1>
          <p>Monitor your global API traffic, performance, and spending.</p>
        </div>
        <div className={styles.rangeTabs}>
          {[
            ["1", "24h"],
            ["7", "7d"],
            ["30", "30d"],
            ["90", "Billing Period"],
            ["365", "Custom"]
          ].map(([value, label]) => (
            <button key={value} className={days === value ? styles.rangeActive : ""} onClick={() => setDays(value)} type="button">
              {label}
            </button>
          ))}
        </div>
      </div>

      <section className={styles.metricGrid}>
        <MetricCard label="Total Requests" value={formatCompactRequests(totals?.requests) || "24.5M"} badge="+12.5%" chart="bars" />
        <MetricCard label="Total Cost" value={`$${formatMoney(Number(totals?.cost_usd ?? 8420.5))}`} badge="+5.2%" tone="red" detail="OpenAI 45% · Anthropic 30%" />
        <MetricCard label="Cache Hit Rate" value={`${((totals?.cache_hit_rate ?? 0.428) * 100).toFixed(1)}%`} progress={totals?.cache_hit_rate ?? 0.428} positive />
        <MetricCard label="Error Rate" value={`${((totals?.error_rate ?? 0.0004) * 100).toFixed(2)}%`} detail="System healthy. 12 errors in 7d." quiet />
      </section>

      <Card className={styles.volumeCard}>
        <CardTitle title="Request Volume" action="•••" />
        <div className={styles.chartShell}>
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={volumeData} margin={{ top: 16, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="#e5e7f2" vertical={false} />
              <XAxis dataKey="date" tick={false} axisLine={false} tickLine={false} />
              <YAxis hide domain={[0, "dataMax + 0.7"]} />
              <Tooltip content={<VolumeTooltip />} />
              <Area type="monotone" dataKey="requests" stroke="none" fill="#efefff" />
              <Line type="monotone" dataKey="requests" stroke="#4338ff" strokeWidth={2.5} dot={false} />
              <Line type="monotone" dataKey="errors" stroke="#ff7171" strokeWidth={1.5} strokeDasharray="3 4" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <section className={styles.splitGrid}>
        <Card>
          <CardTitle title="Cost by Model" />
          <div className={styles.modelList}>
            {modelData.map((model) => (
              <div key={model.name} className={styles.modelRow}>
                <div>
                  <span>{model.name}</span>
                  <strong>${model.cost.toLocaleString()}</strong>
                </div>
                <div className={styles.track}>
                  <span style={{ width: `${model.pct}%`, background: model.color }} />
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardTitle title="Cost by Provider" />
          <div className={styles.providerCost}>
            <div className={styles.providerLegend}>
              {providerData.map((provider) => (
                <div key={provider.name}>
                  <span style={{ background: provider.color }} />
                  <p>{provider.name}</p>
                  <strong>{provider.value}%</strong>
                </div>
              ))}
            </div>
            <div className={styles.donutWrap}>
              <ResponsiveContainer width="100%" height={220}>
                <PieChart>
                  <Pie data={providerData} dataKey="value" innerRadius={58} outerRadius={92} paddingAngle={0}>
                    {providerData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Pie>
                </PieChart>
              </ResponsiveContainer>
              <div className={styles.donutCenter}>
                <span>Total</span>
                <strong>$8.4k</strong>
              </div>
            </div>
          </div>
        </Card>
      </section>

      <Card className={styles.tableCard}>
        <CardTitle title="Top API Keys by Usage" action="View All" />
        <DataTable columns={["Key Name", "Requests", "Cost", "Last Used"]} rows={keyRows.map((row) => [row.name, row.requests, row.cost, row.lastUsed])} keyIcon />
      </Card>
    </motion.div>
  );
}

function ApiKeysScreen({
  summary,
  organizationId,
  token,
  onCreate,
  onSaved
}: {
  summary: DashboardSummary | null;
  organizationId: string;
  token: string;
  onCreate: () => void;
  onSaved: () => void;
}) {
  const keys = summary?.api_keys ?? [];
  const [editing, setEditing] = useState<ApiKeySummary | null>(null);
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing) return;
    setSaving(true);
    setMessage("");
    const form = new FormData(event.currentTarget);
    const response = await fetch(`/orgs/${organizationId}/api-keys/${editing.id}`, {
      method: "PUT",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        name: String(form.get("name") || editing.name),
        team: String(form.get("team") || editing.team),
        enabled: form.get("enabled") === "on",
        requests_per_minute: Number(form.get("requests_per_minute") || editing.requests_per_minute),
        requests_per_day: Number(form.get("requests_per_day") || editing.requests_per_day),
        tokens_per_day: String(form.get("tokens_per_day") || "").trim() ? Number(form.get("tokens_per_day")) : null,
        daily_cost_limit_usd: Number(String(form.get("daily_cost_limit_usd") || "0").replace(/[$,\s]/g, "")),
        monthly_cost_limit_usd: String(form.get("monthly_cost_limit_usd") || "").trim()
          ? Number(String(form.get("monthly_cost_limit_usd")).replace(/[$,\s]/g, ""))
          : null,
        model_allowlist: splitAllowlist(String(form.get("model_allowlist") || "")),
        provider_allowlist: splitAllowlist(String(form.get("provider_allowlist") || ""))
      })
    });
    setSaving(false);
    if (!response.ok) {
      setMessage(`Could not update key (${response.status}).`);
      return;
    }
    setMessage("API key updated.");
    setEditing(null);
    onSaved();
  }

  return (
    <motion.div className={styles.pageContent} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className={styles.pageHeader}>
        <div>
          <h1>API Keys</h1>
          <p>Manage and provision access keys for your applications.</p>
        </div>
        <button className={styles.createButton} type="button" onClick={onCreate}>
          <Plus size={18} />
          New Key
        </button>
      </div>
      {message ? <div className={message.includes("Could not") ? styles.errorAlert : styles.successAlert}>{message}</div> : null}
      <section className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_420px]">
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="bg-[#f0f2ff] text-xs uppercase tracking-wide text-slate-600">
                <tr>
                  <th className="border-b border-gateway-line px-4 py-3">Key</th>
                  <th className="border-b border-gateway-line px-4 py-3">Prefix</th>
                  <th className="border-b border-gateway-line px-4 py-3">Limits</th>
                  <th className="border-b border-gateway-line px-4 py-3">Allowlists</th>
                  <th className="border-b border-gateway-line px-4 py-3">Status</th>
                  <th className="border-b border-gateway-line px-4 py-3"></th>
                </tr>
              </thead>
              <tbody>
                {(keys.length ? keys : []).map((key) => (
                  <tr key={key.id} className={editing?.id === key.id ? "bg-indigo-50" : ""}>
                    <td className="border-b border-slate-200 px-4 py-3">
                      <div className="flex items-center gap-2">
                        <KeyRound size={16} />
                        <div>
                          <strong>{key.name}</strong>
                          <span className="block text-xs text-gateway-muted">{key.team}</span>
                        </div>
                      </div>
                    </td>
                    <td className="border-b border-slate-200 px-4 py-3 font-mono text-xs">{key.prefix}...</td>
                    <td className="border-b border-slate-200 px-4 py-3 text-xs">
                      {key.requests_per_minute.toLocaleString()}/min · {key.requests_per_day.toLocaleString()}/day
                    </td>
                    <td className="border-b border-slate-200 px-4 py-3 text-xs text-slate-600">
                      <span className="block">Models: {displayAllowlist(key.model_allowlist)}</span>
                      <span className="block">Providers: {displayAllowlist(key.provider_allowlist)}</span>
                    </td>
                    <td className="border-b border-slate-200 px-4 py-3">
                      <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${key.enabled ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"}`}>
                        {key.enabled ? "Active" : "Disabled"}
                      </span>
                    </td>
                    <td className="border-b border-slate-200 px-4 py-3 text-right">
                      <button className={styles.secondaryAction} type="button" onClick={() => setEditing(key)}>
                        Edit
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!keys.length ? <div className="p-6 text-sm text-gateway-muted">No API keys yet. Create one to route traffic through the gateway.</div> : null}
        </Card>

        <Card className="p-5">
          {editing ? (
            <form className="grid gap-4" onSubmit={submit}>
              <div>
                <h2 className="text-xl font-bold">Edit API key</h2>
                <p className="mt-1 text-sm text-gateway-muted">Update metadata, rate limits, and route access rules.</p>
              </div>
              <label className={styles.drawerField}>
                <span>Name</span>
                <input name="name" defaultValue={editing.name} />
              </label>
              <label className={styles.drawerField}>
                <span>Team</span>
                <input name="team" defaultValue={editing.team} />
              </label>
              <label className="flex items-center justify-between rounded-lg border border-gateway-line bg-white px-3 py-3 text-sm">
                <span>Enabled</span>
                <input name="enabled" type="checkbox" defaultChecked={editing.enabled} />
              </label>
              <div className={styles.inputPair}>
                <InputWithSuffix name="requests_per_minute" value={String(editing.requests_per_minute)} suffix="/min" />
                <InputWithSuffix name="requests_per_day" value={String(editing.requests_per_day)} suffix="/day" />
              </div>
              <div className={styles.inputPair}>
                <InputWithSuffix name="daily_cost_limit_usd" value={editing.daily_cost_limit_usd} suffix="/day" />
                <InputWithSuffix name="monthly_cost_limit_usd" value={editing.monthly_cost_limit_usd ?? ""} suffix="/mo" />
              </div>
              <label className={styles.drawerField}>
                <span>Token Limit Per Day</span>
                <input name="tokens_per_day" defaultValue={editing.tokens_per_day ?? ""} />
              </label>
              <label className={styles.drawerField}>
                <span>Model Allowlist</span>
                <textarea className="min-h-20 resize-y rounded-lg border border-gateway-line px-3 py-2 text-sm" name="model_allowlist" defaultValue={(editing.model_allowlist ?? []).join("\n")} />
              </label>
              <label className={styles.drawerField}>
                <span>Provider Allowlist</span>
                <textarea className="min-h-20 resize-y rounded-lg border border-gateway-line px-3 py-2 text-sm" name="provider_allowlist" defaultValue={(editing.provider_allowlist ?? []).join("\n")} />
              </label>
              <div className="flex justify-end gap-3">
                <button className={styles.textButton} type="button" onClick={() => setEditing(null)}>
                  Cancel
                </button>
                <button className={styles.createButton} type="submit" disabled={saving}>
                  {saving ? <Activity size={17} className={styles.spin} /> : <Save size={17} />}
                  {saving ? "Saving..." : "Save"}
                </button>
              </div>
            </form>
          ) : (
            <div className="grid min-h-80 place-items-center text-center text-gateway-muted">
              <div>
                <KeyRound className="mx-auto text-gateway-violet" size={34} />
                <h2 className="mt-4 text-xl font-bold text-gateway-ink">Select a key</h2>
                <p className="mt-2 text-sm">Edit name, limits, and model/provider allowlists.</p>
              </div>
            </div>
          )}
        </Card>
      </section>
    </motion.div>
  );
}

function ProvidersScreen({ summary, onAdd }: { summary: DashboardSummary | null; onAdd: () => void }) {
  const providers = summary?.providers.length
    ? summary.providers.map((provider, index) => ({
        name: titleCase(provider.provider),
        status: provider.configured ? "Configured" : "Missing credential",
        color: providerColors[index % providerColors.length],
        url: provider.base_url || "Default endpoint"
      }))
    : [
        { name: "OpenAI", status: "Configured", color: teal, url: "https://api.openai.com/v1" },
        { name: "Anthropic", status: "Configured", color: violet, url: "Default endpoint" },
        { name: "Gemini", status: "Not configured", color: blue, url: "Default endpoint" }
      ];

  return (
    <motion.div className={styles.pageContent} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className={styles.pageHeader}>
        <div>
          <h1>Model Providers</h1>
          <p>Manage upstream LLM credentials and routing.</p>
        </div>
        <button className={styles.createButton} type="button" onClick={onAdd}>
          <Plus size={18} />
          Add Provider
        </button>
      </div>
      <section className={styles.providerGrid}>
        {providers.map((provider) => (
          <Card key={provider.name}>
            <div className={styles.providerCardHeader}>
              <span style={{ background: provider.color }}>{provider.name.charAt(0)}</span>
              <div>
                <h2>{provider.name}</h2>
                <p>{provider.status}</p>
              </div>
            </div>
            <p className={styles.providerUrl}>{provider.url}</p>
            <button className={styles.secondaryAction} type="button" onClick={onAdd}>
              Configure
            </button>
          </Card>
        ))}
      </section>
    </motion.div>
  );
}

function LogsScreen({ organizationId, token }: { organizationId: string; token: string }) {
  const [logs, setLogs] = useState<RequestLog[]>([]);
  const [selectedLog, setSelectedLog] = useState<RequestLogDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState("all");
  const [providerFilter, setProviderFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    void loadLogs();
  }, [organizationId, token, statusFilter, providerFilter]);

  async function loadLogs() {
    setLoading(true);
    setMessage("");
    const params = new URLSearchParams({ limit: "100" });
    if (statusFilter !== "all") params.set("status", statusFilter);
    if (providerFilter !== "all") params.set("provider", providerFilter);
    if (query.trim()) params.set("q", query.trim());
    const response = await fetch(`/orgs/${organizationId}/request-logs?${params.toString()}`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    setLoading(false);
    if (!response.ok) {
      setMessage(`Could not load logs (${response.status}).`);
      setLogs(demoLogs);
      setSelectedLog({ log: demoLogs[0], attempts: [], redacted_request: null, redacted_response: null });
      return;
    }
    const body = (await response.json()) as { data: RequestLog[] };
    const nextLogs = body.data.length ? body.data : demoLogs;
    setLogs(nextLogs);
    setSelectedLog(nextLogs[0] ? { log: nextLogs[0], attempts: [], redacted_request: null, redacted_response: null } : null);
    if (!body.data.length) {
      setMessage("No production logs yet. Showing sample debugging data.");
    }
  }

  async function selectLog(log: RequestLog) {
    setSelectedLog({ log, attempts: [], redacted_request: null, redacted_response: null });
    if (log.id.startsWith("demo-")) return;
    const response = await fetch(`/orgs/${organizationId}/request-logs/${log.id}`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    if (!response.ok) return;
    setSelectedLog((await response.json()) as RequestLogDetail);
  }

  return (
    <motion.div className={styles.pageContent} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className={styles.pageHeader}>
        <div>
          <h1>Request Logs</h1>
          <p>Search, filter, and debug LLM traffic for this organization.</p>
        </div>
        <button className={styles.createButton} type="button" onClick={() => void loadLogs()}>
          {loading ? <Activity size={18} className={styles.spin} /> : <Search size={18} />}
          Refresh
        </button>
      </div>

      <Card className="p-4">
        <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_160px_160px_auto]">
          <label className="flex h-11 items-center gap-2 rounded-lg border border-gateway-line bg-white px-3 text-gateway-muted">
            <Search size={17} />
            <input
              className="min-w-0 flex-1 bg-transparent text-sm text-gateway-ink outline-none placeholder:text-slate-400"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") void loadLogs();
              }}
              placeholder="Search request ID, model, provider, key, error..."
            />
          </label>
          <select className="h-11 rounded-lg border border-gateway-line bg-white px-3 text-sm" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
            <option value="all">All statuses</option>
            <option value="success">Success</option>
            <option value="error">Error</option>
            <option value="blocked">Blocked</option>
          </select>
          <select className="h-11 rounded-lg border border-gateway-line bg-white px-3 text-sm" value={providerFilter} onChange={(event) => setProviderFilter(event.target.value)}>
            <option value="all">All providers</option>
            <option value="openai">OpenAI</option>
            <option value="anthropic">Anthropic</option>
            <option value="gemini">Gemini</option>
            <option value="groq">Groq</option>
            <option value="fake">Fake</option>
          </select>
          <button className="h-11 rounded-lg bg-gateway-violet px-5 text-sm font-bold text-white" type="button" onClick={() => void loadLogs()}>
            Apply
          </button>
        </div>
        {message ? <p className="mt-3 text-sm text-gateway-muted">{message}</p> : null}
      </Card>

      <section className="grid gap-6 xl:grid-cols-[minmax(0,1.4fr)_420px]">
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="bg-[#f0f2ff] text-xs uppercase tracking-wide text-slate-600">
                <tr>
                  <th className="border-b border-gateway-line px-4 py-3">Time</th>
                  <th className="border-b border-gateway-line px-4 py-3">Status</th>
                  <th className="border-b border-gateway-line px-4 py-3">Model</th>
                  <th className="border-b border-gateway-line px-4 py-3">Provider</th>
                  <th className="border-b border-gateway-line px-4 py-3">Key</th>
                  <th className="border-b border-gateway-line px-4 py-3">Latency</th>
                  <th className="border-b border-gateway-line px-4 py-3">Cost</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((log) => (
                  <tr
                    key={log.id}
                    className={`cursor-pointer transition hover:bg-indigo-50/60 ${selectedLog?.log.id === log.id ? "bg-indigo-50" : ""}`}
                    onClick={() => void selectLog(log)}
                  >
                    <td className="border-b border-slate-200 px-4 py-3 font-mono text-xs text-slate-600">{formatLogTime(log.created_at)}</td>
                    <td className="border-b border-slate-200 px-4 py-3">
                      <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${statusBadgeClass(log.status)}`}>
                        {log.status}
                      </span>
                    </td>
                    <td className="border-b border-slate-200 px-4 py-3 font-mono">{log.model_alias}</td>
                    <td className="border-b border-slate-200 px-4 py-3">{titleCase(log.provider)}</td>
                    <td className="border-b border-slate-200 px-4 py-3">{log.api_key_name}</td>
                    <td className="border-b border-slate-200 px-4 py-3">{log.latency_ms}ms</td>
                    <td className="border-b border-slate-200 px-4 py-3">${Number(log.billable_cost_usd).toFixed(4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="p-5">
          {selectedLog ? (
            <div className="grid gap-5">
              <div>
                <p className="text-xs font-bold uppercase tracking-wide text-gateway-muted">Selected request</p>
                <h2 className="mt-1 break-all font-mono text-lg">{selectedLog.log.request_id || selectedLog.log.id}</h2>
              </div>
              <div className="grid grid-cols-2 gap-3 text-sm">
                <DetailStat label="Status" value={selectedLog.log.status} />
                <DetailStat label="Latency" value={`${selectedLog.log.latency_ms}ms`} />
                <DetailStat label="Input" value={`${selectedLog.log.input_tokens} tok`} />
                <DetailStat label="Output" value={`${selectedLog.log.output_tokens} tok`} />
                <DetailStat label="Cache" value={selectedLog.log.cache_hit ? "Hit" : "Miss"} />
                <DetailStat label="Fallback" value={selectedLog.log.fallback_used ? "Used" : "No"} />
              </div>
              {selectedLog.log.error_message ? (
                <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{selectedLog.log.error_message}</div>
              ) : null}
              <div>
                <h3 className="mb-2 font-semibold">Provider attempts</h3>
                <div className="grid gap-2">
                  {(selectedLog.attempts.length ? selectedLog.attempts : [{ id: "current", provider: selectedLog.log.provider, provider_model: selectedLog.log.provider_model, status: selectedLog.log.status, latency_ms: selectedLog.log.latency_ms, error_message: selectedLog.log.error_message, created_at: selectedLog.log.created_at }]).map((attempt) => (
                    <div key={attempt.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
                      <div className="flex items-center justify-between gap-3">
                        <strong>{titleCase(attempt.provider)}</strong>
                        <span>{attempt.latency_ms}ms</span>
                      </div>
                      <p className="mt-1 font-mono text-xs text-slate-600">{attempt.provider_model}</p>
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <h3 className="mb-2 font-semibold">Redacted payload</h3>
                <pre className="max-h-44 overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-100">
                  {selectedLog.redacted_request || '{"messages":"redacted or not captured"}'}
                </pre>
              </div>
            </div>
          ) : (
            <div className="grid min-h-72 place-items-center text-center text-gateway-muted">No request selected.</div>
          )}
        </Card>
      </section>
    </motion.div>
  );
}

function GuardrailsScreen({ organizationId, token }: { organizationId: string; token: string }) {
  const [policies, setPolicies] = useState<GuardrailPolicy[]>([]);
  const [form, setForm] = useState<GuardrailForm>(() => emptyGuardrailForm());
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    void loadPolicies();
  }, [organizationId, token]);

  async function loadPolicies() {
    setLoading(true);
    setMessage("");
    const response = await fetch(`/orgs/${organizationId}/guardrail-policies`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    setLoading(false);
    if (!response.ok) {
      setMessage(`Could not load guardrails (${response.status}).`);
      return;
    }
    const body = (await response.json()) as { data: GuardrailPolicy[] };
    setPolicies(body.data);
    if (!body.data.length) {
      setMessage("No guardrails configured yet. Create a baseline policy before production traffic.");
    }
  }

  async function savePolicy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setMessage("");
    const payload = {
      name: form.name.trim() || "Safety baseline",
      enabled: form.enabled,
      block_pii: form.block_pii,
      block_secrets: form.block_secrets,
      blocked_keywords: form.blocked_keywords
        .split(/[\n,]/)
        .map((keyword) => keyword.trim())
        .filter(Boolean),
      max_prompt_chars: form.max_prompt_chars ? Number(form.max_prompt_chars) : null
    };
    const path = form.id
      ? `/orgs/${organizationId}/guardrail-policies/${form.id}`
      : `/orgs/${organizationId}/guardrail-policies`;
    const response = await fetch(path, {
      method: form.id ? "PUT" : "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json"
      },
      body: JSON.stringify(payload)
    });
    setSaving(false);
    if (!response.ok) {
      setMessage(`Could not save guardrail (${response.status}).`);
      return;
    }
    setMessage(form.id ? "Guardrail policy updated." : "Guardrail policy created.");
    setForm(emptyGuardrailForm());
    await loadPolicies();
  }

  function editPolicy(policy: GuardrailPolicy) {
    setForm({
      id: policy.id,
      name: policy.name,
      enabled: policy.enabled,
      block_pii: policy.block_pii,
      block_secrets: policy.block_secrets,
      blocked_keywords: policy.blocked_keywords.join("\n"),
      max_prompt_chars: policy.max_prompt_chars ? String(policy.max_prompt_chars) : ""
    });
  }

  const enabledCount = policies.filter((policy) => policy.enabled).length;
  const keywordCount = policies.reduce((count, policy) => count + policy.blocked_keywords.length, 0);

  return (
    <motion.div className={styles.pageContent} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className={styles.pageHeader}>
        <div>
          <h1>Guardrails</h1>
          <p>Block risky prompts before they reach upstream model providers.</p>
        </div>
        <button className={styles.createButton} type="button" onClick={() => setForm(emptyGuardrailForm())}>
          <Plus size={18} />
          New Policy
        </button>
      </div>

      <section className="grid gap-4 xl:grid-cols-3">
        <Card className="p-5">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-gateway-muted">Active policies</p>
              <strong className="mt-2 block text-3xl">{enabledCount}</strong>
            </div>
            <span className="grid h-11 w-11 place-items-center rounded-lg bg-indigo-50 text-gateway-violet">
              <ShieldCheck size={23} />
            </span>
          </div>
        </Card>
        <Card className="p-5">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-gateway-muted">Blocked keywords</p>
              <strong className="mt-2 block text-3xl">{keywordCount}</strong>
            </div>
            <span className="grid h-11 w-11 place-items-center rounded-lg bg-rose-50 text-rose-600">
              <AlertTriangle size={23} />
            </span>
          </div>
        </Card>
        <Card className="p-5">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-gateway-muted">Decision logging</p>
              <strong className="mt-2 block text-3xl">On</strong>
            </div>
            <span className="grid h-11 w-11 place-items-center rounded-lg bg-emerald-50 text-emerald-600">
              <CheckCircle2 size={23} />
            </span>
          </div>
        </Card>
      </section>

      <section className="grid gap-6 xl:grid-cols-[minmax(0,1.1fr)_520px]">
        <Card className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-gateway-line p-5">
            <div>
              <h2 className="text-xl font-bold">Policies</h2>
              <p className="mt-1 text-sm text-gateway-muted">Evaluated in creation order for each gateway request.</p>
            </div>
            <button className={styles.secondaryAction} type="button" onClick={() => void loadPolicies()}>
              {loading ? <Activity size={17} className={styles.spin} /> : <Search size={17} />}
              Refresh
            </button>
          </div>
          <div className="grid divide-y divide-slate-200">
            {policies.length ? (
              policies.map((policy) => (
                <button
                  key={policy.id}
                  className={`grid gap-3 p-5 text-left transition hover:bg-indigo-50/50 ${form.id === policy.id ? "bg-indigo-50" : ""}`}
                  type="button"
                  onClick={() => editPolicy(policy)}
                >
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <span className={`h-2.5 w-2.5 rounded-full ${policy.enabled ? "bg-emerald-500" : "bg-slate-300"}`} />
                      <strong className="text-base">{policy.name}</strong>
                    </div>
                    <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${policy.enabled ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"}`}>
                      {policy.enabled ? "Enabled" : "Disabled"}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-2 text-xs font-semibold text-slate-600">
                    {policy.block_pii ? <span className="rounded-full bg-rose-50 px-2.5 py-1 text-rose-700">PII</span> : null}
                    {policy.block_secrets ? <span className="rounded-full bg-amber-50 px-2.5 py-1 text-amber-700">Secrets</span> : null}
                    {policy.max_prompt_chars ? <span className="rounded-full bg-blue-50 px-2.5 py-1 text-blue-700">{policy.max_prompt_chars.toLocaleString()} chars</span> : null}
                    {policy.blocked_keywords.slice(0, 4).map((keyword) => (
                      <span key={keyword} className="rounded-full bg-indigo-50 px-2.5 py-1 text-indigo-700">
                        {keyword}
                      </span>
                    ))}
                  </div>
                </button>
              ))
            ) : (
              <div className="grid min-h-64 place-items-center p-8 text-center">
                <div>
                  <Shield size={34} className="mx-auto text-gateway-violet" />
                  <h3 className="mt-4 text-lg font-bold">No policies yet</h3>
                  <p className="mt-2 max-w-sm text-sm text-gateway-muted">Create a baseline policy to block secrets, PII, long prompts, and custom restricted terms.</p>
                </div>
              </div>
            )}
          </div>
        </Card>

        <Card className="p-5">
          <form className="grid gap-5" onSubmit={savePolicy}>
            <div>
              <h2 className="text-xl font-bold">{form.id ? "Edit policy" : "Create policy"}</h2>
              <p className="mt-1 text-sm text-gateway-muted">Changes apply to new requests immediately.</p>
            </div>

            <label className={styles.drawerField}>
              <span>Policy Name</span>
              <input value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
            </label>

            <div className="grid gap-3 rounded-lg border border-gateway-line bg-slate-50 p-4">
              <ToggleRow
                title="Policy enabled"
                description="Evaluate this policy on every request."
                checked={form.enabled}
                onChange={(enabled) => setForm({ ...form, enabled })}
              />
              <ToggleRow
                title="Block PII"
                description="Detect email addresses and common phone formats."
                checked={form.block_pii}
                onChange={(block_pii) => setForm({ ...form, block_pii })}
              />
              <ToggleRow
                title="Block secrets"
                description="Detect API keys, tokens, AWS keys, and private-key headers."
                checked={form.block_secrets}
                onChange={(block_secrets) => setForm({ ...form, block_secrets })}
              />
            </div>

            <label className={styles.drawerField}>
              <span>Prompt Character Limit</span>
              <input
                value={form.max_prompt_chars}
                onChange={(event) => setForm({ ...form, max_prompt_chars: event.target.value.replace(/\D/g, "") })}
                inputMode="numeric"
                placeholder="Example: 12000"
              />
            </label>

            <label className={styles.drawerField}>
              <span>Blocked Keywords</span>
              <textarea
                className="min-h-28 resize-y rounded-lg border border-gateway-line bg-white px-3 py-3 text-sm outline-none focus:border-gateway-violet"
                value={form.blocked_keywords}
                onChange={(event) => setForm({ ...form, blocked_keywords: event.target.value })}
                placeholder="One keyword per line or comma-separated"
              />
            </label>

            {message ? <div className={message.includes("Could not") ? styles.errorAlert : styles.successAlert}>{message}</div> : null}

            <div className="flex justify-end gap-3">
              {form.id ? (
                <button className={styles.textButton} type="button" onClick={() => setForm(emptyGuardrailForm())}>
                  Cancel edit
                </button>
              ) : null}
              <button className={styles.createButton} type="submit" disabled={saving}>
                {saving ? <Activity size={17} className={styles.spin} /> : <Save size={17} />}
                {saving ? "Saving..." : form.id ? "Save Policy" : "Create Policy"}
              </button>
            </div>
          </form>
        </Card>
      </section>
    </motion.div>
  );
}

function ToggleRow({
  title,
  description,
  checked,
  onChange
}: {
  title: string;
  description: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex items-center justify-between gap-4 rounded-lg bg-white p-3">
      <span>
        <strong className="block text-sm">{title}</strong>
        <small className="mt-1 block text-xs text-gateway-muted">{description}</small>
      </span>
      <button
        className={`relative h-7 w-12 rounded-full transition ${checked ? "bg-gateway-violet" : "bg-slate-300"}`}
        type="button"
        onClick={() => onChange(!checked)}
        aria-pressed={checked}
      >
        <span className={`absolute top-1 h-5 w-5 rounded-full bg-white shadow transition ${checked ? "left-6" : "left-1"}`} />
      </button>
    </label>
  );
}

function emptyGuardrailForm(): GuardrailForm {
  return {
    name: "Safety baseline",
    enabled: true,
    block_pii: true,
    block_secrets: true,
    blocked_keywords: "classified\ninternal-only\ncredential dump",
    max_prompt_chars: "12000"
  };
}

function BillingScreen({ organizationId, token }: { organizationId: string; token: string }) {
  const [summary, setSummary] = useState<BillingSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [busyPlan, setBusyPlan] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    void loadBilling();
  }, [organizationId, token]);

  async function loadBilling() {
    setLoading(true);
    setMessage("");
    const response = await fetch(`/orgs/${organizationId}/billing/summary`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    setLoading(false);
    if (!response.ok) {
      setMessage(`Could not load billing (${response.status}).`);
      return;
    }
    setSummary((await response.json()) as BillingSummary);
  }

  async function startCheckout(plan: string) {
    setBusyPlan(plan);
    setMessage("");
    const response = await fetch(`/orgs/${organizationId}/billing/checkout`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json"
      },
      body: JSON.stringify({ plan })
    });
    setBusyPlan("");
    if (!response.ok) {
      setMessage(`Could not start checkout (${response.status}). Owner access is required.`);
      return;
    }
    const body = (await response.json()) as { url: string; provider: string };
    setMessage(body.provider === "development" ? "Development checkout link created. Add Stripe keys for live checkout." : "Redirecting to Stripe checkout.");
    window.open(body.url, "_blank", "noopener,noreferrer");
  }

  async function openPortal() {
    setBusyPlan("portal");
    setMessage("");
    const response = await fetch(`/orgs/${organizationId}/billing/portal`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` }
    });
    setBusyPlan("");
    if (!response.ok) {
      setMessage(`Could not open portal (${response.status}). Owner access is required.`);
      return;
    }
    const body = (await response.json()) as { url: string; provider: string };
    setMessage(body.provider === "development" ? "Development billing portal link created." : "Opening Stripe billing portal.");
    window.open(body.url, "_blank", "noopener,noreferrer");
  }

  async function exportUsage() {
    setBusyPlan("export");
    setMessage("");
    const response = await fetch(`/orgs/${organizationId}/usage/export?days=30`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    setBusyPlan("");
    if (!response.ok) {
      setMessage(`Could not export usage (${response.status}).`);
      return;
    }
    const blob = await response.blob();
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `gateway-usage-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
    setMessage("Usage export generated.");
  }

  const plans = summary?.plans ?? [];

  return (
    <motion.div className={styles.pageContent} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className={styles.pageHeader}>
        <div>
          <h1>Billing</h1>
          <p>Manage subscription status, plan limits, and billing-period usage.</p>
        </div>
        <button className={styles.createButton} type="button" onClick={openPortal} disabled={busyPlan === "portal"}>
          {busyPlan === "portal" ? <Activity size={18} className={styles.spin} /> : <ExternalLink size={18} />}
          Billing Portal
        </button>
      </div>

      {message ? <div className={message.includes("Could not") ? styles.errorAlert : styles.successAlert}>{message}</div> : null}

      <section className="grid gap-4 xl:grid-cols-4">
        <Card className="p-5">
          <p className="text-xs font-bold uppercase tracking-wide text-gateway-muted">Current plan</p>
          <strong className="mt-2 block text-3xl">{summary?.current_plan.name ?? "Loading"}</strong>
          <span className="mt-2 block text-sm text-gateway-muted">{titleCase(summary?.organization.billing_status ?? "loading")}</span>
        </Card>
        <UsageLimitCard label="Requests" value={summary?.usage.requests ?? 0} limit={summary?.limits.monthly_requests ?? null} utilization={summary?.utilization.requests ?? 0} />
        <UsageLimitCard label="Spend" value={Number(summary?.usage.cost_usd ?? 0)} limit={summary?.limits.monthly_cost_usd ? Number(summary.limits.monthly_cost_usd) : null} utilization={summary?.utilization.cost ?? 0} money />
        <UsageLimitCard label="API Keys" value={summary?.usage.api_keys ?? 0} limit={summary?.limits.api_keys ?? null} utilization={summary?.utilization.api_keys ?? 0} />
      </section>

      <section className="grid gap-6 xl:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
        <Card className="p-5">
          <div className="flex items-center justify-between gap-4">
            <div>
              <h2 className="text-xl font-bold">Billing period</h2>
              <p className="mt-1 text-sm text-gateway-muted">
                {summary ? `${formatDate(summary.period.start)} - ${formatDate(summary.period.end)}` : "Loading period..."}
              </p>
            </div>
            <span className="grid h-11 w-11 place-items-center rounded-lg bg-indigo-50 text-gateway-violet">
              <Wallet size={23} />
            </span>
          </div>
          <div className="mt-6 grid gap-3 text-sm">
            <BillingFact label="Provider credentials" value={limitText(summary?.usage.provider_credentials ?? 0, summary?.limits.provider_credentials ?? null)} />
            <BillingFact label="Provider cost" value={`$${formatMoney(Number(summary?.usage.provider_cost_usd ?? 0))}`} />
            <BillingFact label="Billable revenue" value={`$${formatMoney(Number(summary?.usage.billable_cost_usd ?? 0))}`} />
            <BillingFact label="Gross margin" value={`$${formatMoney(Number(summary?.usage.gross_margin_usd ?? 0))}`} />
            <BillingFact label="Seats" value={summary?.limits.seats ? `${summary.limits.seats} included` : "Unlimited"} />
            <BillingFact label="Stripe customer" value={summary?.organization.stripe_customer_id ?? "Not created yet"} />
            <BillingFact label="Subscription" value={summary?.organization.stripe_subscription_id ?? "No active subscription"} />
          </div>
          <button className={`${styles.secondaryAction} mt-5 w-full justify-center`} type="button" onClick={() => void exportUsage()} disabled={busyPlan === "export"}>
            {busyPlan === "export" ? <Activity size={17} className={styles.spin} /> : <Upload size={17} />}
            Export 30d Usage CSV
          </button>
        </Card>

        <Card className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-gateway-line p-5">
            <div>
              <h2 className="text-xl font-bold">Plans</h2>
              <p className="mt-1 text-sm text-gateway-muted">Checkout uses Stripe when credentials and price IDs are configured.</p>
            </div>
            <button className={styles.secondaryAction} type="button" onClick={() => void loadBilling()}>
              {loading ? <Activity size={17} className={styles.spin} /> : <Search size={17} />}
              Refresh
            </button>
          </div>
          <div className="grid gap-4 p-5 lg:grid-cols-2">
            {plans.map((plan) => {
              const active = plan.id === summary?.organization.plan;
              const paid = plan.id !== "free";
              return (
                <div key={plan.id} className={`rounded-xl border p-4 ${active ? "border-gateway-violet bg-indigo-50/70" : "border-gateway-line bg-white"}`}>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="text-lg font-bold">{plan.name}</h3>
                      <p className="mt-1 text-sm text-gateway-muted">{planPrice(plan)}</p>
                    </div>
                    {active ? <span className="rounded-full bg-gateway-violet px-2.5 py-1 text-xs font-bold text-white">Current</span> : null}
                  </div>
                  <div className="mt-4 grid gap-2 text-sm text-slate-700">
                    {plan.features.map((feature) => (
                      <div key={feature} className="flex items-center gap-2">
                        <CheckCircle2 size={15} className="text-emerald-600" />
                        <span>{feature}</span>
                      </div>
                    ))}
                  </div>
                  <button
                    className={`mt-5 h-10 w-full rounded-lg text-sm font-bold ${active ? "bg-white text-gateway-violet" : "bg-gateway-violet text-white"}`}
                    type="button"
                    disabled={active || !paid || Boolean(busyPlan)}
                    onClick={() => void startCheckout(plan.id)}
                  >
                    {busyPlan === plan.id ? "Starting..." : active ? "Active plan" : paid ? "Upgrade" : "Included"}
                  </button>
                </div>
              );
            })}
          </div>
        </Card>
      </section>
    </motion.div>
  );
}

function UsageLimitCard({
  label,
  value,
  limit,
  utilization,
  money
}: {
  label: string;
  value: number;
  limit: number | null;
  utilization: number;
  money?: boolean;
}) {
  return (
    <Card className="p-5">
      <p className="text-xs font-bold uppercase tracking-wide text-gateway-muted">{label}</p>
      <strong className="mt-2 block text-3xl">{money ? `$${formatMoney(value)}` : value.toLocaleString()}</strong>
      <span className="mt-2 block text-sm text-gateway-muted">{limit === null ? "Unlimited" : `of ${money ? `$${formatMoney(limit)}` : limit.toLocaleString()}`}</span>
      <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-100">
        <span className="block h-full rounded-full bg-gateway-violet" style={{ width: `${Math.round(utilization * 100)}%` }} />
      </div>
    </Card>
  );
}

function BillingFact({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-4 rounded-lg border border-slate-200 bg-slate-50 p-3">
      <span className="text-gateway-muted">{label}</span>
      <strong className="break-all text-right">{value}</strong>
    </div>
  );
}

function planPrice(plan: BillingPlan) {
  if (plan.monthly_price_usd === null) return "Custom pricing";
  if (plan.monthly_price_usd === 0) return "Free";
  return `$${plan.monthly_price_usd}/month`;
}

function limitText(value: number, limit: number | null) {
  return limit === null ? `${value.toLocaleString()} / unlimited` : `${value.toLocaleString()} / ${limit.toLocaleString()}`;
}

function AlertsScreen({ organizationId, token }: { organizationId: string; token: string }) {
  const [policies, setPolicies] = useState<AlertPolicy[]>([]);
  const [events, setEvents] = useState<AlertEvent[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void loadAlerts();
  }, [organizationId, token]);

  async function loadAlerts() {
    setBusy(true);
    const [policiesResponse, eventsResponse] = await Promise.all([
      fetch(`/orgs/${organizationId}/alert-policies`, { headers: { Authorization: `Bearer ${token}` } }),
      fetch(`/orgs/${organizationId}/alert-events`, { headers: { Authorization: `Bearer ${token}` } })
    ]);
    setBusy(false);
    if (!policiesResponse.ok || !eventsResponse.ok) {
      setMessage("Could not load alerts.");
      return;
    }
    setPolicies(((await policiesResponse.json()) as { data: AlertPolicy[] }).data);
    setEvents(((await eventsResponse.json()) as { data: AlertEvent[] }).data);
  }

  async function createPolicy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    const form = new FormData(event.currentTarget);
    const response = await fetch(`/orgs/${organizationId}/alert-policies`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({
        name: String(form.get("name") || "Budget alert"),
        metric: String(form.get("metric") || "budget"),
        threshold: Number(form.get("threshold") || 1),
        window_minutes: Number(form.get("window_minutes") || 60),
        channel: String(form.get("channel") || "email"),
        target: String(form.get("target") || "") || null,
        enabled: true
      })
    });
    setBusy(false);
    if (!response.ok) {
      setMessage(`Could not create alert (${response.status}).`);
      return;
    }
    setMessage("Alert policy created.");
    event.currentTarget.reset();
    await loadAlerts();
  }

  async function evaluate() {
    setBusy(true);
    setMessage("");
    const response = await fetch(`/orgs/${organizationId}/alerts/evaluate`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` }
    });
    setBusy(false);
    if (!response.ok) {
      setMessage(`Could not evaluate alerts (${response.status}).`);
      return;
    }
    const body = (await response.json()) as { data: AlertEvent[] };
    setMessage(`${body.data.length} alert event${body.data.length === 1 ? "" : "s"} triggered.`);
    await loadAlerts();
  }

  return (
    <motion.div className={styles.pageContent} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className={styles.pageHeader}>
        <div>
          <h1>Alerts</h1>
          <p>Configure budget, error, latency, and provider-failure thresholds.</p>
        </div>
        <button className={styles.createButton} type="button" onClick={() => void evaluate()} disabled={busy}>
          {busy ? <Activity size={18} className={styles.spin} /> : <Bell size={18} />}
          Evaluate
        </button>
      </div>
      {message ? <div className={message.includes("Could not") ? styles.errorAlert : styles.successAlert}>{message}</div> : null}
      <section className="grid gap-6 xl:grid-cols-[420px_minmax(0,1fr)]">
        <Card className="p-5">
          <form className="grid gap-4" onSubmit={createPolicy}>
            <h2 className="text-xl font-bold">New alert policy</h2>
            <label className={styles.drawerField}>
              <span>Name</span>
              <input name="name" defaultValue="Budget spike" />
            </label>
            <div className="grid grid-cols-2 gap-3">
              <label className={styles.drawerField}>
                <span>Metric</span>
                <select name="metric" className="h-11 rounded-lg border border-gateway-line px-3">
                  <option value="budget">Budget</option>
                  <option value="error_rate">Error rate</option>
                  <option value="latency">Latency</option>
                  <option value="provider_failures">Provider failures</option>
                </select>
              </label>
              <label className={styles.drawerField}>
                <span>Channel</span>
                <select name="channel" className="h-11 rounded-lg border border-gateway-line px-3">
                  <option value="email">Email</option>
                  <option value="slack">Slack</option>
                  <option value="webhook">Webhook</option>
                </select>
              </label>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <InputWithSuffix name="threshold" value="1" suffix="threshold" />
              <InputWithSuffix name="window_minutes" value="60" suffix="min" />
            </div>
            <label className={styles.drawerField}>
              <span>Target</span>
              <input name="target" placeholder="ops@example.com or webhook URL" />
            </label>
            <button className={styles.createButton} type="submit" disabled={busy}>
              <Plus size={17} />
              Create Alert
            </button>
          </form>
        </Card>

        <div className="grid gap-6">
          <Card className="overflow-hidden">
            <CardTitle title="Policies" />
            <div className="grid divide-y divide-slate-200">
              {policies.length ? policies.map((policy) => (
                <div key={policy.id} className="grid gap-2 p-4">
                  <div className="flex items-center justify-between gap-3">
                    <strong>{policy.name}</strong>
                    <span className="rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700">{policy.metric}</span>
                  </div>
                  <p className="text-sm text-gateway-muted">
                    Threshold {Number(policy.threshold).toLocaleString()} over {policy.window_minutes} min via {policy.channel}
                  </p>
                </div>
              )) : <div className="p-5 text-sm text-gateway-muted">No alert policies yet.</div>}
            </div>
          </Card>
          <Card className="overflow-hidden">
            <CardTitle title="Recent Events" />
            <div className="grid divide-y divide-slate-200">
              {events.length ? events.map((event) => (
                <div key={event.id} className="grid gap-1 p-4 text-sm">
                  <div className="flex items-center justify-between">
                    <strong>{event.metric}</strong>
                    <span>{formatLogTime(event.created_at)}</span>
                  </div>
                  <p className="text-gateway-muted">Value {event.value} crossed threshold {event.threshold}</p>
                </div>
              )) : <div className="p-5 text-sm text-gateway-muted">No alert events yet.</div>}
            </div>
          </Card>
        </div>
      </section>
    </motion.div>
  );
}

function EnterpriseSettingsScreen({ organizationId, token }: { organizationId: string; token: string }) {
  const [settings, setSettings] = useState<EnterpriseSettings | null>(null);
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    void loadSettings();
  }, [organizationId, token]);

  async function loadSettings() {
    const response = await fetch(`/orgs/${organizationId}/enterprise/settings`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    if (!response.ok) {
      setMessage(`Could not load settings (${response.status}). Owner/admin access is required.`);
      return;
    }
    setSettings((await response.json()) as EnterpriseSettings);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setMessage("");
    const form = new FormData(event.currentTarget);
    const response = await fetch(`/orgs/${organizationId}/enterprise/settings`, {
      method: "PUT",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({
        ip_allowlist: splitAllowlist(String(form.get("ip_allowlist") || "")),
        no_log_mode: form.get("no_log_mode") === "on",
        sso_enabled: form.get("sso_enabled") === "on",
        data_retention_days: Number(form.get("data_retention_days") || 90)
      })
    });
    setSaving(false);
    if (!response.ok) {
      setMessage(`Could not save settings (${response.status}).`);
      return;
    }
    setSettings((await response.json()) as EnterpriseSettings);
    setMessage("Enterprise settings saved.");
  }

  return (
    <motion.div className={styles.pageContent} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className={styles.pageHeader}>
        <div>
          <h1>Settings</h1>
          <p>Enterprise controls for IP access, retention, privacy, and SSO readiness.</p>
        </div>
      </div>
      {message ? <div className={message.includes("Could not") ? styles.errorAlert : styles.successAlert}>{message}</div> : null}
      <Card className="max-w-3xl p-5">
        <form className="grid gap-5" onSubmit={save}>
          <label className={styles.drawerField}>
            <span>Gateway IP Allowlist</span>
            <textarea className="min-h-28 resize-y rounded-lg border border-gateway-line px-3 py-2 text-sm" name="ip_allowlist" defaultValue={(settings?.ip_allowlist ?? []).join("\n")} placeholder="One IP per line" />
          </label>
          <div className="grid gap-3 rounded-lg border border-gateway-line bg-slate-50 p-4">
            <label className="flex items-center justify-between rounded-lg bg-white p-3">
              <span>No-log mode</span>
              <input name="no_log_mode" type="checkbox" defaultChecked={settings?.no_log_mode ?? false} />
            </label>
            <label className="flex items-center justify-between rounded-lg bg-white p-3">
              <span>SSO enabled</span>
              <input name="sso_enabled" type="checkbox" defaultChecked={settings?.sso_enabled ?? false} />
            </label>
          </div>
          <label className={styles.drawerField}>
            <span>Data Retention Days</span>
            <input name="data_retention_days" defaultValue={settings?.data_retention_days ?? 90} />
          </label>
          <button className={styles.createButton} type="submit" disabled={saving}>
            {saving ? <Activity size={17} className={styles.spin} /> : <Save size={17} />}
            {saving ? "Saving..." : "Save Settings"}
          </button>
        </form>
      </Card>
    </motion.div>
  );
}

function DetailStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
      <span className="block text-xs uppercase tracking-wide text-slate-500">{label}</span>
      <strong className="mt-1 block text-gateway-ink">{value}</strong>
    </div>
  );
}

function PlaceholderScreen({ view }: { view: View }) {
  const label = navItems.find((item) => item.id === view)?.label ?? "Workspace";
  return (
    <motion.div className={styles.pageContent} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className={styles.pageHeader}>
        <div>
          <h1>{label}</h1>
          <p>This workspace section is ready for the next build phase.</p>
        </div>
      </div>
      <Card className={styles.placeholderCard}>
        <Gauge size={32} />
        <strong>{label} screen</strong>
        <span>Navigation, shell, and visual states are in place.</span>
      </Card>
    </motion.div>
  );
}

function CreateKeyDrawer({
  organizationId,
  token,
  onCreated,
  onClose
}: {
  organizationId: string;
  token: string;
  onCreated: () => void;
  onClose: () => void;
}) {
  const [saving, setSaving] = useState(false);
  const [secret, setSecret] = useState("");
  const [message, setMessage] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setMessage("");
    const form = new FormData(event.currentTarget);
    const payload = {
      name: String(form.get("name") || "Production Main"),
      team: String(form.get("team") || "platform"),
      requests_per_minute: Number(form.get("requests_per_minute") || 100),
      requests_per_day: Number(form.get("requests_per_day") || 10000),
      daily_cost_limit_usd: Number(String(form.get("daily_cost_limit_usd") || "50").replace(/[$,\s]/g, "")),
      monthly_cost_limit_usd: Number(String(form.get("monthly_cost_limit_usd") || "1000").replace(/[$,\s]/g, "")),
      model_allowlist: ["gpt-4o", "claude-3-5-sonnet"],
      provider_allowlist: ["openai", "anthropic"]
    };
    const response = await fetch(`/orgs/${organizationId}/api-keys`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json"
      },
      body: JSON.stringify(payload)
    });
    setSaving(false);
    if (!response.ok) {
      setMessage(`Could not create key (${response.status}).`);
      return;
    }
    const body = (await response.json()) as { secret_key: string };
    setSecret(body.secret_key);
    setMessage("Key created. Copy the secret now; it will not be shown again.");
    onCreated();
  }

  return (
    <motion.div className={styles.drawerOverlay} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <motion.form
        className={styles.keyDrawer}
        onSubmit={submit}
        initial={{ x: "100%" }}
        animate={{ x: 0 }}
        exit={{ x: "100%" }}
        transition={{ duration: 0.28, ease: [0.19, 1, 0.22, 1] }}
      >
        <header className={styles.drawerHeader}>
          <div>
            <h2>Create New API Key</h2>
            <p>Configure access rules and limits for this key.</p>
          </div>
          <button className={styles.closeButton} onClick={onClose} type="button" aria-label="Close drawer">
            <X size={27} />
          </button>
        </header>

        <div className={styles.drawerBody}>
          <label className={styles.drawerField}>
            <span>Key Name</span>
            <input name="name" defaultValue="Production Main" />
            <small>A descriptive name to identify this key.</small>
          </label>
          <input name="team" type="hidden" value="platform" readOnly />

          <section className={styles.configPanel}>
            <h3>
              <Route size={22} />
              Routing & Access
            </h3>
            <TokenInput label="Model Allowlist" tokens={["gpt-4o", "claude-3-5-sonnet"]} placeholder="Add model..." />
            <TokenInput label="Provider Allowlist" tokens={["OpenAI", "Anthropic"]} placeholder="Add provider..." dot />
          </section>

          <section className={styles.configPanel}>
            <h3>
              <Gauge size={22} />
              Limits & Quotas
            </h3>
            <span className={styles.drawerLabel}>Rate Limits (Throughput)</span>
            <div className={styles.inputPair}>
              <InputWithSuffix name="requests_per_minute" value="100" suffix="/min" />
              <InputWithSuffix name="requests_per_day" value="10000" suffix="/day" />
            </div>
            <div className={styles.panelDivider} />
            <div className={styles.switchRow}>
              <span>Spend Limits (USD)</span>
              <button type="button" aria-label="Spend limits enabled" />
            </div>
            <div className={styles.inputPair}>
              <InputWithSuffix name="daily_cost_limit_usd" value="$ 50.00" suffix="/day" />
              <InputWithSuffix name="monthly_cost_limit_usd" value="$ 1000.00" suffix="/mo" />
            </div>
          </section>
          {message ? <div className={secret ? styles.successAlert : styles.errorAlert}>{message}</div> : null}
          {secret ? (
            <div className={styles.secretBox}>
              <span>New API key</span>
              <code>{secret}</code>
              <button type="button" onClick={() => void navigator.clipboard?.writeText(secret)}>
                Copy
              </button>
            </div>
          ) : null}
        </div>

        <footer className={styles.drawerFooter}>
          <button className={styles.textButton} onClick={onClose} type="button">
            Cancel
          </button>
          <button className={styles.createButton} type="submit" disabled={saving}>
            {saving ? <Activity size={17} className={styles.spin} /> : <KeyRound size={17} />}
            {saving ? "Creating..." : "Create Key"}
          </button>
        </footer>
      </motion.form>
    </motion.div>
  );
}

function ProviderCredentialModal({
  organizationId,
  token,
  onSaved,
  onClose
}: {
  organizationId: string;
  token: string;
  onSaved: () => void;
  onClose: () => void;
}) {
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setMessage("");
    const form = new FormData(event.currentTarget);
    const provider = "openai";
    const response = await fetch(`/orgs/${organizationId}/provider-credentials/${provider}`, {
      method: "PUT",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        provider,
        api_key: String(form.get("api_key") || ""),
        base_url: String(form.get("base_url") || "") || null,
        enabled: true
      })
    });
    setSaving(false);
    if (!response.ok) {
      setMessage(`Could not save credential (${response.status}).`);
      return;
    }
    setMessage("Credential saved.");
    onSaved();
  }

  return (
    <motion.div className={styles.modalOverlay} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <motion.form
        className={styles.providerModal}
        onSubmit={submit}
        initial={{ opacity: 0, y: 22, scale: 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 12, scale: 0.98 }}
        transition={{ duration: 0.22 }}
      >
        <header className={styles.modalHeader}>
          <h2>Configure OpenAI Credential</h2>
          <button className={styles.closeButton} onClick={onClose} type="button" aria-label="Close modal">
            <X size={25} />
          </button>
        </header>
        <div className={styles.modalBody}>
          <label className={styles.drawerField}>
            <span>Provider</span>
            <div className={styles.inputLike}>
              <span className={styles.providerBadge}>✺</span>
              OpenAI
            </div>
          </label>
          <label className={styles.drawerField}>
            <span>API Key</span>
            <div className={styles.inputLike}>
              <KeyRound size={17} />
              <input name="api_key" defaultValue="sk-..." type="password" />
              <Eye size={19} />
            </div>
            <small>This key will be encrypted at rest and used for routing requests.</small>
          </label>
          <label className={styles.drawerField}>
            <span>
              Custom Base URL
              <em>Optional</em>
            </span>
            <div className={styles.inputLike}>
              <Link2 size={17} />
              <input name="base_url" defaultValue="https://api.openai.com/v1" />
            </div>
            <small>Override the default endpoint (e.g., for Azure OpenAI or proxies).</small>
          </label>
          {message ? <div className={message.includes("saved") ? styles.successAlert : styles.errorAlert}>{message}</div> : null}
        </div>
        <footer className={styles.modalFooter}>
          <button className={styles.secondaryAction} type="button">
            <RadioTower size={17} />
            Test Connection
          </button>
          <div>
            <button className={styles.textButton} onClick={onClose} type="button">
              Cancel
            </button>
            <button className={styles.createButton} type="submit" disabled={saving}>
              {saving ? <Activity size={17} className={styles.spin} /> : null}
              {saving ? "Saving..." : "Save"}
            </button>
          </div>
        </footer>
      </motion.form>
    </motion.div>
  );
}

function AuthExperience({
  status,
  error,
  loading,
  onSubmit
}: {
  status: string;
  error: boolean;
  loading: boolean;
  onSubmit: (path: "/auth/login" | "/auth/signup", payload: Record<string, string>) => Promise<void>;
}) {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const isSignup = mode === "signup";
  const authRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!authRef.current) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        "[data-gsap='auth-field']",
        { autoAlpha: 0, y: 12 },
        { autoAlpha: 1, y: 0, duration: 0.34, stagger: 0.055, ease: "power3.out" }
      );
      gsap.to("[data-gsap='hero-glow']", {
        scale: 1.025,
        filter: "brightness(1.08)",
        duration: 2.4,
        ease: "sine.inOut",
        repeat: -1,
        yoyo: true
      });
    }, authRef);
    return () => ctx.revert();
  }, [mode]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const payload = Object.fromEntries(form.entries()) as Record<string, string>;
    void onSubmit(isSignup ? "/auth/signup" : "/auth/login", payload);
  }

  return (
    <motion.main
      ref={authRef}
      className={styles.authShell}
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.25 }}
    >
      <section className={styles.authPane}>
        <a className={styles.brand} href="/" aria-label="GatewayHQ home">
          <span className={styles.brandMark}>
            <Network size={21} strokeWidth={2.4} />
          </span>
          <span>GatewayHQ</span>
        </a>

        <motion.form
          key={mode}
          className={styles.authForm}
          onSubmit={submit}
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.22 }}
        >
          <div>
            <h1>{isSignup ? "Create workspace" : "Welcome back"}</h1>
            <p>{isSignup ? "Start routing your LLM traffic through one governed gateway." : "Log in to manage your AI infrastructure."}</p>
          </div>

          {isSignup ? (
            <label className={styles.field} data-gsap="auth-field">
              <span>Full name</span>
              <input name="name" autoComplete="name" required />
            </label>
          ) : null}

          <label className={styles.field} data-gsap="auth-field">
            <span>Email address</span>
            <input name="email" type="email" autoComplete="email" required />
          </label>

          <label className={styles.field} data-gsap="auth-field">
            <span>
              Password
              {!isSignup ? (
                <button className={styles.inlineLink} type="button">
                  Forgot password?
                </button>
              ) : null}
            </span>
            <input name="password" type="password" autoComplete={isSignup ? "new-password" : "current-password"} minLength={8} required />
          </label>

          {isSignup ? (
            <label className={styles.field} data-gsap="auth-field">
              <span>Organization name</span>
              <input name="organization_name" autoComplete="organization" required />
            </label>
          ) : null}

          <button className={styles.authButton} type="submit" disabled={loading}>
            {loading ? <Activity size={16} className={styles.spin} /> : null}
            {isSignup ? "Sign up" : "Log in"}
          </button>

          <div className={styles.securityNote}>
            <ShieldCheck size={15} />
            <span>SOC2-ready, encrypted at rest</span>
          </div>

          {(loading || error) && (
            <div className={`${styles.authMessage} ${error ? styles.statusError : ""}`}>
              {loading ? <Activity size={15} className={styles.spin} /> : <LockKeyhole size={15} />}
              {status}
            </div>
          )}

          <p className={styles.modeSwitch}>
            {isSignup ? "Already have an account?" : "Don't have an account?"}
            <button type="button" onClick={() => setMode(isSignup ? "login" : "signup")}>
              {isSignup ? "Log in" : "Sign up"}
            </button>
          </p>
        </motion.form>
      </section>

      <section className={styles.visualPane} aria-label="Gateway product illustration">
        <motion.div
          className={styles.visualCard}
          data-gsap="hero-glow"
          initial={{ opacity: 0, scale: 0.96, y: 18 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          transition={{ duration: 0.45, ease: [0.19, 1, 0.22, 1] }}
        >
          <Image src="/gateway-neon.png" alt="Neon LLM gateway routing providers" fill sizes="(max-width: 900px) 82vw, 46vw" priority />
        </motion.div>
        <motion.div
          className={styles.visualCopy}
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1, duration: 0.4 }}
        >
          <h2>One API to route, control, observe, and govern all your LLM traffic</h2>
          <p>Built for infrastructure-level reliability and high-velocity decision-making.</p>
        </motion.div>
      </section>
    </motion.main>
  );
}

function MetricCard({
  label,
  value,
  badge,
  tone,
  detail,
  chart,
  progress,
  positive,
  quiet
}: {
  label: string;
  value: string;
  badge?: string;
  tone?: "red";
  detail?: string;
  chart?: "bars";
  progress?: number;
  positive?: boolean;
  quiet?: boolean;
}) {
  return (
    <Card className={`${styles.metricCard} rounded-[14px] border border-gateway-line bg-white shadow-gateway`} gsap>
      <div className={styles.metricTop}>
        <span>{label}</span>
        {badge ? <strong className={tone === "red" ? styles.badgeRed : styles.badgeBlue}>{badge}</strong> : null}
        {positive ? <strong className={styles.upArrow}>↑</strong> : null}
        {quiet ? <i /> : null}
      </div>
      <div className={styles.metricValue}>{value}</div>
      {chart ? <MiniBars /> : null}
      {typeof progress === "number" ? (
        <div className={styles.progressTrack}>
          <span style={{ width: `${Math.round(progress * 100)}%` }} />
        </div>
      ) : null}
      {detail ? <p className={styles.metricDetail}>{detail}</p> : null}
    </Card>
  );
}

function MiniBars() {
  return (
    <div className={styles.miniBars}>
      {[20, 30, 26, 40, 55, 45, 54, 72, 86, 66, 68, 61].map((height, index) => (
        <span key={index} style={{ height }} />
      ))}
    </div>
  );
}

function Card({ children, className = "", gsap = true }: { children: ReactNode; className?: string; gsap?: boolean }) {
  return (
    <section
      data-gsap={gsap ? "content-card" : undefined}
      className={`${styles.card} rounded-[14px] border border-gateway-line bg-white shadow-gateway ${className}`}
    >
      {children}
    </section>
  );
}

function CardTitle({ title, action }: { title: string; action?: string }) {
  return (
    <div className={styles.cardTitle}>
      <h2>{title}</h2>
      {action ? <button type="button">{action}</button> : null}
    </div>
  );
}

function DataTable({ columns, rows, keyIcon }: { columns: string[]; rows: string[][]; keyIcon?: boolean }) {
  return (
    <table className={styles.dataTable}>
      <thead>
        <tr>
          {columns.map((column) => (
            <th key={column}>{column}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.join("-")}>
            {row.map((cell, index) => (
              <td key={`${cell}-${index}`}>
                {index === 0 && keyIcon ? <KeyRound size={16} /> : null}
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function TokenInput({ label, tokens, placeholder, dot }: { label: string; tokens: string[]; placeholder: string; dot?: boolean }) {
  return (
    <div className={styles.tokenGroup}>
      <span className={styles.drawerLabel}>{label}</span>
      <div className={styles.tokenBox}>
        {tokens.map((token, index) => (
          <span key={token} className={styles.token}>
            {dot ? <i style={{ background: index === 0 ? teal : "#c99672" }} /> : null}
            {token}
            <X size={15} />
          </span>
        ))}
        <em>{placeholder}</em>
      </div>
    </div>
  );
}

function InputWithSuffix({ name, value, suffix }: { name: string; value: string; suffix: string }) {
  return (
    <div className={styles.suffixInput}>
      <input name={name} defaultValue={value} />
      <span>{suffix}</span>
    </div>
  );
}

function VolumeTooltip({ active, payload }: { active?: boolean; payload?: Array<{ value: number }> }) {
  if (!active || !payload?.length) return null;
  return (
    <div className={styles.chartTooltip}>
      <strong>Oct 24, 2023</strong>
      <span>• {Number(payload[0].value).toFixed(1)}M Req</span>
    </div>
  );
}

function buildVolumeData(summary: DashboardSummary | null) {
  if (!summary?.by_day.length) return demoVolume;
  return summary.by_day.map((day) => ({
    date: day.date,
    requests: Number((day.requests / 1_000_000).toFixed(2)),
    errors: Math.max(0.03, Number((day.requests / 15_000_000).toFixed(2)))
  }));
}

function buildProviderData(summary: DashboardSummary | null) {
  if (!summary?.by_provider.length) return demoProviderCost;
  const total = summary.by_provider.reduce((acc, provider) => acc + provider.requests, 0) || 1;
  return summary.by_provider.map((provider, index) => ({
    name: titleCase(provider.provider),
    value: Math.round((provider.requests / total) * 100),
    color: providerColors[index % providerColors.length]
  }));
}

function buildModelData(summary: DashboardSummary | null) {
  if (!summary?.by_model.length) return demoModels;
  const max = Math.max(...summary.by_model.map((model) => Number(model.cost_usd)), 1);
  return summary.by_model.slice(0, 4).map((model, index) => ({
    name: model.model_alias || "unknown-model",
    cost: Math.round(Number(model.cost_usd)),
    color: providerColors[index % providerColors.length],
    pct: Math.max(12, Math.round((Number(model.cost_usd) / max) * 100))
  }));
}

function buildKeyRows(summary: DashboardSummary | null) {
  if (!summary?.api_keys.length) return demoKeyRows;
  return summary.api_keys.slice(0, 5).map((key) => ({
    name: key.name,
    requests: `${key.requests_per_day.toLocaleString()}/day`,
    cost: `$${Number(key.daily_cost_limit_usd).toFixed(2)}`,
    lastUsed: key.enabled ? "Active" : "Disabled"
  }));
}

function formatCompactRequests(value?: number) {
  if (!value) return "";
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}K`;
  return value.toLocaleString();
}

function formatMoney(value: number) {
  return value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatLogTime(value: string) {
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit"
  }).format(new Date(value));
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "2-digit",
    year: "numeric"
  }).format(new Date(value));
}

function splitAllowlist(value: string) {
  return value
    .split(/[\n,]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function displayAllowlist(value?: string[]) {
  return value?.length ? value.join(", ") : "Any";
}

function statusBadgeClass(status: string) {
  if (status === "success") return "bg-emerald-50 text-emerald-700";
  if (status === "blocked") return "bg-amber-50 text-amber-700";
  return "bg-rose-50 text-rose-700";
}

function titleCase(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}

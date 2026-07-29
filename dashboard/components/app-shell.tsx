"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  Bell,
  BookOpenCheck,
  ChartNoAxesCombined,
  ChevronDown,
  CreditCard,
  KeyRound,
  ListFilter,
  LogOut,
  Menu,
  Network,
  Route,
  Search,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { useState } from "react";
import { useSession } from "@/lib/session";

const navigation = [
  { href: "/dashboard", label: "Overview", icon: ChartNoAxesCombined },
  { href: "/requests", label: "Requests", icon: ListFilter },
  { href: "/api-keys", label: "API keys", icon: KeyRound },
  { href: "/providers", label: "Providers", icon: Network },
  { href: "/routing", label: "Routing", icon: Route },
  { href: "/guardrails", label: "Guardrails", icon: ShieldCheck },
  { href: "/alerts", label: "Alerts", icon: Bell },
  { href: "/billing", label: "Billing", icon: CreditCard },
  { href: "/settings", label: "Settings", icon: Settings },
];

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { session, organization, organizationId, setOrganizationId, signOut } = useSession();

  return (
    <div className="flex h-full flex-col bg-slate-950 text-slate-300">
      <div className="flex h-16 items-center gap-3 border-b border-white/10 px-4">
        <span className="grid h-8 w-8 place-items-center rounded-md bg-teal-600 text-white">
          <Route size={18} />
        </span>
        <div className="min-w-0">
          <strong className="block truncate text-sm text-white">GatewayHQ</strong>
          <span className="block text-[11px] text-slate-500">Infrastructure</span>
        </div>
      </div>

      <div className="border-b border-white/10 p-3">
        <label className="relative block">
          <span className="sr-only">Workspace</span>
          <select
            className="h-10 w-full appearance-none rounded-md border border-white/10 bg-white/5 px-3 pr-8 text-xs font-medium text-white outline-none hover:bg-white/10"
            value={organizationId}
            onChange={(event) => setOrganizationId(event.target.value)}
          >
            {session.organizations.map((org) => <option className="text-slate-900" key={org.id} value={org.id}>{org.name}</option>)}
          </select>
          <ChevronDown className="pointer-events-none absolute right-2.5 top-3 text-slate-500" size={15} />
        </label>
      </div>

      <nav className="flex-1 overflow-y-auto p-2" aria-label="Primary navigation">
        {navigation.map((item) => {
          const active = pathname === item.href;
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
              className={`mb-0.5 flex h-9 items-center gap-3 rounded-md px-3 text-sm transition-colors ${active ? "bg-white/10 font-medium text-white" : "hover:bg-white/5 hover:text-white"}`}
            >
              <Icon size={17} strokeWidth={1.8} />
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-white/10 p-3">
        <div className="flex items-center gap-3 px-2 py-2">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-teal-800 text-xs font-semibold text-white">
            {session.user.name.slice(0, 2).toUpperCase()}
          </span>
          <div className="min-w-0 flex-1">
            <strong className="block truncate text-xs text-white">{session.user.name}</strong>
            <span className="block truncate text-[11px] text-slate-500">{organization.role}</span>
          </div>
          <button type="button" onClick={signOut} className="grid h-8 w-8 place-items-center rounded-md hover:bg-white/10 hover:text-white" title="Sign out">
            <LogOut size={16} />
          </button>
        </div>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const pathname = usePathname();

  return (
    <div className="min-h-screen bg-slate-50">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 lg:block">
        <Sidebar />
      </aside>

      <AnimatePresence>
        {mobileOpen ? (
          <div className="fixed inset-0 z-50 lg:hidden">
            <motion.button className="absolute inset-0 bg-slate-950/40" aria-label="Close navigation" onClick={() => setMobileOpen(false)} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
            <motion.aside className="relative h-full w-72" initial={{ x: -288 }} animate={{ x: 0 }} exit={{ x: -288 }} transition={{ duration: 0.18 }}>
              <button className="absolute right-3 top-3 z-10 grid h-9 w-9 place-items-center rounded-md text-slate-400 hover:bg-white/10" onClick={() => setMobileOpen(false)} title="Close navigation">
                <X size={18} />
              </button>
              <Sidebar onNavigate={() => setMobileOpen(false)} />
            </motion.aside>
          </div>
        ) : null}
      </AnimatePresence>

      <div className="lg:pl-60">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-6">
          <button className="grid h-9 w-9 place-items-center rounded-md border border-slate-200 lg:hidden" onClick={() => setMobileOpen(true)} title="Open navigation">
            <Menu size={18} />
          </button>
          <Link href="/requests" className="hidden h-9 min-w-64 items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 text-sm text-slate-500 hover:border-slate-300 sm:flex">
            <Search size={16} />
            Search requests
            <span className="ml-auto rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px]">/</span>
          </Link>
          <div className="ml-auto flex items-center gap-1">
            <Link href="/routing" className="grid h-9 w-9 place-items-center rounded-md text-slate-500 hover:bg-slate-100" title="Routing policies">
              <SlidersHorizontal size={17} />
            </Link>
            <Link href="/guardrails" className="grid h-9 w-9 place-items-center rounded-md text-slate-500 hover:bg-slate-100" title="Guardrails">
              <BookOpenCheck size={17} />
            </Link>
            <Link href="/alerts" className="relative grid h-9 w-9 place-items-center rounded-md text-slate-500 hover:bg-slate-100" title="Alerts">
              <Bell size={17} />
            </Link>
          </div>
        </header>

        <motion.main
          key={pathname}
          className="mx-auto w-full max-w-[1500px] p-4 sm:p-6 lg:p-8"
          initial={{ opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.14 }}
        >
          {children}
        </motion.main>
      </div>
    </div>
  );
}

"use client";

import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import type { Organization, Session } from "./types";

const ORG_KEY = "llm_gateway_selected_org";

type SessionContextValue = {
  session: Session;
  organization: Organization;
  organizationId: string;
  setOrganizationId: (id: string) => void;
  signOut: () => void;
};

const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [session, setSession] = useState<Session | null>(null);
  const [organizationId, setOrganizationIdState] = useState("");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let active = true;
    fetch("/auth/me", { credentials: "include" })
      .then(async (response) => {
        if (!response.ok) throw new Error("Unauthenticated");
        return (await response.json()) as Session;
      })
      .then((parsed) => {
        if (!active) return;
        const storedOrg = window.localStorage.getItem(ORG_KEY);
        const selected = parsed.organizations.some((org) => org.id === storedOrg)
          ? storedOrg!
          : parsed.organizations[0]?.id ?? "";
        setSession(parsed);
        setOrganizationIdState(selected);
        setReady(true);
      })
      .catch(() => {
        if (active) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
      });
    return () => { active = false; };
  }, [pathname, router]);

  const value = useMemo<SessionContextValue | null>(() => {
    if (!session || !organizationId) return null;
    const organization = session.organizations.find((org) => org.id === organizationId);
    if (!organization) return null;
    return {
      session,
      organization,
      organizationId,
      setOrganizationId: (id: string) => {
        window.localStorage.setItem(ORG_KEY, id);
        setOrganizationIdState(id);
      },
      signOut: () => {
        const csrf = document.cookie
          .split("; ")
          .find((item) => item.startsWith("gateway_csrf="))
          ?.split("=")[1];
        void fetch("/auth/logout", {
          method: "POST",
          credentials: "include",
          headers: csrf ? { "X-CSRF-Token": decodeURIComponent(csrf) } : {},
        });
        window.localStorage.removeItem(ORG_KEY);
        router.replace("/login");
      },
    };
  }, [organizationId, router, session]);

  if (!ready || !value) {
    return (
      <div className="grid min-h-screen place-items-center bg-slate-50">
        <div className="flex items-center gap-3 text-sm text-slate-600">
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-teal-700" />
          Loading workspace
        </div>
      </div>
    );
  }

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside SessionProvider");
  return value;
}

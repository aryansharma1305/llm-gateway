"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { LoaderCircle, Route, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form";
import type { Session } from "@/lib/types";

export default function LoginPage() {
  const router = useRouter();
  const [signup, setSignup] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [verificationSent, setVerificationSent] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");
    const form = new FormData(event.currentTarget);
    const payload = signup
      ? {
          email: String(form.get("email") ?? ""),
          password: String(form.get("password") ?? ""),
          name: String(form.get("name") ?? ""),
          organization_name: String(form.get("organization_name") ?? ""),
        }
      : {
          email: String(form.get("email") ?? ""),
          password: String(form.get("password") ?? ""),
          mfa_code: String(form.get("mfa_code") ?? "") || null,
        };
    const response = await fetch(signup ? "/auth/signup" : "/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      credentials: "include",
    });
    setLoading(false);
    if (!response.ok) {
      const body = await response.json().catch(() => ({})) as { detail?: string };
      setError(body.detail ?? `Authentication failed (${response.status})`);
      return;
    }
    const body = (await response.json()) as Session;
    if (signup && !body.access_token) {
      setVerificationSent(true);
      return;
    }
    router.replace("/dashboard");
  }

  return (
    <main className="grid min-h-screen bg-white lg:grid-cols-[minmax(480px,0.85fr)_minmax(560px,1.15fr)]">
      <section className="flex min-h-screen flex-col px-6 py-6 sm:px-10 lg:px-16">
        <div className="flex items-center gap-2.5 text-sm font-semibold text-slate-950">
          <span className="grid h-8 w-8 place-items-center rounded-md bg-teal-700 text-white"><Route size={18} /></span>
          GatewayHQ
        </div>

        <div className="my-auto w-full max-w-md self-center py-12">
          <h1 className="text-2xl font-semibold text-slate-950">{signup ? "Create your workspace" : "Sign in to GatewayHQ"}</h1>
          <p className="mt-2 text-sm leading-6 text-slate-500">
            {signup ? "Start routing LLM traffic through one controlled endpoint." : "Manage routing, credentials, usage, and policy controls."}
          </p>

          {verificationSent ? <div className="mt-8 border-l-2 border-emerald-600 bg-emerald-50 px-4 py-3 text-sm leading-6 text-emerald-800">Check your email for a single-use verification link, then sign in.</div> : <form className="mt-8 grid gap-4" onSubmit={submit}>
            {signup ? (
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Your name"><Input name="name" autoComplete="name" required /></Field>
                <Field label="Workspace name"><Input name="organization_name" required /></Field>
              </div>
            ) : null}
            <Field label="Email address"><Input name="email" type="email" autoComplete="email" required /></Field>
            <Field label="Password"><Input name="password" type="password" minLength={12} autoComplete={signup ? "new-password" : "current-password"} required /></Field>
            {!signup ? <Field label="MFA code" hint="Only required when TOTP is enabled."><Input name="mfa_code" inputMode="numeric" pattern="[0-9]{6}" autoComplete="one-time-code" /></Field> : null}
            {!signup ? <div className="-mt-2 text-right"><Link className="text-xs font-semibold text-teal-700 hover:text-teal-800" href="/forgot-password">Forgot password?</Link></div> : null}
            {error ? <div className="border-l-2 border-red-600 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</div> : null}
            <Button className="mt-1 w-full" variant="primary" type="submit" disabled={loading}>
              {loading ? <LoaderCircle className="animate-spin" size={16} /> : null}
              {signup ? "Create workspace" : "Sign in"}
            </Button>
          </form>}

          <p className="mt-6 text-center text-sm text-slate-500">
            {signup ? "Already have an account?" : "New to GatewayHQ?"}{" "}
            <button className="font-semibold text-teal-700 hover:text-teal-800" type="button" onClick={() => { setSignup(!signup); setError(""); }}>
              {signup ? "Sign in" : "Create a workspace"}
            </button>
          </p>
          <div className="mt-8 flex items-center justify-center gap-2 border-t border-slate-200 pt-5 text-xs text-slate-500">
            <ShieldCheck size={15} />
            Provider credentials encrypted at rest
          </div>
        </div>
      </section>

      <section className="relative hidden overflow-hidden bg-slate-950 lg:block">
        <Image src="/gateway-neon.png" alt="" fill priority sizes="50vw" className="object-cover opacity-45" />
        <div className="absolute inset-0 bg-slate-950/35" />
        <div className="absolute inset-x-12 bottom-12 max-w-xl text-white">
          <p className="text-xs font-semibold uppercase tracking-widest text-teal-300">LLM control plane</p>
          <h2 className="mt-3 text-3xl font-semibold leading-tight">Operate every provider from one reliable gateway.</h2>
          <p className="mt-3 max-w-lg text-sm leading-6 text-slate-300">Route traffic, enforce policy, inspect failures, and understand spend without changing application code.</p>
        </div>
      </section>
    </main>
  );
}

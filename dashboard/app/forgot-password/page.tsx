"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { KeyRound } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form";

export default function ForgotPasswordPage() {
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const form = new FormData(event.currentTarget);
    const response = await fetch("/auth/password-reset/request", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: String(form.get("email") ?? "") }),
    });
    if (!response.ok) {
      setError("The reset request could not be submitted.");
      return;
    }
    setSent(true);
  }

  return <AuthFrame icon={<KeyRound size={18} />} title="Reset your password">
    {sent ? <p className="text-sm leading-6 text-slate-600">If the account exists, a single-use reset link has been sent.</p> : <form className="grid gap-4" onSubmit={submit}>
      <Field label="Email address"><Input name="email" type="email" autoComplete="email" required /></Field>
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
      <Button variant="primary" type="submit">Send reset link</Button>
    </form>}
    <Link className="mt-6 text-sm font-semibold text-teal-700" href="/login">Back to sign in</Link>
  </AuthFrame>;
}

function AuthFrame({ icon, title, children }: { icon: React.ReactNode; title: string; children: React.ReactNode }) {
  return <main className="grid min-h-screen place-items-center bg-slate-50 px-5"><section className="w-full max-w-md border border-slate-200 bg-white p-7 shadow-sm">
    <div className="mb-6 flex items-center gap-3"><span className="grid h-9 w-9 place-items-center rounded-md bg-teal-700 text-white">{icon}</span><h1 className="text-xl font-semibold text-slate-950">{title}</h1></div>
    {children}
  </section></main>;
}

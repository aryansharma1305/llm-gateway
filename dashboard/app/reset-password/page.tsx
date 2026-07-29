"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { LockKeyhole } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form";

export default function ResetPasswordPage() {
  const [complete, setComplete] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const password = String(new FormData(event.currentTarget).get("password") ?? "");
    const token = new URLSearchParams(window.location.search).get("token") ?? "";
    const response = await fetch("/auth/password-reset/confirm", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token, password }),
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({})) as { detail?: string };
      setError(body.detail ?? "This reset link is invalid or expired.");
      return;
    }
    setComplete(true);
  }

  return <main className="grid min-h-screen place-items-center bg-slate-50 px-5"><section className="w-full max-w-md border border-slate-200 bg-white p-7 shadow-sm">
    <div className="mb-6 flex items-center gap-3"><span className="grid h-9 w-9 place-items-center rounded-md bg-teal-700 text-white"><LockKeyhole size={18} /></span><h1 className="text-xl font-semibold text-slate-950">Choose a new password</h1></div>
    {complete ? <div className="grid gap-5"><p className="text-sm text-slate-600">Your password was changed and existing sessions were revoked.</p><Link className="text-sm font-semibold text-teal-700" href="/login">Sign in</Link></div> : <form className="grid gap-4" onSubmit={submit}>
      <Field label="New password" hint="At least 12 characters with a letter and a number or symbol."><Input name="password" type="password" minLength={12} autoComplete="new-password" required /></Field>
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
      <Button variant="primary" type="submit">Change password</Button>
    </form>}
  </section></main>;
}

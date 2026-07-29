"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { BadgeCheck, LoaderCircle } from "lucide-react";

export default function VerifyEmailPage() {
  const [status, setStatus] = useState<"loading" | "complete" | "error">("loading");
  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("token") ?? "";
    fetch("/auth/verify-email", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    }).then((response) => setStatus(response.ok ? "complete" : "error"));
  }, []);

  return <main className="grid min-h-screen place-items-center bg-slate-50 px-5"><section className="w-full max-w-md border border-slate-200 bg-white p-7 text-center shadow-sm">
    {status === "loading" ? <LoaderCircle className="mx-auto animate-spin text-teal-700" size={28} /> : <BadgeCheck className={`mx-auto ${status === "complete" ? "text-emerald-600" : "text-red-600"}`} size={30} />}
    <h1 className="mt-4 text-xl font-semibold text-slate-950">{status === "loading" ? "Verifying email" : status === "complete" ? "Email verified" : "Verification link invalid"}</h1>
    <p className="mt-2 text-sm leading-6 text-slate-600">{status === "error" ? "The link has expired or was already used." : status === "complete" ? "Your account is ready to use." : "This takes a moment."}</p>
    {status !== "loading" ? <Link className="mt-5 inline-block text-sm font-semibold text-teal-700" href={status === "complete" ? "/dashboard" : "/login"}>{status === "complete" ? "Open dashboard" : "Back to sign in"}</Link> : null}
  </section></main>;
}

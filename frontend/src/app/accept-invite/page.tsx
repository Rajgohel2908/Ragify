"use client";

import React, { useState, Suspense } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Crosshair, Loader2, AlertCircle, CheckCircle2 } from "lucide-react";

function AcceptInviteForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") || "";

  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (password.length < 10) {
      setError("Password must be at least 10 characters long");
      return;
    }

    if (!token) {
      setError("Invite token is missing from the link");
      return;
    }

    setLoading(true);

    try {
      const res = await fetch("/api/v1/auth/accept-invite", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token,
          display_name: displayName,
          password,
        }),
      });

      if (!res.ok) {
        const data = await res.json();
        setError(data.detail || "Unable to accept invite. Token may be expired.");
      } else {
        setSuccess(true);
      }
    } catch {
      setError("Network error connecting to service. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  if (success) {
    return (
      <div className="text-center py-4">
        <div className="w-12 h-12 rounded-2xl bg-[#C8F432]/10 border border-[#C8F432]/40 flex items-center justify-center text-[#C8F432] mx-auto mb-4">
          <CheckCircle2 className="w-6 h-6" />
        </div>
        <h3 className="text-base font-heading font-semibold text-white">
          Invitation Accepted
        </h3>
        <p className="mt-2 text-xs text-[#A1A1AA]">
          You have joined the workspace. Sign in to access your knowledge spaces.
        </p>
        <div className="mt-6">
          <Link
            href="/login"
            className="inline-flex items-center justify-center py-2.5 px-6 bg-[#C8F432] text-black font-semibold text-xs rounded-xl hover:bg-[#b5e025] transition-colors"
          >
            Sign In to Console
          </Link>
        </div>
      </div>
    );
  }

  return (
    <form className="space-y-4" onSubmit={handleSubmit}>
      {error && (
        <div className="p-3 rounded-lg bg-red-950/40 border border-red-800/50 flex items-start gap-2.5 text-xs text-red-300">
          <AlertCircle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      <div>
        <label className="block text-xs font-medium text-[#A1A1AA] mb-1.5">
          Your Full Name
        </label>
        <input
          type="text"
          required
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          placeholder="Elena Rostova"
          className="w-full px-3.5 py-2.5 bg-[#131316] border border-[#1E1E22] rounded-xl text-sm text-white placeholder-[#52525B] focus:outline-none focus:border-[#C8F432] transition-colors"
        />
      </div>

      <div>
        <label className="block text-xs font-medium text-[#A1A1AA] mb-1.5">
          Choose Password (min 10 characters)
        </label>
        <input
          type="password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="••••••••••••"
          className="w-full px-3.5 py-2.5 bg-[#131316] border border-[#1E1E22] rounded-xl text-sm text-white placeholder-[#52525B] focus:outline-none focus:border-[#C8F432] transition-colors"
        />
      </div>

      <button
        type="submit"
        disabled={loading}
        className="w-full py-2.5 px-4 bg-[#C8F432] text-black font-semibold rounded-xl text-sm hover:bg-[#b5e025] transition-colors flex items-center justify-center gap-2 disabled:opacity-50"
      >
        {loading && <Loader2 className="w-4 h-4 animate-spin" />}
        Accept Invite & Join
      </button>
    </form>
  );
}

export default function AcceptInvitePage() {
  return (
    <div className="min-h-screen bg-[#080808] text-white flex flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center mb-8">
        <Link href="/" className="inline-flex items-center gap-2 group mb-4">
          <div className="w-10 h-10 rounded-xl bg-[#131316] border border-[#1E1E22] flex items-center justify-center text-[#C8F432]">
            <Crosshair className="w-5 h-5" />
          </div>
          <span className="font-heading font-bold text-2xl tracking-tight text-white">
            LOCUS
          </span>
        </Link>
        <h2 className="text-xl font-heading font-semibold text-white tracking-tight">
          Workspace Invitation
        </h2>
        <p className="mt-1 text-xs text-[#A1A1AA]">
          You have been invited to collaborate on a Locus workspace
        </p>
      </div>

      <div className="sm:mx-auto sm:w-full sm:max-w-md px-4">
        <div className="bg-[#0E0E10] py-8 px-6 border border-[#1E1E22] rounded-2xl shadow-card sm:px-10">
          <Suspense fallback={<div className="text-center text-xs text-[#A1A1AA]">Loading invite...</div>}>
            <AcceptInviteForm />
          </Suspense>
        </div>
      </div>
    </div>
  );
}

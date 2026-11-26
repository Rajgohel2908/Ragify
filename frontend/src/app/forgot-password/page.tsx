"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Crosshair, Loader2, CheckCircle2, AlertCircle } from "lucide-react";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      await fetch("/api/v1/auth/forgot-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      // Always show generic success for anti-enumeration
      setSubmitted(true);
    } catch {
      setError("Network error connecting to service. Please try again.");
    } finally {
      setLoading(false);
    }
  };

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
          Reset your password
        </h2>
        <p className="mt-1 text-xs text-[#A1A1AA]">
          Enter your email to receive password reset instructions
        </p>
      </div>

      <div className="sm:mx-auto sm:w-full sm:max-w-md px-4">
        <div className="bg-[#0E0E10] py-8 px-6 border border-[#1E1E22] rounded-2xl shadow-card sm:px-10">
          {error && (
            <div className="mb-6 p-3 rounded-lg bg-red-950/40 border border-red-800/50 flex items-start gap-2.5 text-xs text-red-300">
              <AlertCircle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {submitted ? (
            <div className="text-center py-4">
              <div className="w-12 h-12 rounded-2xl bg-[#C8F432]/10 border border-[#C8F432]/40 flex items-center justify-center text-[#C8F432] mx-auto mb-4">
                <CheckCircle2 className="w-6 h-6" />
              </div>
              <h3 className="text-base font-heading font-semibold text-white">
                Check your inbox
              </h3>
              <p className="mt-2 text-xs text-[#A1A1AA]">
                If an account exists with <span className="text-white font-medium">{email}</span>, we have sent instructions to reset your password.
              </p>
              <div className="mt-6">
                <Link
                  href="/login"
                  className="inline-flex items-center justify-center py-2 px-4 bg-[#131316] border border-[#1E1E22] text-xs text-white rounded-xl hover:border-[#C8F432]/40 transition-colors"
                >
                  Return to Sign In
                </Link>
              </div>
            </div>
          ) : (
            <form className="space-y-4" onSubmit={handleSubmit}>
              <div>
                <label className="block text-xs font-medium text-[#A1A1AA] mb-1.5">
                  Email
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full px-3.5 py-2.5 bg-[#131316] border border-[#1E1E22] rounded-xl text-sm text-white placeholder-[#52525B] focus:outline-none focus:border-[#C8F432] transition-colors"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 bg-[#C8F432] text-black font-semibold rounded-xl text-sm hover:bg-[#b5e025] transition-colors flex items-center justify-center gap-2 disabled:opacity-50"
              >
                {loading && <Loader2 className="w-4 h-4 animate-spin" />}
                Send Reset Instructions
              </button>

              <div className="text-center pt-2">
                <Link href="/login" className="text-xs text-[#A1A1AA] hover:text-white transition-colors">
                  Remember password? Sign in
                </Link>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}

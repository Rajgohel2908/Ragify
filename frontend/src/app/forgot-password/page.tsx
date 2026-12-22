"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Loader2, CheckCircle2, AlertCircle } from "lucide-react";
import RagifyLogo from "@/components/RagifyLogo";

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
    <div className="min-h-screen text-fg flex flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center mb-8">
        <Link href="/" className="inline-flex items-center group mb-4">
          <RagifyLogo size="lg" iconSize={38} />
        </Link>
        <h2 className="text-xl font-heading font-semibold text-fg tracking-tight">
          Reset your password
        </h2>
        <p className="mt-1 text-xs text-muted">
          Enter your email to receive password reset instructions
        </p>
      </div>

      <div className="sm:mx-auto sm:w-full sm:max-w-md px-4">
        <div className="bg-carbon py-8 px-6 border border-graphite rounded-card shadow-card sm:px-10">
          {error && (
            <div className="mb-6 p-3 rounded-lg bg-crimson/10 border border-crimson/30 flex items-start gap-2.5 text-xs text-crimson">
              <AlertCircle className="w-4 h-4 text-crimson shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {submitted ? (
            <div className="text-center py-4">
              <div className="w-12 h-12 rounded-2xl bg-primary/10 border border-primary/40 flex items-center justify-center text-primary mx-auto mb-4">
                <CheckCircle2 className="w-6 h-6" />
              </div>
              <h3 className="text-base font-heading font-semibold text-fg">
                Check your inbox
              </h3>
              <p className="mt-2 text-xs text-muted">
                If an account exists with <span className="text-fg font-medium">{email}</span>, we have sent instructions to reset your password.
              </p>
              <div className="mt-6">
                <Link
                  href="/login"
                  className="inline-flex items-center justify-center py-2 px-4 bg-slate border border-graphite text-xs text-fg rounded-xl hover:border-primary/40 transition-colors"
                >
                  Return to Sign In
                </Link>
              </div>
            </div>
          ) : (
            <form className="space-y-4" onSubmit={handleSubmit}>
              <div>
                <label className="block text-xs font-medium text-muted mb-1.5">
                  Email
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full h-10 px-3.5 bg-input border border-graphite rounded-lg text-sm text-fg placeholder-faint focus:outline-none focus:border-primary transition-colors"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full h-10 px-4 bg-primary text-primary-foreground font-semibold rounded-lg text-sm hover:bg-primary-hover transition-colors flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer"
              >
                {loading && <Loader2 className="w-4 h-4 animate-spin" />}
                Send Reset Instructions
              </button>

              <div className="text-center pt-2">
                <Link href="/login" className="text-xs text-muted hover:text-fg transition-colors">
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

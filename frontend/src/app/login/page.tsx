"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Eye, EyeOff, Loader2, AlertCircle } from "lucide-react";
import RagifyLogo from "@/components/RagifyLogo";
import { getMe, setCsrfToken, formatApiError } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [needsMfa, setNeedsMfa] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    getMe().then((me) => {
      if (!mounted || !me) return;
      const rawRedirect =
        typeof window !== "undefined"
          ? new URLSearchParams(window.location.search).get("redirect")
          : null;
      const safeRedirect =
        rawRedirect && rawRedirect.startsWith("/") && !rawRedirect.startsWith("//")
          ? rawRedirect
          : "/console";
      router.replace(safeRedirect);
    });
    return () => {
      mounted = false;
    };
  }, [router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      const payload: Record<string, string> = { email, password };
      if (needsMfa) {
        payload.totp_code = totpCode;
      }

      const res = await fetch("/api/v1/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        if (res.status === 401 && res.headers.get("X-Locus-MFA-Required") === "true") {
          setNeedsMfa(true);
          setLoading(false);
          return;
        }
        let msg = "Invalid email or password";
        try {
          const data = await res.json();
          if (res.status === 429) {
            msg = "Too many login attempts. Please wait a few minutes before retrying.";
          } else {
            msg = formatApiError(data.detail, msg);
          }
        } catch {
          msg = `Server returned ${res.status}: ${res.statusText || "Internal Error"}`;
        }
        setError(msg);
        setLoading(false);
        return;
      }

      const data = await res.json();

      if (data.mfa_required) {
        setNeedsMfa(true);
        setLoading(false);
        return;
      }

      // Successful login
      if (data.csrf_token) {
        setCsrfToken(data.csrf_token);
      }
      const rawRedirect =
        typeof window !== "undefined"
          ? new URLSearchParams(window.location.search).get("redirect")
          : null;
      const safeRedirect =
        rawRedirect && rawRedirect.startsWith("/") && !rawRedirect.startsWith("//")
          ? rawRedirect
          : "/console";
      router.push(safeRedirect);
    } catch (err: any) {
      setError(err?.message || "Network error connecting to service. Please check your connection.");
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-obsidian text-fg flex items-center justify-center py-10 px-4 sm:px-6 lg:px-8">
      <div className="w-full max-w-5xl grid lg:grid-cols-12 gap-10 items-center">
        <div className="lg:col-span-6 w-full max-w-md mx-auto">
          <div className="mb-6">
            <Link href="/" className="inline-flex items-center group mb-4">
              <RagifyLogo size="lg" iconSize={38} />
            </Link>
            <h2 className="text-xl font-heading font-semibold text-fg tracking-tight">
              Sign in to your account
            </h2>
            <p className="mt-1 text-xs text-muted">
              Grounded knowledge retrieval and structured verification
            </p>
          </div>

          <div className="bg-card py-7 px-6 border border-graphite rounded-[14px] sm:px-8">
          {error && (
            <div className="mb-6 p-3 rounded-lg bg-crimson/10 border border-crimson/30 flex items-start gap-2.5 text-xs text-crimson">
              <AlertCircle className="w-4 h-4 text-crimson shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <form className="space-y-5" onSubmit={handleSubmit}>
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
                className="w-full h-10 px-3.5 bg-input border border-graphite rounded-[10px] text-[16px] sm:text-sm text-fg placeholder-faint focus:outline-none focus:border-primary transition-colors"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="block text-xs font-medium text-muted">
                  Password
                </label>
                <Link
                  href="/forgot-password"
                  className="text-xs text-primary hover:underline"
                >
                  Forgot password?
                </Link>
              </div>
              <div className="relative">
                <input
                  type={showPassword ? "text" : "password"}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••••••"
                  className="w-full h-10 px-3.5 bg-input border border-graphite rounded-[10px] text-[16px] sm:text-sm text-fg placeholder-faint focus:outline-none focus:border-primary transition-colors pr-10"
                />
                <div className="absolute inset-y-0 right-0 flex items-center pr-2 z-10">
                  <button
                    type="button"
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => setShowPassword((v) => !v)}
                    className="p-1.5 rounded-md text-subtle hover:text-fg transition-colors cursor-pointer"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>
            </div>

            {needsMfa && (
              <div>
                <label className="block text-xs font-medium text-primary mb-1.5">
                  Two-Factor Authentication Code
                </label>
                <input
                  type="text"
                  required
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value.trim())}
                  placeholder="6-digit code or recovery key"
                  className="w-full h-10 px-3.5 bg-input border border-primary/50 rounded-lg text-sm text-fg placeholder-faint focus:outline-none focus:border-primary transition-colors"
                />
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full h-10 px-4 bg-primary text-primary-foreground font-semibold rounded-lg text-sm hover:bg-primary-hover transition-colors flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer"
            >
              {loading && <Loader2 className="w-4 h-4 animate-spin" />}
              {needsMfa ? "Verify & Continue" : "Sign In"}
            </button>
          </form>

          <div className="mt-6 pt-6 border-t border-graphite text-center">
            <p className="text-xs text-muted">
              Don&apos;t have an account?{" "}
              <Link href="/signup" className="text-primary font-medium hover:underline">
                Create a workspace
              </Link>
            </p>
          </div>
        </div>
        </div>

        {/* Desktop Evidence Preview Panel */}
        <div className="hidden lg:block lg:col-span-6">
          <div className="rounded-[14px] border border-graphite bg-card p-6 space-y-4">
            <p className="text-xs font-mono text-primary">Evidence Trace</p>
            <p className="text-sm text-subtle">How many days of annual leave do full-time staff receive?</p>
            <p className="text-sm text-fg">
              Full-time staff receive 24 days of paid annual leave per calendar year.
              <sup className="ml-1 rounded bg-primary/15 px-1.5 py-0.5 font-mono text-[11px] text-primary">1</sup>
            </p>
            <div className="ml-5 h-6 w-px bg-primary" />
            <div className="rounded-[10px] border border-graphite bg-slate p-4 text-xs text-muted space-y-1.5">
              <div className="font-mono text-subtle">handbook.pdf, page 3</div>
              <p>
                Full-time employees are entitled to{" "}
                <mark className="rounded bg-primary/20 px-1 text-fg">24 days of paid annual leave</mark>{" "}
                each year.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Eye, EyeOff, AlertCircle, ArrowLeft, CheckCircle2, ShieldCheck } from "lucide-react";
import RagifyLogo from "@/components/RagifyLogo";
import ThemeSwitcher from "@/components/ThemeSwitcher";
import Button from "@/components/ui/Button";
import Input from "@/components/ui/Input";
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
    <div className="min-h-screen bg-obsidian text-fg flex flex-col">
      {/* Top Utility Bar */}
      <header className="w-full max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between shrink-0">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-[13px] font-medium text-muted hover:text-fg transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to home</span>
        </Link>
        <div className="w-24">
          <ThemeSwitcher />
        </div>
      </header>

      {/* Main Split Content */}
      <main className="flex-1 flex items-center justify-center px-4 sm:px-6 pb-10">
        <div className="w-full max-w-5xl grid lg:grid-cols-12 gap-10 lg:gap-14 items-center">
          {/* Left: Form */}
          <div className="lg:col-span-6 w-full max-w-md mx-auto">
            <div className="mb-6">
              <Link href="/" className="inline-flex items-center mb-5">
                <RagifyLogo size="md" iconSize={32} />
              </Link>
              <h1 className="text-2xl font-heading font-semibold text-fg tracking-tight">
                Sign in to Ragify
              </h1>
              <p className="mt-1.5 text-sm text-muted">
                Continue to your workspaces, files, and assistants.
              </p>
            </div>

            <div className="bg-card p-6 sm:p-8 border border-graphite rounded-[14px]">
              {error && (
                <div
                  role="alert"
                  aria-live="polite"
                  className="mb-5 p-3 rounded-[10px] bg-crimson/10 border border-crimson/30 flex items-start gap-2.5 text-xs text-crimson"
                >
                  <AlertCircle className="w-4 h-4 text-crimson shrink-0 mt-0.5" />
                  <span>{error}</span>
                </div>
              )}

              <form className="space-y-4" onSubmit={handleSubmit}>
                <div>
                  <label htmlFor="login-email" className="block text-[13px] font-medium text-fg mb-1.5">
                    Email
                  </label>
                  <Input
                    id="login-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                  />
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label htmlFor="login-password" className="block text-[13px] font-medium text-fg">
                      Password
                    </label>
                    <Link
                      href="/forgot-password"
                      className="text-xs font-medium text-primary hover:underline"
                    >
                      Forgot password?
                    </Link>
                  </div>
                  <div className="relative">
                    <Input
                      id="login-password"
                      type={showPassword ? "text" : "password"}
                      required
                      autoComplete="current-password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter your password"
                      className="pr-10"
                    />
                    <button
                      type="button"
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-2 top-1/2 -translate-y-1/2 w-7 h-7 inline-flex items-center justify-center rounded-[8px] text-subtle hover:text-fg hover:bg-slate transition-colors cursor-pointer"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                {needsMfa && (
                  <div className="p-3.5 rounded-[10px] bg-slate border border-primary/40 space-y-2">
                    <div className="flex items-center justify-between">
                      <label htmlFor="login-totp" className="text-xs font-medium text-primary flex items-center gap-1.5">
                        <ShieldCheck className="w-3.5 h-3.5" />
                        Two-Factor Authentication Code
                      </label>
                      <button
                        type="button"
                        onClick={() => {
                          setNeedsMfa(false);
                          setTotpCode("");
                        }}
                        className="text-[11px] text-muted hover:text-fg cursor-pointer"
                      >
                        Cancel
                      </button>
                    </div>
                    <Input
                      id="login-totp"
                      type="text"
                      required
                      autoFocus
                      autoComplete="one-time-code"
                      value={totpCode}
                      onChange={(e) => setTotpCode(e.target.value.trim())}
                      placeholder="6-digit code or recovery key"
                    />
                  </div>
                )}

                <Button
                  type="submit"
                  variant="primary"
                  size="lg"
                  loading={loading}
                  className="w-full mt-2"
                >
                  {needsMfa ? "Verify & Sign in" : "Sign in"}
                </Button>
              </form>

              <div className="mt-6 pt-5 border-t border-graphite text-center">
                <p className="text-xs text-muted">
                  New to Ragify?{" "}
                  <Link href="/signup" className="text-primary font-medium hover:underline">
                    Create a workspace
                  </Link>
                </p>
              </div>
            </div>
          </div>

          {/* Right: Desktop Evidence Preview */}
          <div className="hidden lg:block lg:col-span-6">
            <div className="rounded-[14px] border border-graphite bg-card p-7 space-y-5">
              <div className="flex items-center justify-between border-b border-graphite pb-4">
                <span className="inline-flex items-center gap-2 text-xs font-medium text-fg">
                  <CheckCircle2 className="w-4 h-4 text-emerald" />
                  Verified Workspace Retrieval
                </span>
                <span className="font-mono text-[11px] text-subtle">Evidence Trace</span>
              </div>

              <div className="space-y-3">
                <p className="text-xs font-medium text-subtle">
                  How many days of annual leave do full-time staff receive?
                </p>
                <p className="text-[15px] text-fg leading-relaxed">
                  Full-time staff receive 24 days of paid annual leave per calendar year, accrued monthly.
                  <sup className="ml-1.5 rounded bg-primary/15 px-1.5 py-0.5 font-mono text-[11px] font-medium text-primary">
                    1
                  </sup>
                </p>
                <div className="ml-5 h-7 w-px bg-primary" />
                <div className="rounded-[10px] border border-graphite bg-slate p-4 space-y-1.5">
                  <div className="font-mono text-[11px] text-subtle">handbook.pdf, page 3</div>
                  <p className="text-xs text-muted leading-relaxed">
                    Section 4.2 — Full-time employees are entitled to{" "}
                    <mark className="rounded bg-primary/20 px-1 text-fg">
                      24 days of paid annual leave
                    </mark>{" "}
                    in each calendar year.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}

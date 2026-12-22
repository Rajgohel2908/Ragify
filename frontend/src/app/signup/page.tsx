"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Eye, EyeOff, AlertCircle, ArrowLeft, CheckCircle2 } from "lucide-react";
import RagifyLogo from "@/components/RagifyLogo";
import ThemeSwitcher from "@/components/ThemeSwitcher";
import Button from "@/components/ui/Button";
import Input from "@/components/ui/Input";
import { setCsrfToken, formatApiError } from "@/lib/auth";

export default function SignupPage() {
  const router = useRouter();
  const [displayName, setDisplayName] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Compute password score client-side estimate
  const getPasswordScore = (pwd: string, mail: string): number => {
    if (!pwd || pwd.length < 10) return 0;
    if (mail && pwd.toLowerCase().includes(mail.split("@")[0]?.toLowerCase())) return 0;
    let score = 1;
    if (pwd.length >= 12) score += 1;
    if (/[A-Z]/.test(pwd) && /[a-z]/.test(pwd)) score += 1;
    if (/\d/.test(pwd) && /[^A-Za-z0-9]/.test(pwd)) score += 1;
    return Math.min(score, 4);
  };

  const pwdScore = getPasswordScore(password, email);
  const scoreColors = ["bg-graphite", "bg-crimson", "bg-amber", "bg-emerald/70", "bg-emerald"];

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (password.length < 10) {
      setError("Password must be at least 10 characters long");
      return;
    }

    if (email && password.toLowerCase().includes(email.split("@")[0]?.toLowerCase())) {
      setError("Password cannot contain your email username");
      return;
    }

    setLoading(true);

    try {
      const res = await fetch("/api/v1/auth/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          display_name: displayName,
          tenant_name: workspaceName,
          email,
          password,
        }),
      });

      if (!res.ok) {
        let msg = "Unable to complete signup. Please verify inputs.";
        try {
          const data = await res.json();
          if (res.status === 403) {
            msg = "New registrations are currently restricted. Contact support.";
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
      if (data.csrf_token) {
        setCsrfToken(data.csrf_token);
      }

      // Automatically authenticated upon registration: navigate directly to console
      router.push("/console");
      router.refresh();
    } catch (err: any) {
      setError(err?.message || "Network error connecting to service. Please try again.");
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
                Create your workspace
              </h1>
              <p className="mt-1.5 text-sm text-muted">
                Set up your private knowledge base in under a minute.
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
                <div className="grid sm:grid-cols-2 gap-3.5">
                  <div>
                    <label htmlFor="signup-name" className="block text-[13px] font-medium text-fg mb-1.5">
                      Full Name
                    </label>
                    <Input
                      id="signup-name"
                      type="text"
                      required
                      autoComplete="name"
                      value={displayName}
                      onChange={(e) => setDisplayName(e.target.value)}
                      placeholder="Alex Rivera"
                    />
                  </div>

                  <div>
                    <label htmlFor="signup-ws" className="block text-[13px] font-medium text-fg mb-1.5">
                      Workspace Name
                    </label>
                    <Input
                      id="signup-ws"
                      type="text"
                      required
                      autoComplete="organization"
                      value={workspaceName}
                      onChange={(e) => setWorkspaceName(e.target.value)}
                      placeholder="Acme Analytics"
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="signup-email" className="block text-[13px] font-medium text-fg mb-1.5">
                    Email
                  </label>
                  <Input
                    id="signup-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                  />
                </div>

                <div>
                  <label htmlFor="signup-password" className="block text-[13px] font-medium text-fg mb-1.5">
                    Password <span className="text-subtle font-normal">(min 10 characters)</span>
                  </label>
                  <div className="relative">
                    <Input
                      id="signup-password"
                      type={showPassword ? "text" : "password"}
                      required
                      autoComplete="new-password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Create a strong password"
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

                  {/* Password strength meter */}
                  {password.length > 0 && (
                    <div className="mt-2 space-y-1.5">
                      <div className="flex gap-1.5 h-1">
                        {[1, 2, 3, 4].map((step) => (
                          <div
                            key={step}
                            className={`flex-1 rounded-full transition-colors ${
                              step <= pwdScore ? scoreColors[pwdScore] : "bg-graphite"
                            }`}
                          />
                        ))}
                      </div>
                      <p className="text-[11px] text-subtle">
                        {pwdScore < 2
                          ? "Use at least 10 characters with uppercase and numbers"
                          : pwdScore < 4
                          ? "Good password"
                          : "Strong password"}
                      </p>
                    </div>
                  )}
                </div>

                <Button
                  type="submit"
                  variant="primary"
                  size="lg"
                  loading={loading}
                  disabled={pwdScore < 2}
                  className="w-full mt-2"
                >
                  Create workspace
                </Button>
              </form>

              <div className="mt-6 pt-5 border-t border-graphite text-center">
                <p className="text-xs text-muted">
                  Already have an account?{" "}
                  <Link href="/login" className="text-primary font-medium hover:underline">
                    Sign in
                  </Link>
                </p>
              </div>
            </div>
          </div>

          {/* Right: Desktop Preview */}
          <div className="hidden lg:block lg:col-span-6">
            <div className="rounded-[14px] border border-graphite bg-card p-7 space-y-5">
              <div className="flex items-center justify-between border-b border-graphite pb-4">
                <span className="text-xs font-mono text-primary font-medium">
                  Included in your workspace
                </span>
                <span className="text-xs text-subtle">Free to start</span>
              </div>

              <div className="space-y-3">
                {[
                  {
                    title: "Multi-format ingestion",
                    desc: "Upload PDF, DOCX, CSV, XLSX, TXT, images (OCR), or crawl websites.",
                  },
                  {
                    title: "Exact spreadsheet & SQL answers",
                    desc: "Counts, averages, and totals run over real rows without LLM arithmetic.",
                  },
                  {
                    title: "Citation drawer & Mermaid diagrams",
                    desc: "Inspect exact source paragraphs and export diagrams as PNG or SVG.",
                  },
                ].map((item) => (
                  <div
                    key={item.title}
                    className="p-4 rounded-[10px] bg-slate border border-graphite flex items-start gap-3"
                  >
                    <CheckCircle2 className="w-4 h-4 text-emerald shrink-0 mt-0.5" />
                    <div>
                      <div className="text-[13px] font-medium text-fg">{item.title}</div>
                      <p className="text-xs text-muted mt-0.5 leading-relaxed">{item.desc}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}

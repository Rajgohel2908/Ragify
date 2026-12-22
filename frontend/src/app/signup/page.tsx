"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Eye, EyeOff, Loader2, AlertCircle } from "lucide-react";
import RagifyLogo from "@/components/RagifyLogo";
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
  const scoreColors = ["bg-graphite", "bg-red-500", "bg-amber-500", "bg-emerald/70", "bg-emerald"];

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
    <div className="min-h-screen bg-obsidian text-fg flex items-center justify-center py-10 px-4 sm:px-6 lg:px-8">
      <div className="w-full max-w-5xl grid lg:grid-cols-12 gap-10 items-center">
        <div className="lg:col-span-6 w-full max-w-md mx-auto">
          <div className="mb-6">
            <Link href="/" className="inline-flex items-center group mb-4">
              <RagifyLogo size="lg" iconSize={38} />
            </Link>
            <h2 className="text-xl font-heading font-semibold text-fg tracking-tight">
              Create your workspace
            </h2>
            <p className="mt-1 text-xs text-muted">
              Deploy scoped knowledge spaces and grounded assistants
            </p>
          </div>

          <div className="bg-card py-7 px-6 border border-graphite rounded-[14px] sm:px-8">
          {error && (
            <div className="mb-6 p-3 rounded-lg bg-crimson/10 border border-crimson/30 flex items-start gap-2.5 text-xs text-crimson">
              <AlertCircle className="w-4 h-4 text-crimson shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <form className="space-y-4" onSubmit={handleSubmit}>
            <div>
              <label className="block text-xs font-medium text-muted mb-1">
                Your Full Name
              </label>
              <input
                type="text"
                required
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Alex Rivera"
                className="w-full h-10 px-3.5 bg-input border border-graphite rounded-[10px] text-[16px] sm:text-sm text-fg placeholder-faint focus:outline-none focus:border-primary transition-colors"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-muted mb-1">
                Workspace Name
              </label>
              <input
                type="text"
                required
                value={workspaceName}
                onChange={(e) => setWorkspaceName(e.target.value)}
                placeholder="Acme Analytics"
                className="w-full h-10 px-3.5 bg-input border border-graphite rounded-[10px] text-[16px] sm:text-sm text-fg placeholder-faint focus:outline-none focus:border-primary transition-colors"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-muted mb-1">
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
              <label className="block text-xs font-medium text-muted mb-1">
                Password (min 10 characters)
              </label>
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

              {/* Password strength indicators */}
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
                  <p className="text-[10px] text-subtle">
                    {pwdScore < 2
                      ? "Weak password: use at least 10 chars with uppercase and numbers"
                      : pwdScore < 4
                      ? "Good password"
                      : "Strong password"}
                  </p>
                </div>
              )}
            </div>

            <button
              type="submit"
              disabled={loading || pwdScore < 2}
              className="w-full mt-2 h-10 px-4 bg-primary text-primary-foreground font-semibold rounded-lg text-sm hover:bg-primary-hover transition-colors flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer"
            >
              {loading && <Loader2 className="w-4 h-4 animate-spin" />}
              Create Workspace
            </button>
          </form>

          <div className="mt-6 pt-6 border-t border-graphite text-center">
            <p className="text-xs text-muted">
              Already registered?{" "}
              <Link href="/login" className="text-primary font-medium hover:underline">
                Sign in
              </Link>
            </p>
          </div>
        </div>
        </div>

        {/* Desktop Preview Panel */}
        <div className="hidden lg:block lg:col-span-6">
          <div className="rounded-[14px] border border-graphite bg-card p-6 space-y-4">
            <p className="text-xs font-mono text-primary">Grounded by Default</p>
            <h3 className="font-heading text-lg font-semibold text-fg">
              Every workspace isolates its own documents, spaces, and assistants.
            </h3>
            <ul className="space-y-2.5 text-xs text-muted">
              <li className="px-3.5 py-2.5 rounded-[10px] bg-slate border border-graphite text-fg">
                Upload PDF, DOCX, CSV, XLSX, TXT, images, or website links
              </li>
              <li className="px-3.5 py-2.5 rounded-[10px] bg-slate border border-graphite text-fg">
                Deterministic SQL fast-path for spreadsheet counts &amp; averages
              </li>
              <li className="px-3.5 py-2.5 rounded-[10px] bg-slate border border-graphite text-fg">
                Shareable assistant links with citation verification
              </li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}

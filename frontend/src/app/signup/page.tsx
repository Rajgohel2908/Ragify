"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Crosshair, Eye, EyeOff, Loader2, AlertCircle } from "lucide-react";
import { setCsrfToken } from "@/lib/auth";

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
  const scoreColors = ["bg-[#1E1E22]", "bg-red-500", "bg-amber-500", "bg-lime-500", "bg-[#C8F432]"];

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
            msg = data.detail || msg;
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
    <div className="min-h-screen bg-[#080808] text-white flex flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center">
        <Link href="/" className="inline-flex items-center gap-2 group mb-4">
          <div className="w-10 h-10 rounded-xl bg-[#131316] border border-[#1E1E22] flex items-center justify-center text-[#C8F432] group-hover:border-[#C8F432]/40 transition-colors">
            <Crosshair className="w-5 h-5" />
          </div>
          <span className="font-heading font-bold text-2xl tracking-tight text-white">
            LOCUS
          </span>
        </Link>
        <h2 className="text-xl font-heading font-semibold text-white tracking-tight">
          Create your workspace
        </h2>
        <p className="mt-1 text-xs text-[#A1A1AA]">
          Deploy scoped knowledge spaces and grounded assistants
        </p>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md px-4">
        <div className="bg-[#0E0E10] py-8 px-6 border border-[#1E1E22] rounded-2xl shadow-card sm:px-10">
          {error && (
            <div className="mb-6 p-3 rounded-lg bg-red-950/40 border border-red-800/50 flex items-start gap-2.5 text-xs text-red-300">
              <AlertCircle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <form className="space-y-4" onSubmit={handleSubmit}>
            <div>
              <label className="block text-xs font-medium text-[#A1A1AA] mb-1">
                Your Full Name
              </label>
              <input
                type="text"
                required
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Alex Rivera"
                className="w-full px-3.5 py-2.5 bg-[#131316] border border-[#1E1E22] rounded-xl text-sm text-white placeholder-[#52525B] focus:outline-none focus:border-[#C8F432] transition-colors"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-[#A1A1AA] mb-1">
                Workspace Name
              </label>
              <input
                type="text"
                required
                value={workspaceName}
                onChange={(e) => setWorkspaceName(e.target.value)}
                placeholder="Acme Analytics"
                className="w-full px-3.5 py-2.5 bg-[#131316] border border-[#1E1E22] rounded-xl text-sm text-white placeholder-[#52525B] focus:outline-none focus:border-[#C8F432] transition-colors"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-[#A1A1AA] mb-1">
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

            <div>
              <label className="block text-xs font-medium text-[#A1A1AA] mb-1">
                Password (min 10 characters)
              </label>
              <div className="relative">
                <input
                  type={showPassword ? "text" : "password"}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••••••"
                  className="w-full px-3.5 py-2.5 bg-[#131316] border border-[#1E1E22] rounded-xl text-sm text-white placeholder-[#52525B] focus:outline-none focus:border-[#C8F432] transition-colors pr-10"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-[#71717A] hover:text-white transition-colors"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>

              {/* Password strength indicators */}
              {password.length > 0 && (
                <div className="mt-2 space-y-1.5">
                  <div className="flex gap-1.5 h-1">
                    {[1, 2, 3, 4].map((step) => (
                      <div
                        key={step}
                        className={`flex-1 rounded-full transition-colors ${
                          step <= pwdScore ? scoreColors[pwdScore] : "bg-[#1E1E22]"
                        }`}
                      />
                    ))}
                  </div>
                  <p className="text-[10px] text-[#71717A]">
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
              className="w-full mt-2 py-2.5 px-4 bg-[#C8F432] text-black font-semibold rounded-xl text-sm hover:bg-[#b5e025] transition-colors flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {loading && <Loader2 className="w-4 h-4 animate-spin" />}
              Create Workspace
            </button>
          </form>

          <div className="mt-6 pt-6 border-t border-[#1E1E22] text-center">
            <p className="text-xs text-[#A1A1AA]">
              Already registered?{" "}
              <Link href="/login" className="text-[#C8F432] font-medium hover:underline">
                Sign in
              </Link>
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

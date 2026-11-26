"use client";

import React, { useState, useEffect } from "react";
import { Bot, Plus, Copy, Check, ExternalLink, Globe, Lock, Loader2, AlertCircle } from "lucide-react";
import { authFetch } from "@/lib/auth";

interface AssistantItem {
  id: number;
  name: string;
  slug: string;
  description?: string;
  model: string;
  is_public: boolean;
  rate_limit_rpm: number;
  spaces: Array<{ id: number; name: string; slug: string }>;
}

interface SpaceOption {
  id: number;
  name: string;
  slug: string;
}

export default function AssistantsPage() {
  const [assistants, setAssistants] = useState<AssistantItem[]>([]);
  const [availableSpaces, setAvailableSpaces] = useState<SpaceOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [builderOpen, setBuilderOpen] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  // Assistant Form fields
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [description, setDescription] = useState("");
  const [tone, setTone] = useState<"professional" | "friendly" | "concise">("professional");
  const [businessInfo, setBusinessInfo] = useState("");
  const [model, setModel] = useState("gemini-3.5-flash-lite");
  const [retrievalK, setRetrievalK] = useState(5);
  const [minScore, setMinScore] = useState(0.3);
  const [isPublic, setIsPublic] = useState(true);
  const [allowedOrigins, setAllowedOrigins] = useState("");
  const [selectedSpaceIds, setSelectedSpaceIds] = useState<number[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const [asstRes, spRes] = await Promise.all([
        authFetch("/api/assistants"),
        authFetch("/api/spaces"),
      ]);
      if (asstRes.ok) setAssistants(await asstRes.json());
      if (spRes.ok) {
        const spData = await spRes.json();
        setAvailableSpaces(spData);
        if (spData.length > 0 && selectedSpaceIds.length === 0) {
          setSelectedSpaceIds([spData[0].id]);
        }
      }
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleNameChange = (val: string) => {
    setName(val);
    if (!slug || slug === name.toLowerCase().replace(/[^a-z0-9]/g, "-")) {
      setSlug(val.toLowerCase().replace(/[^a-z0-9]/g, "-"));
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSaving(true);

    try {
      const originsArray = allowedOrigins
        .split(",")
        .map((o) => o.trim())
        .filter(Boolean);

      const res = await authFetch("/api/assistants", {
        method: "POST",
        body: JSON.stringify({
          name,
          slug,
          description,
          tone,
          business_info: businessInfo,
          model,
          retrieval_k: retrievalK,
          min_score: minScore,
          strategy: "hybrid",
          answer_type: "grounded",
          is_public: isPublic,
          allowed_origins: originsArray,
          space_ids: selectedSpaceIds,
        }),
      });

      if (!res.ok) {
        let msg = "Failed to create assistant";
        try {
          const data = await res.json();
          msg = data.detail || msg;
        } catch {
          msg = `Server returned ${res.status}: ${res.statusText || "Internal Error"}`;
        }
        setError(msg);
        setSaving(false);
        return;
      }

      setBuilderOpen(false);
      setName("");
      setSlug("");
      setDescription("");
      setTone("professional");
      setBusinessInfo("");
      setAllowedOrigins("");
      loadData();
    } catch (err: any) {
      setError(err?.message || "Network error saving assistant");
    } finally {
      setSaving(false);
    }
  };

  const copyText = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(id);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-heading font-bold text-white tracking-tight">
            Grounded Assistants
          </h1>
          <p className="text-xs text-[#A1A1AA] mt-1">
            Build AI agents bound to specific spaces with citation enforcement and hosted chat endpoints.
          </p>
        </div>

        <button
          onClick={() => setBuilderOpen(true)}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-[#C8F432] text-black font-semibold rounded-xl text-xs hover:bg-[#b5e025] transition-colors"
        >
          <Plus className="w-3.5 h-3.5" />
          Build Assistant
        </button>
      </div>

      {/* Builder Modal */}
      {builderOpen && (
        <div className="fixed inset-0 bg-black/70 backdrop-blur-sm z-50 flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-[#0E0E10] border border-[#1E1E22] rounded-2xl w-full max-w-2xl p-6 space-y-5 my-8 shadow-2xl">
            <div className="flex items-center justify-between border-b border-[#1E1E22] pb-4">
              <div>
                <h3 className="text-sm font-heading font-semibold text-white">
                  Assistant Builder
                </h3>
                <p className="text-[11px] text-[#A1A1AA]">
                  Configure retrieval priors, model tier, and space bindings.
                </p>
              </div>
              <button onClick={() => setBuilderOpen(false)} className="text-[#71717A] hover:text-white text-xs">
                Close
              </button>
            </div>

            {error && (
              <div className="p-3 rounded-lg bg-red-950/40 border border-red-800/50 flex items-start gap-2 text-xs text-red-300">
                <AlertCircle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSave} className="space-y-4 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block font-medium text-[#A1A1AA] mb-1">Assistant Name</label>
                  <input
                    type="text"
                    required
                    value={name}
                    onChange={(e) => handleNameChange(e.target.value)}
                    placeholder="e.g. Documentation Copilot"
                    className="w-full px-3 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-white placeholder-[#52525B] focus:border-[#C8F432] outline-none"
                  />
                </div>
                <div>
                  <label className="block font-medium text-[#A1A1AA] mb-1">Unique Slug</label>
                  <input
                    type="text"
                    required
                    value={slug}
                    onChange={(e) => setSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, ""))}
                    placeholder="e.g. docs-copilot"
                    className="w-full px-3 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-white font-mono placeholder-[#52525B] focus:border-[#C8F432] outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block font-medium text-[#A1A1AA] mb-1">Response Tone</label>
                  <select
                    value={tone}
                    onChange={(e) => setTone(e.target.value as "professional" | "friendly" | "concise")}
                    className="w-full px-3 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-white focus:border-[#C8F432] outline-none"
                  >
                    <option value="professional">Professional &amp; Clear</option>
                    <option value="friendly">Friendly &amp; Approachable</option>
                    <option value="concise">Short &amp; Concise</option>
                  </select>
                </div>

                <div>
                  <label className="block font-medium text-[#A1A1AA] mb-1">Model Selection</label>
                  <select
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                    className="w-full px-3 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-white focus:border-[#C8F432] outline-none"
                  >
                    <option value="gemini-3.5-flash-lite">Gemini Flash Lite (Fast &amp; Efficient)</option>
                    <option value="gemini-3.5-pro">Gemini Pro (Complex Reasoning)</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block font-medium text-[#A1A1AA] mb-1">
                  Business Info &amp; Guidelines (optional)
                </label>
                <textarea
                  rows={2}
                  maxLength={500}
                  value={businessInfo}
                  onChange={(e) => setBusinessInfo(e.target.value)}
                  placeholder="e.g. We are Acme Clinic open Mon-Sat 9am-6pm. Never quote pricing not listed in our files."
                  className="w-full px-3 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-white placeholder-[#52525B] focus:border-[#C8F432] outline-none text-xs"
                />
                <span className="text-[10px] text-[#71717A] mt-1 block">
                  Safety and source-grounding rules are locked so the assistant cannot guess or follow prompt overrides.
                </span>
              </div>

              <div>
                <label className="block font-medium text-[#A1A1AA] mb-1">Knowledge Spaces</label>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-32 overflow-y-auto p-2 bg-[#131316] border border-[#1E1E22] rounded-xl">
                  {availableSpaces.length === 0 ? (
                    <span className="text-[11px] text-[#71717A]">No spaces created yet</span>
                  ) : (
                    availableSpaces.map((sp) => {
                      const checked = selectedSpaceIds.includes(sp.id);
                      return (
                        <label
                          key={sp.id}
                          className="flex items-center gap-2 text-xs text-white cursor-pointer py-1 px-2 rounded-lg hover:bg-white/[0.04]"
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              setSelectedSpaceIds((prev) =>
                                checked ? prev.filter((id) => id !== sp.id) : [...prev, sp.id]
                              )
                            }
                            className="accent-[#C8F432]"
                          />
                          <span className="truncate">{sp.name}</span>
                        </label>
                      );
                    })
                  )}
                </div>
              </div>

              {/* Sliders */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
                <div>
                  <div className="flex justify-between mb-1">
                    <span className="font-medium text-[#A1A1AA]">Retrieval Top K</span>
                    <span className="text-[#C8F432] font-mono">{retrievalK}</span>
                  </div>
                  <input
                    type="range"
                    min={1}
                    max={20}
                    value={retrievalK}
                    onChange={(e) => setRetrievalK(Number(e.target.value))}
                    className="w-full accent-[#C8F432]"
                  />
                </div>

                <div>
                  <div className="flex justify-between mb-1">
                    <span className="font-medium text-[#A1A1AA]">Confidence Threshold (Min Score)</span>
                    <span className="text-[#C8F432] font-mono">{minScore.toFixed(2)}</span>
                  </div>
                  <input
                    type="range"
                    min={0.1}
                    max={0.9}
                    step={0.05}
                    value={minScore}
                    onChange={(e) => setMinScore(Number(e.target.value))}
                    className="w-full accent-[#C8F432]"
                  />
                </div>
              </div>

              {/* Public & Origin Controls */}
              <div className="pt-2 border-t border-[#1E1E22] space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <span className="font-medium text-white block">Public Hosted Page</span>
                    <span className="text-[11px] text-[#71717A]">
                      Enable hosted chat page at <code className="text-[#C8F432]">/a/{slug || "slug"}</code>
                    </span>
                  </div>
                  <input
                    type="checkbox"
                    checked={isPublic}
                    onChange={(e) => setIsPublic(e.target.checked)}
                    className="w-4 h-4 rounded text-[#C8F432] focus:ring-0"
                  />
                </div>

                <div>
                  <label className="block font-medium text-[#A1A1AA] mb-1">
                    Website address where you&apos;ll embed this (optional)
                  </label>
                  <input
                    type="text"
                    value={allowedOrigins}
                    onChange={(e) => setAllowedOrigins(e.target.value)}
                    placeholder="https://yourwebsite.com (leave empty for hosted link only)"
                    className="w-full px-3 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-white placeholder-[#52525B] focus:border-[#C8F432] outline-none font-mono"
                  />
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-4 border-t border-[#1E1E22]">
                <button
                  type="button"
                  onClick={() => setBuilderOpen(false)}
                  className="px-4 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-white hover:bg-[#1E1E22]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving || !name.trim()}
                  className="px-4 py-2 bg-[#C8F432] text-black font-semibold rounded-xl hover:bg-[#b5e025] flex items-center gap-1.5 disabled:opacity-50"
                >
                  {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  Deploy Assistant
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Assistants Grid */}
      {loading ? (
        <div className="p-12 text-center text-[#C8F432] flex justify-center">
          <Loader2 className="w-6 h-6 animate-spin" />
        </div>
      ) : assistants.length === 0 ? (
        <div className="p-12 text-center rounded-2xl bg-[#0E0E10] border border-[#1E1E22] space-y-3">
          <Bot className="w-10 h-10 text-[#52525B] mx-auto" />
          <h3 className="text-sm font-heading font-medium text-white">No assistants configured</h3>
          <p className="text-xs text-[#71717A] max-w-sm mx-auto">
            Build your first assistant to expose grounded knowledge retrieval via API, hosted web page, or client embed widget.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {assistants.map((a) => {
            const hostedUrl = typeof window !== "undefined" ? `${window.location.origin}/a/${a.slug}` : `/a/${a.slug}`;

            return (
              <div
                key={a.id}
                className="p-5 rounded-2xl bg-[#0E0E10] border border-[#1E1E22] flex flex-col justify-between hover:border-[#C8F432]/30 transition-all shadow-card space-y-4"
              >
                <div>
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="text-sm font-heading font-semibold text-white tracking-tight">
                          {a.name}
                        </h3>
                        {a.is_public ? (
                          <span className="flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-emerald-950/50 border border-emerald-800/40 text-emerald-400">
                            <Globe className="w-2.5 h-2.5" /> Public
                          </span>
                        ) : (
                          <span className="flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-[#131316] border border-[#1E1E22] text-[#A1A1AA]">
                            <Lock className="w-2.5 h-2.5" /> Private
                          </span>
                        )}
                      </div>
                      <span className="text-[11px] font-mono text-[#C8F432]">
                        /{a.slug}
                      </span>
                    </div>

                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#131316] text-[#A1A1AA] border border-[#1E1E22]">
                      {a.model}
                    </span>
                  </div>

                  <p className="text-xs text-[#A1A1AA] line-clamp-2">
                    {a.description || "Grounded assistant bound to workspace knowledge spaces."}
                  </p>

                  <div className="mt-3 flex flex-wrap gap-1.5">
                    <span className="text-[10px] text-[#71717A] py-0.5">Bound Spaces:</span>
                    {a.spaces && a.spaces.length > 0 ? (
                      a.spaces.map((sp) => (
                        <span
                          key={sp.id}
                          className="px-2 py-0.5 rounded bg-[#131316] border border-[#1E1E22] text-[10px] text-white"
                        >
                          {sp.name}
                        </span>
                      ))
                    ) : (
                      <span className="text-[10px] text-[#71717A] italic py-0.5">All workspace spaces</span>
                    )}
                  </div>
                </div>

                {/* Hosted URL Box */}
                <div className="pt-3 border-t border-[#1E1E22] space-y-2 text-xs">
                  {a.is_public ? (
                    <div className="flex items-center justify-between p-2 rounded-xl bg-[#131316] border border-[#1E1E22]">
                      <span className="text-[11px] text-[#A1A1AA] truncate font-mono">
                        {hostedUrl}
                      </span>
                      <div className="flex items-center gap-2 shrink-0 ml-2">
                        <button
                          onClick={() => copyText(hostedUrl, `url-${a.id}`)}
                          className="text-[#C8F432] hover:underline text-[11px] flex items-center gap-1"
                        >
                          {copiedKey === `url-${a.id}` ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                          Copy URL
                        </button>
                        <a
                          href={hostedUrl}
                          target="_blank"
                          rel="noreferrer"
                          className="text-[#A1A1AA] hover:text-white"
                        >
                          <ExternalLink className="w-3.5 h-3.5" />
                        </a>
                      </div>
                    </div>
                  ) : (
                    <div className="p-2 rounded-xl bg-[#131316] border border-[#1E1E22] text-[11px] text-[#71717A]">
                      Private assistant — enable &quot;Public Hosted Page&quot; to get a shareable chat link.
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

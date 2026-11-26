"use client";

import React, { useState, useEffect } from "react";
import { Layers, Plus, FileText, Loader2, X, AlertCircle } from "lucide-react";
import { authFetch } from "@/lib/auth";

interface SpaceItem {
  id: number;
  name: string;
  slug: string;
  description?: string;
  created_at?: string;
}

interface SourceOption {
  id: number;
  name: string;
  source_type: string;
}

export default function SpacesPage() {
  const [spaces, setSpaces] = useState<SpaceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);

  // Form state
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [description, setDescription] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Attach modal state
  const [attachModalOpen, setAttachModalOpen] = useState(false);
  const [activeSpace, setActiveSpace] = useState<SpaceItem | null>(null);
  const [availableSources, setAvailableSources] = useState<SourceOption[]>([]);
  const [selectedSources, setSelectedSources] = useState<number[]>([]);
  const [attaching, setAttaching] = useState(false);

  const loadSpaces = async () => {
    try {
      const res = await authFetch("/api/spaces");
      if (res.ok) {
        const data = await res.json();
        setSpaces(data);
      }
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSpaces();
  }, []);

  const handleNameChange = (val: string) => {
    setName(val);
    if (!slug || slug === name.toLowerCase().replace(/[^a-z0-9]/g, "-")) {
      setSlug(val.toLowerCase().replace(/[^a-z0-9]/g, "-"));
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSaving(true);

    try {
      const res = await authFetch("/api/spaces", {
        method: "POST",
        body: JSON.stringify({ name, slug, description }),
      });

      if (!res.ok) {
        let msg = "Failed to create space";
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

      setModalOpen(false);
      setName("");
      setSlug("");
      setDescription("");
      loadSpaces();
    } catch (err: any) {
      setError(err?.message || "Network error connecting to service");
    } finally {
      setSaving(false);
    }
  };

  const openAttachModal = async (sp: SpaceItem) => {
    setActiveSpace(sp);
    setAttachModalOpen(true);
    setSelectedSources([]);
    try {
      const res = await authFetch("/api/sources");
      if (res.ok) {
        const data = await res.json();
        setAvailableSources(Array.isArray(data) ? data : []);
      }
    } catch {
      setAvailableSources([]);
    }
  };

  const handleAttachSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeSpace) return;
    setAttaching(true);

    try {
      await authFetch(`/api/spaces/${activeSpace.id}/sources`, {
        method: "POST",
        body: JSON.stringify({ source_ids: selectedSources }),
      });
      setAttachModalOpen(false);
      loadSpaces();
    } catch {
      // ignore
    } finally {
      setAttaching(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-heading font-bold text-white tracking-tight">
            Knowledge Spaces
          </h1>
          <p className="text-xs text-[#A1A1AA] mt-1">
            Segmented knowledge domains. Chunks indexed in one space are strictly isolated from others.
          </p>
        </div>

        <button
          onClick={() => setModalOpen(true)}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-[#C8F432] text-black font-semibold rounded-xl text-xs hover:bg-[#b5e025] transition-colors"
        >
          <Plus className="w-3.5 h-3.5" />
          Create Space
        </button>
      </div>

      {loading ? (
        <div className="p-12 text-center text-[#C8F432] flex justify-center">
          <Loader2 className="w-6 h-6 animate-spin" />
        </div>
      ) : spaces.length === 0 ? (
        <div className="p-12 text-center rounded-2xl bg-[#0E0E10] border border-[#1E1E22] space-y-3">
          <Layers className="w-10 h-10 text-[#52525B] mx-auto" />
          <h3 className="text-sm font-heading font-medium text-white">No spaces yet</h3>
          <p className="text-xs text-[#71717A] max-w-sm mx-auto">
            Create a space to organize your ingested documents, tables, or crawled web pages into an isolated retrieval scope.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {spaces.map((sp) => (
            <div
              key={sp.id}
              className="p-5 rounded-2xl bg-[#0E0E10] border border-[#1E1E22] flex flex-col justify-between hover:border-[#C8F432]/30 transition-all shadow-card"
            >
              <div>
                <div className="flex items-center justify-between mb-2">
                  <h3 className="text-sm font-heading font-semibold text-white tracking-tight">
                    {sp.name}
                  </h3>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#131316] border border-[#1E1E22] text-[#C8F432]">
                    /{sp.slug}
                  </span>
                </div>
                <p className="text-xs text-[#A1A1AA] line-clamp-2">
                  {sp.description || "No description provided."}
                </p>
              </div>

              <div className="mt-5 pt-3 border-t border-[#1E1E22] flex items-center justify-between text-xs">
                <span className="text-[11px] text-[#71717A]">
                  ID: #{sp.id}
                </span>
                <button
                  onClick={() => openAttachModal(sp)}
                  className="text-xs text-[#C8F432] hover:underline font-medium flex items-center gap-1"
                >
                  <FileText className="w-3.5 h-3.5" />
                  Attach Sources
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create Modal */}
      {modalOpen && (
        <div className="fixed inset-0 bg-black/70 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-[#0E0E10] border border-[#1E1E22] rounded-2xl w-full max-w-md p-6 space-y-5 shadow-2xl">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-heading font-semibold text-white">
                Create Knowledge Space
              </h3>
              <button
                onClick={() => setModalOpen(false)}
                className="text-[#71717A] hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {error && (
              <div className="p-3 rounded-lg bg-red-950/40 border border-red-800/50 flex items-start gap-2 text-xs text-red-300">
                <AlertCircle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleCreate} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-[#A1A1AA] mb-1">
                  Space Name
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => handleNameChange(e.target.value)}
                  placeholder="e.g. Engineering Docs"
                  className="w-full px-3 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-xs text-white placeholder-[#52525B] focus:outline-none focus:border-[#C8F432]"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-[#A1A1AA] mb-1">
                  Unique Slug
                </label>
                <input
                  type="text"
                  required
                  value={slug}
                  onChange={(e) => setSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, ""))}
                  placeholder="e.g. engineering-docs"
                  className="w-full px-3 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-xs text-white font-mono placeholder-[#52525B] focus:outline-none focus:border-[#C8F432]"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-[#A1A1AA] mb-1">
                  Description
                </label>
                <textarea
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Knowledge scope description..."
                  className="w-full px-3 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-xs text-white placeholder-[#52525B] focus:outline-none focus:border-[#C8F432]"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="px-4 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-xs text-white hover:bg-[#1E1E22]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving || !name.trim()}
                  className="px-4 py-2 bg-[#C8F432] text-black font-semibold rounded-xl text-xs hover:bg-[#b5e025] flex items-center gap-1.5 disabled:opacity-50"
                >
                  {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  Create
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Attach Sources Modal */}
      {attachModalOpen && activeSpace && (
        <div className="fixed inset-0 bg-black/70 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-[#0E0E10] border border-[#1E1E22] rounded-2xl w-full max-w-lg p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-sm font-heading font-semibold text-white">
                  Attach Sources to {activeSpace.name}
                </h3>
                <p className="text-[11px] text-[#A1A1AA]">
                  Select existing ingested sources to bind to this space.
                </p>
              </div>
              <button
                onClick={() => setAttachModalOpen(false)}
                className="text-[#71717A] hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleAttachSubmit} className="space-y-4">
              <div className="max-h-60 overflow-y-auto space-y-2 pr-1">
                {availableSources.length === 0 ? (
                  <p className="text-xs text-[#71717A] py-4 text-center">
                    No sources available in workspace. Ingest files or crawl URLs first.
                  </p>
                ) : (
                  availableSources.map((src) => {
                    const checked = selectedSources.includes(src.id);
                    return (
                      <label
                        key={src.id}
                        className={`flex items-center justify-between p-2.5 rounded-xl border text-xs cursor-pointer transition-colors ${
                          checked
                            ? "bg-[#C8F432]/10 border-[#C8F432]/40 text-white"
                            : "bg-[#131316] border-[#1E1E22] text-[#A1A1AA] hover:border-[#1E1E22]/80"
                        }`}
                      >
                        <div className="flex items-center gap-2.5">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={(e) => {
                              if (e.target.checked) {
                                setSelectedSources([...selectedSources, src.id]);
                              } else {
                                setSelectedSources(selectedSources.filter((id) => id !== src.id));
                              }
                            }}
                            className="rounded border-[#1E1E22] text-[#C8F432] focus:ring-0"
                          />
                          <span className="font-medium text-white">{src.name}</span>
                        </div>
                        <span className="text-[10px] font-mono uppercase text-[#71717A]">
                          {src.source_type}
                        </span>
                      </label>
                    );
                  })
                )}
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-[#1E1E22]">
                <button
                  type="button"
                  onClick={() => setAttachModalOpen(false)}
                  className="px-4 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-xs text-white hover:bg-[#1E1E22]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={attaching || selectedSources.length === 0}
                  className="px-4 py-2 bg-[#C8F432] text-black font-semibold rounded-xl text-xs hover:bg-[#b5e025] flex items-center gap-1.5 disabled:opacity-50"
                >
                  {attaching && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  Attach ({selectedSources.length})
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

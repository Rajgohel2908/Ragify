"use client";

import React, { useState, useEffect, useMemo } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  Layers,
  Plus,
  FileText,
  Loader2,
  X,
  AlertCircle,
  Search,
  Folder,
  FolderOpen,
  ArrowLeft,
  Check,
  Trash2,
  ExternalLink,
  Bot,
  FileSpreadsheet,
  Globe,
  Calendar,
  Sparkles,
  Database,
  CheckCircle2,
  HelpCircle,
  Filter,
  BookOpen,
  Briefcase,
  Shield,
  Cpu,
  Bookmark,
  Edit3,
} from "lucide-react";
import { authFetch } from "@/lib/auth";

interface SpaceItem {
  id: number;
  name: string;
  slug: string;
  description?: string;
  created_at?: string;
  sources_count?: number;
  assistants_count?: number;
  total_chunks?: number;
  sources?: AttachedSource[];
}

interface AttachedSource {
  id: number;
  name: string;
  source_type: string;
  created_at?: string;
  is_indexed?: boolean;
  chunks_count?: number;
}

interface WorkspaceSource {
  id: number;
  name: string;
  source_type: string;
  created_at?: string;
  is_indexed?: boolean;
  chunks_count?: number;
}

const SPACE_ICONS = [
  { id: "folder", label: "Folder", icon: Folder },
  { id: "book", label: "Docs / Books", icon: BookOpen },
  { id: "briefcase", label: "Business", icon: Briefcase },
  { id: "sparkles", label: "AI Knowledge", icon: Sparkles },
  { id: "shield", label: "Policies / Compliance", icon: Shield },
  { id: "cpu", label: "Technical / API", icon: Cpu },
];

export default function SpacesPage() {
  const [spaces, setSpaces] = useState<SpaceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");

  // Navigation / View State: Directory | Dedicated Space Page | Create Space Page
  const [selectedSpaceId, setSelectedSpaceId] = useState<number | null>(null);
  const [selectedSpaceData, setSelectedSpaceData] = useState<SpaceItem | null>(null);
  const [loadingSpaceDetails, setLoadingSpaceDetails] = useState(false);
  const [isCreatingSpace, setIsCreatingSpace] = useState(false);

  // Dedicated Space View Filters
  const [spaceDocSearch, setSpaceDocSearch] = useState("");
  const [spaceDocFilter, setSpaceDocFilter] = useState<"all" | "doc" | "data" | "web">("all");

  // Create Space Form State (Dedicated Page View)
  const [createName, setCreateName] = useState("");
  const [createSlug, setCreateSlug] = useState("");
  const [isCustomSlug, setIsCustomSlug] = useState(false);
  const [createDescription, setCreateDescription] = useState("");
  const [selectedIconId, setSelectedIconId] = useState("folder");
  const [createSelectedSourceIds, setCreateSelectedSourceIds] = useState<number[]>([]);
  const [createDocSearch, setCreateDocSearch] = useState("");
  const [createDocFilter, setCreateDocFilter] = useState<"all" | "doc" | "data" | "web">("all");
  const [savingCreate, setSavingCreate] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // Manage / Attach Documents Modal State (for existing spaces)
  const [manageDocsOpen, setManageDocsOpen] = useState(false);
  const [allWorkspaceSources, setAllWorkspaceSources] = useState<WorkspaceSource[]>([]);
  const [selectedSourceIds, setSelectedSourceIds] = useState<number[]>([]);
  const [loadingSources, setLoadingSources] = useState(false);
  const [savingSources, setSavingSources] = useState(false);
  const [modalSearchQuery, setModalSearchQuery] = useState("");
  const [modalCategoryFilter, setModalCategoryFilter] = useState<"all" | "doc" | "data" | "web">("all");

  // Delete Space Confirmation Modal
  const [deleteModalTarget, setDeleteModalTarget] = useState<SpaceItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  // Edit Space Modal
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [editName, setEditName] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);

  // Toast State
  const [toast, setToast] = useState<{ message: string; type: "success" | "error" } | null>(null);

  // Auto-dismiss toast
  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => setToast(null), 4000);
      return () => clearTimeout(timer);
    }
  }, [toast]);

  // Load all spaces
  const loadSpaces = async () => {
    try {
      setLoading(true);
      const res = await authFetch("/api/spaces");
      if (res.ok) {
        const data = await res.json();
        setSpaces(Array.isArray(data) ? data : []);
      }
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  // Load workspace sources (for creation & manage modals)
  const loadWorkspaceSources = async () => {
    try {
      setLoadingSources(true);
      const res = await authFetch("/api/sources");
      if (res.ok) {
        const data = await res.json();
        setAllWorkspaceSources(Array.isArray(data) ? data : []);
      }
    } catch {
      setAllWorkspaceSources([]);
    } finally {
      setLoadingSources(false);
    }
  };

  useEffect(() => {
    loadSpaces();
    loadWorkspaceSources();
  }, []);

  // Load specific space details when selected
  const loadSpaceDetails = async (spaceId: number) => {
    try {
      setLoadingSpaceDetails(true);
      const res = await authFetch(`/api/spaces/${spaceId}`);
      if (res.ok) {
        const data = await res.json();
        setSelectedSpaceData(data);
      }
    } catch {
      // ignore
    } finally {
      setLoadingSpaceDetails(false);
    }
  };

  useEffect(() => {
    if (selectedSpaceId) {
      loadSpaceDetails(selectedSpaceId);
    } else {
      setSelectedSpaceData(null);
    }
  }, [selectedSpaceId]);

  // Handle Slug Generation in Create Form
  const handleCreateNameChange = (val: string) => {
    setCreateName(val);
    if (!isCustomSlug) {
      setCreateSlug(val.toLowerCase().replace(/[^a-z0-9]/g, "-").replace(/-+/g, "-").replace(/^-|-$/g, ""));
    }
  };

  // Reset Create Form
  const resetCreateForm = () => {
    setCreateName("");
    setCreateSlug("");
    setIsCustomSlug(false);
    setCreateDescription("");
    setSelectedIconId("folder");
    setCreateSelectedSourceIds([]);
    setCreateDocSearch("");
    setCreateDocFilter("all");
    setCreateError(null);
  };

  // Open Create Page
  const handleOpenCreatePage = () => {
    resetCreateForm();
    setIsCreatingSpace(true);
    setSelectedSpaceId(null);
    if (allWorkspaceSources.length === 0) {
      loadWorkspaceSources();
    }
  };

  // Handle Create Space Submit
  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!createName.trim()) return;
    setCreateError(null);
    setSavingCreate(true);

    const finalSlug = (createSlug.trim() || createName.toLowerCase().replace(/[^a-z0-9]/g, "-")).replace(/-+/g, "-").replace(/^-|-$/g, "");

    try {
      // 1. Create Space
      const res = await authFetch("/api/spaces", {
        method: "POST",
        body: JSON.stringify({
          name: createName.trim(),
          slug: finalSlug,
          description: createDescription.trim(),
        }),
      });

      if (!res.ok) {
        let msg = "Failed to create space";
        try {
          const data = await res.json();
          msg = data.detail || msg;
        } catch {
          msg = `Server returned ${res.status}`;
        }
        setCreateError(msg);
        setSavingCreate(false);
        return;
      }

      const created = await res.json();

      // 2. If initial documents were chosen, attach them directly
      if (createSelectedSourceIds.length > 0) {
        try {
          await authFetch(`/api/spaces/${created.id}/sources`, {
            method: "PUT",
            body: JSON.stringify({ source_ids: createSelectedSourceIds }),
          });
        } catch {
          // ignore attachment failure
        }
      }

      await loadSpaces();
      setIsCreatingSpace(false);
      setSelectedSpaceId(created.id);
      setToast({
        message: `Knowledge space "${created.name}" created with ${createSelectedSourceIds.length} document(s)!`,
        type: "success",
      });
    } catch (err: any) {
      setCreateError(err?.message || "Network error");
    } finally {
      setSavingCreate(false);
    }
  };

  // Open Manage Documents Modal
  const openManageDocumentsModal = async (space: SpaceItem) => {
    setManageDocsOpen(true);
    setLoadingSources(true);
    setModalSearchQuery("");
    setModalCategoryFilter("all");

    try {
      const spaceRes = await authFetch(`/api/spaces/${space.id}`);
      let currentAttachedIds: number[] = [];
      if (spaceRes.ok) {
        const spaceData = await spaceRes.json();
        if (Array.isArray(spaceData.sources)) {
          currentAttachedIds = spaceData.sources.map((s: any) => s.id);
        }
      }
      setSelectedSourceIds(currentAttachedIds);

      const sourcesRes = await authFetch("/api/sources");
      if (sourcesRes.ok) {
        const data = await sourcesRes.json();
        setAllWorkspaceSources(Array.isArray(data) ? data : []);
      }
    } catch {
      setAllWorkspaceSources([]);
    } finally {
      setLoadingSources(false);
    }
  };

  // Save Document Selection for Active Space
  const handleSaveDocumentSelection = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetSpace = selectedSpaceData || spaces.find((s) => s.id === selectedSpaceId);
    if (!targetSpace) return;

    setSavingSources(true);
    try {
      const res = await authFetch(`/api/spaces/${targetSpace.id}/sources`, {
        method: "PUT",
        body: JSON.stringify({ source_ids: selectedSourceIds }),
      });

      if (!res.ok) {
        throw new Error("Failed to update space documents");
      }

      setManageDocsOpen(false);
      await loadSpaces();
      if (selectedSpaceId) {
        await loadSpaceDetails(selectedSpaceId);
      }
      setToast({
        message: `Updated space documents (${selectedSourceIds.length} attached)`,
        type: "success",
      });
    } catch (err: any) {
      setToast({ message: err.message || "Failed to save document selection", type: "error" });
    } finally {
      setSavingSources(false);
    }
  };

  // Remove Single Source Directly
  const handleRemoveSource = async (sourceId: number, sourceName: string) => {
    if (!selectedSpaceId) return;
    try {
      const res = await authFetch(`/api/spaces/${selectedSpaceId}/sources/${sourceId}`, {
        method: "DELETE",
      });
      if (res.ok) {
        await loadSpaceDetails(selectedSpaceId);
        await loadSpaces();
        setToast({ message: `Removed "${sourceName}" from space`, type: "success" });
      }
    } catch {
      setToast({ message: "Failed to remove document", type: "error" });
    }
  };

  // Delete Space Handler
  const handleConfirmDeleteSpace = async () => {
    if (!deleteModalTarget) return;
    setDeleting(true);
    try {
      const res = await authFetch(`/api/spaces/${deleteModalTarget.id}`, {
        method: "DELETE",
      });
      if (res.ok) {
        setDeleteModalTarget(null);
        if (selectedSpaceId === deleteModalTarget.id) {
          setSelectedSpaceId(null);
        }
        await loadSpaces();
        setToast({ message: `Deleted space "${deleteModalTarget.name}"`, type: "success" });
      } else {
        throw new Error("Failed to delete space");
      }
    } catch (err: any) {
      setToast({ message: err.message || "Could not delete space", type: "error" });
    } finally {
      setDeleting(false);
    }
  };

  // Helpers to classify file types
  const getFileCategory = (name: string, type: string): "doc" | "data" | "web" => {
    if (type === "web" || name.startsWith("http")) return "web";
    const lower = name.toLowerCase();
    if (lower.endsWith(".csv") || lower.endsWith(".xlsx") || lower.endsWith(".xls")) return "data";
    return "doc";
  };

  const getSourceIcon = (name: string, type: string) => {
    const cat = getFileCategory(name, type);
    if (cat === "web") return <Globe className="w-4 h-4 text-cyan-400" />;
    if (cat === "data") return <FileSpreadsheet className="w-4 h-4 text-emerald" />;
    const lower = name.toLowerCase();
    if (lower.endsWith(".pdf")) return <FileText className="w-4 h-4 text-crimson" />;
    return <FileText className="w-4 h-4 text-electric" />;
  };

  // Filtered spaces for directory
  const filteredSpaces = useMemo(() => {
    if (!searchQuery.trim()) return spaces;
    const q = searchQuery.toLowerCase();
    return spaces.filter(
      (s) => s.name.toLowerCase().includes(q) || s.slug.toLowerCase().includes(q) || (s.description && s.description.toLowerCase().includes(q))
    );
  }, [spaces, searchQuery]);

  // Filtered sources inside active space
  const filteredSpaceSources = useMemo(() => {
    if (!selectedSpaceData?.sources) return [];
    return selectedSpaceData.sources.filter((src) => {
      const matchesSearch = src.name.toLowerCase().includes(spaceDocSearch.toLowerCase());
      if (!matchesSearch) return false;
      if (spaceDocFilter === "all") return true;
      const cat = getFileCategory(src.name, src.source_type);
      return cat === spaceDocFilter;
    });
  }, [selectedSpaceData, spaceDocSearch, spaceDocFilter]);

  // Filtered sources for Create Space Page
  const filteredCreateSources = useMemo(() => {
    return allWorkspaceSources.filter((src) => {
      const matchesSearch = src.name.toLowerCase().includes(createDocSearch.toLowerCase());
      if (!matchesSearch) return false;
      if (createDocFilter === "all") return true;
      const cat = getFileCategory(src.name, src.source_type);
      return cat === createDocFilter;
    });
  }, [allWorkspaceSources, createDocSearch, createDocFilter]);

  // Filtered modal sources for Manage Docs
  const filteredModalSources = useMemo(() => {
    return allWorkspaceSources.filter((src) => {
      const matchesSearch = src.name.toLowerCase().includes(modalSearchQuery.toLowerCase());
      if (!matchesSearch) return false;
      if (modalCategoryFilter === "all") return true;
      const cat = getFileCategory(src.name, src.source_type);
      return cat === modalCategoryFilter;
    });
  }, [allWorkspaceSources, modalSearchQuery, modalCategoryFilter]);

  // ═══════════════════════════════════════════════════════════════════════════
  // VIEW 1: DEDICATED CREATE KNOWLEDGE SPACE PAGE
  // ═══════════════════════════════════════════════════════════════════════════
  if (isCreatingSpace) {
    const SelectedIconComponent = SPACE_ICONS.find((i) => i.id === selectedIconId)?.icon || Folder;

    return (
      <div className="max-w-5xl mx-auto space-y-6">
        {/* Navigation Breadcrumb */}
        <div className="flex items-center justify-between">
          <button
            type="button"
            onClick={() => setIsCreatingSpace(false)}
            className="inline-flex items-center gap-2 text-xs font-medium text-muted hover:text-fg transition-colors group cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5 group-hover:-translate-x-0.5 transition-transform" />
            <span>Knowledge Spaces</span>
            <span className="text-graphite">/</span>
            <span className="text-fg font-semibold">New Space</span>
          </button>

          <button
            type="button"
            onClick={() => setIsCreatingSpace(false)}
            className="text-xs text-muted hover:text-fg font-medium"
          >
            Cancel
          </button>
        </div>

        {/* Page Header */}
        <div className="border-b border-graphite pb-5">
          <h1 className="text-2xl font-heading font-bold text-fg tracking-tight">
            Create Knowledge Space
          </h1>
          <p className="text-xs text-muted mt-1.5 max-w-2xl leading-relaxed">
            A Knowledge Space groups related files, sheets, and pages into a dedicated partition. AI assistants assigned to this space search only within these files.
          </p>
        </div>

        {createError && (
          <div className="p-4 rounded-xl bg-crimson/10 border border-crimson/30 flex items-start gap-3 text-xs text-crimson">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{createError}</span>
          </div>
        )}

        <form onSubmit={handleCreateSubmit} className="space-y-8">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Left Column: Form Details (8 Cols) */}
            <div className="lg:col-span-8 space-y-6">
              {/* Section 1: Space Identity */}
              <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-5 shadow-card">
                <div className="flex items-center gap-2.5 pb-3 border-b border-graphite/60">
                  <div className="w-7 h-7 rounded-lg bg-[#C8F432]/10 border border-[#C8F432]/30 flex items-center justify-center text-[#C8F432]">
                    <SelectedIconComponent className="w-4 h-4" />
                  </div>
                  <div>
                    <h2 className="text-sm font-heading font-semibold text-fg">
                      Space Identity
                    </h2>
                    <p className="text-[11px] text-muted">
                      Give your space a clear, descriptive name.
                    </p>
                  </div>
                </div>

                {/* Icon Selection */}
                <div>
                  <label className="block text-xs font-medium text-fg mb-2">
                    Choose Space Icon
                  </label>
                  <div className="flex flex-wrap items-center gap-2">
                    {SPACE_ICONS.map((item) => {
                      const IconComp = item.icon;
                      const active = selectedIconId === item.id;
                      return (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => setSelectedIconId(item.id)}
                          className={`flex items-center gap-2 px-3 py-2 rounded-xl text-xs font-medium transition-all cursor-pointer border ${
                            active
                              ? "bg-[#C8F432]/15 border-[#C8F432] text-white shadow-[0_0_12px_rgba(200,244,50,0.15)]"
                              : "bg-[#131316] border-graphite text-muted hover:text-fg hover:border-muted/50"
                          }`}
                        >
                          <IconComp className={`w-3.5 h-3.5 ${active ? "text-[#C8F432]" : "text-muted"}`} />
                          <span>{item.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Space Name */}
                <div>
                  <label className="block text-xs font-medium text-fg mb-1.5">
                    Space Name <span className="text-crimson">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={createName}
                    onChange={(e) => handleCreateNameChange(e.target.value)}
                    placeholder="e.g. Employee Handbook & HR Policies"
                    className="w-full px-3.5 py-2.5 bg-[#131316] border border-graphite rounded-xl text-sm text-fg placeholder:text-muted focus:outline-none focus:border-[#C8F432] transition-colors"
                  />
                </div>

                {/* Slug Preview & Toggle */}
                <div className="p-3.5 rounded-xl bg-[#131316] border border-graphite/60 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-muted">
                      Unique Partition Slug:{" "}
                      <code className="text-[#C8F432] font-mono">
                        /{createSlug || "space-slug"}
                      </code>
                    </span>
                    <button
                      type="button"
                      onClick={() => setIsCustomSlug(!isCustomSlug)}
                      className="text-[11px] text-electric hover:underline font-mono"
                    >
                      {isCustomSlug ? "Auto-generate" : "Customize Slug"}
                    </button>
                  </div>

                  {isCustomSlug && (
                    <input
                      type="text"
                      value={createSlug}
                      onChange={(e) => setCreateSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, ""))}
                      placeholder="custom-slug"
                      className="w-full px-3 py-1.5 bg-[#0E0E10] border border-graphite rounded-lg text-xs font-mono text-fg focus:outline-none focus:border-[#C8F432]"
                    />
                  )}
                </div>

                {/* Description */}
                <div>
                  <label className="block text-xs font-medium text-fg mb-1.5">
                    Knowledge Scope Description (optional)
                  </label>
                  <textarea
                    rows={2}
                    value={createDescription}
                    onChange={(e) => setCreateDescription(e.target.value)}
                    placeholder="e.g. Leave rules, medical insurance, onboarding procedures, and code of conduct..."
                    className="w-full px-3.5 py-2 bg-[#131316] border border-graphite rounded-xl text-xs text-fg placeholder:text-muted focus:outline-none focus:border-[#C8F432] transition-colors"
                  />
                  <p className="text-[11px] text-muted mt-1">
                    Helps team members and assistants understand what knowledge lives inside this space.
                  </p>
                </div>
              </div>

              {/* Section 2: Initial Documents Selection (Integrated into creation) */}
              <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-graphite/60">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-sm font-heading font-semibold text-fg">
                        Initial Documents (Optional)
                      </h2>
                      <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-[#C8F432]/10 border border-[#C8F432]/30 text-[#C8F432]">
                        {createSelectedSourceIds.length} Selected
                      </span>
                    </div>
                    <p className="text-[11px] text-muted mt-0.5">
                      Select workspace documents to attach immediately upon creation. You can also add more later.
                    </p>
                  </div>

                  {/* Filter & Select All Actions */}
                  <div className="flex items-center gap-2 self-start sm:self-auto">
                    <button
                      type="button"
                      onClick={() => {
                        const filteredIds = filteredCreateSources.map((s) => s.id);
                        const combined = Array.from(new Set([...createSelectedSourceIds, ...filteredIds]));
                        setCreateSelectedSourceIds(combined);
                      }}
                      className="px-2.5 py-1 rounded-lg bg-[#131316] border border-graphite text-[11px] font-mono text-muted hover:text-fg transition-colors"
                    >
                      Select All
                    </button>
                    <button
                      type="button"
                      onClick={() => setCreateSelectedSourceIds([])}
                      className="px-2.5 py-1 rounded-lg bg-[#131316] border border-graphite text-[11px] font-mono text-muted hover:text-fg transition-colors"
                    >
                      Clear
                    </button>
                  </div>
                </div>

                {/* Filter and Search Bar */}
                <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
                  <div className="relative w-full sm:w-64">
                    <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
                    <input
                      type="text"
                      placeholder="Search files..."
                      value={createDocSearch}
                      onChange={(e) => setCreateDocSearch(e.target.value)}
                      className="w-full pl-9 pr-3 py-1.5 bg-[#131316] border border-graphite rounded-xl text-xs text-fg placeholder:text-muted focus:outline-none focus:border-[#C8F432]/50"
                    />
                  </div>

                  <div className="flex items-center bg-[#131316] border border-graphite rounded-xl p-0.5 text-xs self-start sm:self-auto">
                    <button
                      type="button"
                      onClick={() => setCreateDocFilter("all")}
                      className={`px-2.5 py-1 rounded-lg transition-colors cursor-pointer ${
                        createDocFilter === "all" ? "bg-[#1E1E22] text-white font-medium" : "text-muted hover:text-fg"
                      }`}
                    >
                      All ({allWorkspaceSources.length})
                    </button>
                    <button
                      type="button"
                      onClick={() => setCreateDocFilter("doc")}
                      className={`px-2.5 py-1 rounded-lg transition-colors cursor-pointer ${
                        createDocFilter === "doc" ? "bg-[#1E1E22] text-white font-medium" : "text-muted hover:text-fg"
                      }`}
                    >
                      Docs
                    </button>
                    <button
                      type="button"
                      onClick={() => setCreateDocFilter("data")}
                      className={`px-2.5 py-1 rounded-lg transition-colors cursor-pointer ${
                        createDocFilter === "data" ? "bg-[#1E1E22] text-white font-medium" : "text-muted hover:text-fg"
                      }`}
                    >
                      Data
                    </button>
                  </div>
                </div>

                {/* Document Selection Checklist */}
                <div className="max-h-64 overflow-y-auto space-y-2 pr-1">
                  {allWorkspaceSources.length === 0 ? (
                    <div className="py-8 text-center text-xs text-muted space-y-1 border border-dashed border-graphite rounded-xl">
                      <p>No documents uploaded yet in workspace.</p>
                      <span className="text-[11px] text-muted font-mono">
                        You can create the space now and upload documents later.
                      </span>
                    </div>
                  ) : filteredCreateSources.length === 0 ? (
                    <div className="py-8 text-center text-xs text-muted">
                      No documents match "{createDocSearch}".
                    </div>
                  ) : (
                    filteredCreateSources.map((src) => {
                      const checked = createSelectedSourceIds.includes(src.id);
                      return (
                        <label
                          key={src.id}
                          className={`flex items-center justify-between p-3 rounded-xl border text-xs cursor-pointer transition-all ${
                            checked
                              ? "bg-[#C8F432]/10 border-[#C8F432]/40 text-fg shadow-[0_0_12px_rgba(200,244,50,0.03)]"
                              : "bg-[#131316] border-graphite text-muted hover:border-muted/50 hover:bg-[#18181B]"
                          }`}
                        >
                          <div className="flex items-center gap-3 min-w-0 pr-2">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={(e) => {
                                if (e.target.checked) {
                                  setCreateSelectedSourceIds([...createSelectedSourceIds, src.id]);
                                } else {
                                  setCreateSelectedSourceIds(createSelectedSourceIds.filter((id) => id !== src.id));
                                }
                              }}
                              className="rounded border-graphite text-[#C8F432] focus:ring-0 focus:ring-offset-0 bg-[#0E0E10] cursor-pointer"
                            />
                            <div className="shrink-0 p-1 rounded bg-[#0E0E10] border border-graphite">
                              {getSourceIcon(src.name, src.source_type)}
                            </div>
                            <span className={`font-medium truncate ${checked ? "text-fg" : "text-muted"}`}>
                              {src.name}
                            </span>
                          </div>

                          <div className="flex items-center gap-2 shrink-0">
                            <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-[#0E0E10] border border-graphite text-muted">
                              {src.source_type}
                            </span>
                          </div>
                        </label>
                      );
                    })
                  )}
                </div>
              </div>
            </div>

            {/* Right Column: Live Space Preview (4 Cols) */}
            <div className="lg:col-span-4 space-y-5 lg:sticky lg:top-6">
              <div className="p-5 rounded-2xl bg-gradient-to-b from-[#131316] to-[#0A0A0C] border border-graphite shadow-card space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-mono uppercase tracking-wider text-muted">
                    Live Space Preview
                  </span>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#C8F432]/10 border border-[#C8F432]/30 text-[#C8F432]">
                    Draft
                  </span>
                </div>

                <div className="flex items-center gap-3 pt-2">
                  <div className="w-10 h-10 rounded-xl bg-[#C8F432]/10 border border-[#C8F432]/30 flex items-center justify-center text-[#C8F432]">
                    <SelectedIconComponent className="w-5 h-5" />
                  </div>
                  <div className="min-w-0">
                    <h3 className="font-heading font-bold text-base text-fg truncate">
                      {createName.trim() || "Untitled Space"}
                    </h3>
                    <span className="text-[11px] font-mono text-muted">
                      /{createSlug || "space-slug"}
                    </span>
                  </div>
                </div>

                <p className="text-xs text-muted line-clamp-3 leading-relaxed">
                  {createDescription.trim() || "No description provided yet."}
                </p>

                <div className="pt-3 border-t border-graphite/60 grid grid-cols-2 gap-2 text-center text-xs">
                  <div className="p-2 rounded-xl bg-carbon border border-graphite">
                    <span className="text-[10px] font-mono text-muted block">Attached Files</span>
                    <span className="font-heading font-bold text-fg text-sm mt-0.5 block">
                      {createSelectedSourceIds.length}
                    </span>
                  </div>
                  <div className="p-2 rounded-xl bg-carbon border border-graphite">
                    <span className="text-[10px] font-mono text-muted block">Scope</span>
                    <span className="font-heading font-bold text-emerald text-sm mt-0.5 block">
                      Dedicated
                    </span>
                  </div>
                </div>

                <div className="p-3 rounded-xl bg-[#131316] border border-graphite/60 text-[11px] text-muted space-y-1">
                  <span className="text-fg font-medium flex items-center gap-1.5">
                    <Sparkles className="w-3.5 h-3.5 text-[#C8F432]" /> How Spaces Work
                  </span>
                  <p>
                    When you create an AI Assistant, you can bind it to this space. It will answer queries using only these documents.
                  </p>
                </div>
              </div>

              {/* Action Buttons */}
              <div className="flex flex-col gap-2.5">
                <button
                  type="submit"
                  disabled={savingCreate || !createName.trim()}
                  className="w-full py-2.5 bg-[#C8F432] text-black font-semibold rounded-xl text-xs hover:bg-[#b5e025] flex items-center justify-center gap-2 transition-all shadow-[0_0_20px_rgba(200,244,50,0.2)] disabled:opacity-50 cursor-pointer"
                >
                  {savingCreate ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Creating Space...</span>
                    </>
                  ) : (
                    <>
                      <Plus className="w-4 h-4" />
                      <span>
                        Create Space {createSelectedSourceIds.length > 0 ? `(${createSelectedSourceIds.length} files)` : ""}
                      </span>
                    </>
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => setIsCreatingSpace(false)}
                  className="w-full py-2 bg-carbon border border-graphite rounded-xl text-xs text-muted hover:text-fg transition-colors cursor-pointer text-center"
                >
                  Cancel & Return to Spaces
                </button>
              </div>
            </div>
          </div>
        </form>
      </div>
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // VIEW 2: DEDICATED SPACE PAGE (When a space is clicked)
  // ═══════════════════════════════════════════════════════════════════════════
  if (selectedSpaceId && selectedSpaceData) {
    const space = selectedSpaceData;

    return (
      <div className="max-w-6xl mx-auto space-y-6">
        {/* Toast */}
        {toast && (
          <div
            className={`fixed top-4 right-4 z-50 px-4 py-3 rounded-xl border shadow-xl flex items-center gap-3 text-xs ${
              toast.type === "success"
                ? "bg-[#131316] border-emerald/40 text-emerald"
                : "bg-[#131316] border-crimson/40 text-crimson"
            }`}
          >
            {toast.type === "success" ? <CheckCircle2 className="w-4 h-4" /> : <AlertCircle className="w-4 h-4" />}
            <span className="text-fg font-medium">{toast.message}</span>
          </div>
        )}

        {/* Breadcrumb Navigation */}
        <div className="flex items-center justify-between">
          <button
            onClick={() => setSelectedSpaceId(null)}
            className="inline-flex items-center gap-2 text-xs font-medium text-muted hover:text-fg transition-colors group cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5 group-hover:-translate-x-0.5 transition-transform" />
            <span>Knowledge Spaces</span>
            <span className="text-graphite">/</span>
            <span className="text-fg font-semibold">{space.name}</span>
          </button>

          <div className="flex items-center gap-2">
            <button
              onClick={() => openManageDocumentsModal(space)}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#C8F432] text-black font-semibold text-xs hover:bg-[#b5e025] transition-all shadow-[0_0_20px_rgba(200,244,50,0.15)] cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              Manage Documents
            </button>

            <button
              onClick={() => {
                setEditName(space.name);
                setEditDescription(space.description || "");
                setEditModalOpen(true);
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-carbon border border-graphite text-xs text-muted hover:text-fg transition-colors cursor-pointer"
              title="Edit Space"
            >
              <Edit3 className="w-3.5 h-3.5" />
              Edit
            </button>

            <button
              onClick={() => setDeleteModalTarget(space)}
              className="p-1.5 rounded-xl bg-carbon border border-graphite text-muted hover:text-crimson hover:border-crimson/40 transition-colors cursor-pointer"
              title="Delete Space"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Space Hero Banner with Stats */}
        <div className="p-6 rounded-2xl bg-gradient-to-b from-[#131316] to-[#0A0A0C] border border-graphite shadow-card relative overflow-hidden">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 relative z-10">
            <div className="space-y-2 max-w-2xl">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-[#C8F432]/10 border border-[#C8F432]/30 flex items-center justify-center text-[#C8F432]">
                  <FolderOpen className="w-5 h-5" />
                </div>
                <div>
                  <h1 className="text-2xl font-heading font-bold text-fg tracking-tight">
                    {space.name}
                  </h1>
                  <span className="text-[11px] font-mono text-muted">
                    Slug: <code className="text-[#C8F432]">/{space.slug}</code> &bull; Created {space.created_at ? new Date(space.created_at).toLocaleDateString() : "Recently"}
                  </span>
                </div>
              </div>
              <p className="text-xs text-muted leading-relaxed pl-1">
                {space.description || "Dedicated knowledge partition for your AI assistants."}
              </p>
            </div>

            {/* Quick Metrics Strip */}
            <div className="grid grid-cols-3 gap-3 p-3 rounded-xl bg-carbon/80 border border-graphite self-start md:self-auto min-w-[280px]">
              <div className="flex flex-col px-2">
                <span className="text-[10px] font-mono uppercase tracking-wider text-muted">Files</span>
                <span className="text-lg font-heading font-bold text-fg mt-0.5">
                  {space.sources?.length || 0}
                </span>
              </div>
              <div className="flex flex-col px-2 border-x border-graphite">
                <span className="text-[10px] font-mono uppercase tracking-wider text-muted">Vectors</span>
                <span className="text-lg font-heading font-bold text-emerald mt-0.5">
                  {space.total_chunks || 0}
                </span>
              </div>
              <div className="flex flex-col px-2">
                <span className="text-[10px] font-mono uppercase tracking-wider text-muted">Assistants</span>
                <span className="text-lg font-heading font-bold text-electric mt-0.5">
                  {space.assistants_count || 0}
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Attached Documents Section */}
        <div className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-heading font-semibold text-fg">
                Documents in this Space
              </h2>
              <p className="text-xs text-muted">
                Assistants connected to this space will exclusively retrieve answers from these files.
              </p>
            </div>

            {/* Search & Category Filter Pills */}
            <div className="flex items-center gap-2">
              <div className="relative">
                <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
                <input
                  type="text"
                  placeholder="Search files in space..."
                  value={spaceDocSearch}
                  onChange={(e) => setSpaceDocSearch(e.target.value)}
                  className="pl-8 pr-3 py-1.5 rounded-xl bg-carbon border border-graphite text-xs text-fg placeholder:text-muted focus:outline-none focus:border-[#C8F432]/50 w-44 sm:w-56"
                />
              </div>

              <div className="flex items-center bg-carbon border border-graphite rounded-xl p-0.5 text-xs">
                <button
                  onClick={() => setSpaceDocFilter("all")}
                  className={`px-2.5 py-1 rounded-lg transition-colors cursor-pointer ${
                    spaceDocFilter === "all" ? "bg-[#1E1E22] text-white font-medium" : "text-muted hover:text-fg"
                  }`}
                >
                  All
                </button>
                <button
                  onClick={() => setSpaceDocFilter("doc")}
                  className={`px-2.5 py-1 rounded-lg transition-colors cursor-pointer ${
                    spaceDocFilter === "doc" ? "bg-[#1E1E22] text-white font-medium" : "text-muted hover:text-fg"
                  }`}
                >
                  Docs
                </button>
                <button
                  onClick={() => setSpaceDocFilter("data")}
                  className={`px-2.5 py-1 rounded-lg transition-colors cursor-pointer ${
                    spaceDocFilter === "data" ? "bg-[#1E1E22] text-white font-medium" : "text-muted hover:text-fg"
                  }`}
                >
                  Data
                </button>
                <button
                  onClick={() => setSpaceDocFilter("web")}
                  className={`px-2.5 py-1 rounded-lg transition-colors cursor-pointer ${
                    spaceDocFilter === "web" ? "bg-[#1E1E22] text-white font-medium" : "text-muted hover:text-fg"
                  }`}
                >
                  Web
                </button>
              </div>
            </div>
          </div>

          {/* Documents Table / Grid */}
          {!space.sources || space.sources.length === 0 ? (
            <div className="p-12 text-center rounded-2xl bg-carbon border border-dashed border-graphite space-y-4">
              <div className="w-12 h-12 rounded-2xl bg-[#131316] border border-graphite mx-auto flex items-center justify-center text-muted">
                <FileText className="w-6 h-6 text-muted" />
              </div>
              <div className="space-y-1">
                <h3 className="text-sm font-heading font-semibold text-fg">
                  No documents in this space yet
                </h3>
                <p className="text-xs text-muted max-w-sm mx-auto">
                  Attach files from your workspace or upload new documents for this space.
                </p>
              </div>
              <button
                onClick={() => openManageDocumentsModal(space)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#C8F432] text-black font-semibold text-xs hover:bg-[#b5e025] transition-all cursor-pointer shadow-[0_0_15px_rgba(200,244,50,0.15)]"
              >
                <Plus className="w-4 h-4" />
                Select Documents to Attach
              </button>
            </div>
          ) : filteredSpaceSources.length === 0 ? (
            <div className="p-8 text-center rounded-2xl bg-carbon border border-graphite text-xs text-muted">
              No documents matched your filter.
            </div>
          ) : (
            <div className="rounded-2xl border border-graphite bg-carbon overflow-hidden divide-y divide-graphite shadow-sm">
              <div className="grid grid-cols-12 px-4 py-2.5 bg-[#0E0E10] text-[11px] font-mono uppercase tracking-wider text-muted">
                <div className="col-span-6 sm:col-span-5">Document Name</div>
                <div className="col-span-3 sm:col-span-2">Format</div>
                <div className="col-span-3 sm:col-span-3">Index Status</div>
                <div className="hidden sm:block sm:col-span-2 text-right">Actions</div>
              </div>

              {filteredSpaceSources.map((src) => (
                <div
                  key={src.id}
                  className="grid grid-cols-12 px-4 py-3 items-center hover:bg-[#131316]/60 transition-colors text-xs"
                >
                  <div className="col-span-6 sm:col-span-5 flex items-center gap-2.5 min-w-0 pr-2">
                    <div className="p-1.5 rounded-lg bg-[#18181B] border border-graphite shrink-0">
                      {getSourceIcon(src.name, src.source_type)}
                    </div>
                    <span className="font-medium text-fg truncate" title={src.name}>
                      {src.name}
                    </span>
                  </div>

                  <div className="col-span-3 sm:col-span-2">
                    <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-slate border border-graphite text-muted">
                      {src.source_type}
                    </span>
                  </div>

                  <div className="col-span-3 sm:col-span-3 flex items-center gap-1.5">
                    {src.chunks_count && src.chunks_count > 0 ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald/10 border border-emerald/30 text-emerald text-[11px] font-mono">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald" />
                        {src.chunks_count} chunks
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber/10 border border-amber/30 text-amber text-[11px] font-mono">
                        <span className="w-1.5 h-1.5 rounded-full bg-amber animate-pulse" />
                        Pending Index
                      </span>
                    )}
                  </div>

                  <div className="col-span-12 sm:col-span-2 flex items-center justify-end gap-2 mt-2 sm:mt-0 pt-2 sm:pt-0 border-t sm:border-t-0 border-graphite/40">
                    <Link
                      href={`/sources/${src.id}`}
                      className="text-xs text-muted hover:text-fg p-1 rounded hover:bg-slate transition-colors"
                      title="Inspect Source Chunks"
                    >
                      <ExternalLink className="w-3.5 h-3.5" />
                    </Link>
                    <button
                      onClick={() => handleRemoveSource(src.id, src.name)}
                      className="text-xs text-muted hover:text-crimson p-1 rounded hover:bg-slate transition-colors cursor-pointer"
                      title="Remove from Space"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Modals */}
        {renderManageDocsModal()}
        {renderEditModal()}
        {renderDeleteModal()}
      </div>
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // VIEW 3: KNOWLEDGE SPACES DIRECTORY (Overview)
  // ═══════════════════════════════════════════════════════════════════════════
  return (
    <div className="max-w-6xl mx-auto space-y-6">
      {/* Toast Notification */}
      {toast && (
        <div
          className={`fixed top-4 right-4 z-50 px-4 py-3 rounded-xl border shadow-xl flex items-center gap-3 text-xs ${
            toast.type === "success"
              ? "bg-[#131316] border-emerald/40 text-emerald"
              : "bg-[#131316] border-crimson/40 text-crimson"
          }`}
        >
          {toast.type === "success" ? <CheckCircle2 className="w-4 h-4" /> : <AlertCircle className="w-4 h-4" />}
          <span className="text-fg font-medium">{toast.message}</span>
        </div>
      )}

      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-heading font-bold text-fg tracking-tight">
            Knowledge Spaces
          </h1>
          <p className="text-xs text-muted mt-1">
            Organize documents into dedicated topic folders. Assistants search exclusively within their assigned spaces.
          </p>
        </div>

        <button
          onClick={handleOpenCreatePage}
          className="inline-flex items-center gap-1.5 px-4 py-2 bg-[#C8F432] text-black font-semibold rounded-xl text-xs hover:bg-[#b5e025] transition-all shadow-[0_0_20px_rgba(200,244,50,0.15)] self-start sm:self-auto cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          Create Space
        </button>
      </div>

      {/* Directory Search & Summary Bar */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
        <div className="relative w-full sm:w-72">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input
            type="text"
            placeholder="Search spaces by name or slug..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-2 bg-carbon border border-graphite rounded-xl text-xs text-fg placeholder:text-muted focus:outline-none focus:border-[#C8F432]/50"
          />
        </div>

        <div className="text-xs text-muted font-mono self-end sm:self-auto">
          {spaces.length} Space{spaces.length !== 1 ? "s" : ""} registered
        </div>
      </div>

      {/* Main Content Area */}
      {loading ? (
        <div className="p-16 text-center text-[#C8F432] flex flex-col items-center justify-center space-y-3">
          <Loader2 className="w-7 h-7 animate-spin" />
          <span className="text-xs font-mono text-muted">Loading spaces...</span>
        </div>
      ) : spaces.length === 0 ? (
        <div className="p-16 text-center rounded-2xl bg-carbon border border-dashed border-graphite space-y-4">
          <div className="w-14 h-14 rounded-2xl bg-[#131316] border border-graphite mx-auto flex items-center justify-center text-muted">
            <Layers className="w-7 h-7" />
          </div>
          <div className="space-y-1">
            <h3 className="text-base font-heading font-semibold text-fg">
              No Knowledge Spaces Created
            </h3>
            <p className="text-xs text-muted max-w-sm mx-auto">
              Spaces act as partitions for your files. Create your first space to group related documents together.
            </p>
          </div>
          <button
            onClick={handleOpenCreatePage}
            className="inline-flex items-center gap-1.5 px-4 py-2 bg-[#C8F432] text-black font-semibold rounded-xl text-xs hover:bg-[#b5e025] transition-all cursor-pointer shadow-[0_0_15px_rgba(200,244,50,0.15)]"
          >
            <Plus className="w-4 h-4" />
            Create Your First Space
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredSpaces.map((sp) => (
            <div
              key={sp.id}
              onClick={() => setSelectedSpaceId(sp.id)}
              className="p-5 rounded-2xl bg-carbon border border-graphite hover:border-[#C8F432]/40 hover:shadow-[0_4px_25px_rgba(200,244,50,0.06)] transition-all cursor-pointer flex flex-col justify-between group relative overflow-hidden"
            >
              <div>
                <div className="flex items-start justify-between gap-3 mb-2">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-lg bg-[#131316] border border-graphite group-hover:border-[#C8F432]/40 flex items-center justify-center text-[#C8F432] transition-colors">
                      <Folder className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-sm font-heading font-semibold text-fg group-hover:text-white transition-colors">
                        {sp.name}
                      </h3>
                      <span className="text-[10px] font-mono text-muted">
                        /{sp.slug}
                      </span>
                    </div>
                  </div>

                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#131316] border border-graphite text-muted">
                    {sp.sources_count || 0} file{(sp.sources_count || 0) !== 1 ? "s" : ""}
                  </span>
                </div>

                <p className="text-xs text-muted line-clamp-2 mt-2 leading-relaxed">
                  {sp.description || "No description provided."}
                </p>
              </div>

              <div className="mt-5 pt-3.5 border-t border-graphite flex items-center justify-between text-xs">
                <span className="text-[11px] text-muted flex items-center gap-1 font-mono">
                  <Bot className="w-3.5 h-3.5 text-muted" />
                  {sp.assistants_count || 0} Assistant{(sp.assistants_count || 0) !== 1 ? "s" : ""}
                </span>

                <span className="text-xs font-semibold text-[#C8F432] group-hover:translate-x-0.5 transition-transform flex items-center gap-1">
                  Open Space &rarr;
                </span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Modals */}
      {renderManageDocsModal()}
      {renderDeleteModal()}
    </div>
  );

  // ═══════════════════════════════════════════════════════════════════════════
  // MODAL: MANAGE / ATTACH DOCUMENTS (WITH PRE-SELECTION & SEARCH)
  // ═══════════════════════════════════════════════════════════════════════════
  function renderManageDocsModal() {
    if (!manageDocsOpen) return null;
    const targetSpace = selectedSpaceData || spaces.find((s) => s.id === selectedSpaceId);

    return (
      <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
        <motion.div
          initial={{ opacity: 0, scale: 0.97 }}
          animate={{ opacity: 1, scale: 1 }}
          className="bg-[#0E0E10] border border-graphite rounded-2xl w-full max-w-2xl max-h-[85vh] flex flex-col shadow-2xl overflow-hidden"
        >
          {/* Modal Header */}
          <div className="p-5 border-b border-graphite flex items-center justify-between">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-heading font-semibold text-fg">
                  Manage Documents &bull; {targetSpace?.name || "Space"}
                </h3>
                <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-[#C8F432]/10 border border-[#C8F432]/30 text-[#C8F432]">
                  {selectedSourceIds.length} Selected
                </span>
              </div>
              <p className="text-[11px] text-muted mt-0.5">
                Select documents to include in this space. Previously attached files are pre-selected.
              </p>
            </div>

            <button
              onClick={() => setManageDocsOpen(false)}
              className="text-muted hover:text-fg p-1.5 rounded-lg transition-colors cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* Search & Filter Bar */}
          <div className="p-4 border-b border-graphite/60 bg-[#131316]/50 flex flex-col sm:flex-row items-center justify-between gap-3">
            <div className="relative w-full sm:w-64">
              <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
              <input
                type="text"
                placeholder="Search workspace files..."
                value={modalSearchQuery}
                onChange={(e) => setModalSearchQuery(e.target.value)}
                className="w-full pl-9 pr-3 py-1.5 bg-[#131316] border border-graphite rounded-xl text-xs text-fg placeholder:text-muted focus:outline-none focus:border-[#C8F432]/50"
              />
            </div>

            {/* Quick Filter & Bulk Actions */}
            <div className="flex items-center justify-between sm:justify-end w-full sm:w-auto gap-2">
              <div className="flex items-center bg-[#131316] border border-graphite rounded-xl p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setModalCategoryFilter("all")}
                  className={`px-2 py-1 rounded-lg transition-colors cursor-pointer ${
                    modalCategoryFilter === "all" ? "bg-[#1E1E22] text-white font-medium" : "text-muted hover:text-fg"
                  }`}
                >
                  All
                </button>
                <button
                  type="button"
                  onClick={() => setModalCategoryFilter("doc")}
                  className={`px-2 py-1 rounded-lg transition-colors cursor-pointer ${
                    modalCategoryFilter === "doc" ? "bg-[#1E1E22] text-white font-medium" : "text-muted hover:text-fg"
                  }`}
                >
                  Docs
                </button>
                <button
                  type="button"
                  onClick={() => setModalCategoryFilter("data")}
                  className={`px-2 py-1 rounded-lg transition-colors cursor-pointer ${
                    modalCategoryFilter === "data" ? "bg-[#1E1E22] text-white font-medium" : "text-muted hover:text-fg"
                  }`}
                >
                  Data
                </button>
              </div>

              <div className="flex items-center gap-1.5 text-xs">
                <button
                  type="button"
                  onClick={() => {
                    const filteredIds = filteredModalSources.map((s) => s.id);
                    const combined = Array.from(new Set([...selectedSourceIds, ...filteredIds]));
                    setSelectedSourceIds(combined);
                  }}
                  className="px-2.5 py-1 rounded-lg bg-slate border border-graphite text-muted hover:text-fg text-[11px] font-mono cursor-pointer"
                >
                  Select All
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const currentFilteredIds = new Set(filteredModalSources.map((s) => s.id));
                    setSelectedSourceIds(selectedSourceIds.filter((id) => !currentFilteredIds.has(id)));
                  }}
                  className="px-2.5 py-1 rounded-lg bg-slate border border-graphite text-muted hover:text-fg text-[11px] font-mono cursor-pointer"
                >
                  Clear
                </button>
              </div>
            </div>
          </div>

          {/* Document Checklist Area */}
          <div className="flex-1 overflow-y-auto p-4 space-y-2">
            {loadingSources ? (
              <div className="py-16 text-center text-[#C8F432] flex flex-col items-center justify-center space-y-2">
                <Loader2 className="w-6 h-6 animate-spin" />
                <span className="text-xs font-mono text-muted">Loading workspace sources...</span>
              </div>
            ) : allWorkspaceSources.length === 0 ? (
              <div className="py-12 text-center text-xs text-muted space-y-2">
                <p>No documents found in workspace.</p>
                <Link href="/sources" className="text-[#C8F432] hover:underline font-medium">
                  Go to Files & Documents to upload files &rarr;
                </Link>
              </div>
            ) : filteredModalSources.length === 0 ? (
              <div className="py-12 text-center text-xs text-muted">
                No documents match your search query.
              </div>
            ) : (
              filteredModalSources.map((src) => {
                const checked = selectedSourceIds.includes(src.id);
                return (
                  <label
                    key={src.id}
                    className={`flex items-center justify-between p-3 rounded-xl border text-xs cursor-pointer transition-all ${
                      checked
                        ? "bg-[#C8F432]/10 border-[#C8F432]/40 text-fg shadow-[0_0_15px_rgba(200,244,50,0.04)]"
                        : "bg-[#131316] border-graphite text-muted hover:border-muted/50 hover:bg-[#18181B]"
                    }`}
                  >
                    <div className="flex items-center gap-3 min-w-0 pr-2">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(e) => {
                          if (e.target.checked) {
                            setSelectedSourceIds([...selectedSourceIds, src.id]);
                          } else {
                            setSelectedSourceIds(selectedSourceIds.filter((id) => id !== src.id));
                          }
                        }}
                        className="rounded border-graphite text-[#C8F432] focus:ring-0 focus:ring-offset-0 bg-[#0E0E10] cursor-pointer"
                      />
                      <div className="shrink-0 p-1 rounded bg-[#0E0E10] border border-graphite">
                        {getSourceIcon(src.name, src.source_type)}
                      </div>
                      <div className="min-w-0">
                        <span className={`font-medium block truncate ${checked ? "text-fg" : "text-muted"}`}>
                          {src.name}
                        </span>
                        <span className="text-[10px] font-mono text-muted">
                          Format: {src.source_type}
                        </span>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      {checked && (
                        <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#C8F432]/20 text-[#C8F432] border border-[#C8F432]/30">
                          In Space
                        </span>
                      )}
                    </div>
                  </label>
                );
              })
            )}
          </div>

          {/* Modal Footer */}
          <div className="p-4 border-t border-graphite bg-[#0A0A0C] flex items-center justify-between">
            <span className="text-xs font-mono text-muted">
              {selectedSourceIds.length} of {allWorkspaceSources.length} files selected
            </span>

            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => setManageDocsOpen(false)}
                className="px-4 py-2 bg-[#131316] border border-graphite rounded-xl text-xs text-muted hover:text-fg transition-colors cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSaveDocumentSelection}
                disabled={savingSources}
                className="px-4 py-2 bg-[#C8F432] text-black font-semibold rounded-xl text-xs hover:bg-[#b5e025] flex items-center gap-1.5 transition-all cursor-pointer shadow-[0_0_15px_rgba(200,244,50,0.15)] disabled:opacity-50"
              >
                {savingSources && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Save Selection ({selectedSourceIds.length})
              </button>
            </div>
          </div>
        </motion.div>
      </div>
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // MODAL: CONFIRM DELETE SPACE
  // ═══════════════════════════════════════════════════════════════════════════
  function renderDeleteModal() {
    if (!deleteModalTarget) return null;

    return (
      <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
        <motion.div
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          className="bg-[#0E0E10] border border-graphite rounded-2xl w-full max-w-sm p-6 space-y-4 shadow-2xl text-center"
        >
          <div className="w-12 h-12 rounded-2xl bg-crimson/10 border border-crimson/30 flex items-center justify-center text-crimson mx-auto">
            <Trash2 className="w-6 h-6" />
          </div>

          <div className="space-y-1">
            <h3 className="text-sm font-heading font-semibold text-fg">
              Delete Knowledge Space?
            </h3>
            <p className="text-xs text-muted leading-relaxed">
              Are you sure you want to delete <span className="text-fg font-medium">"{deleteModalTarget.name}"</span>? Attached documents will remain in your workspace, but assistants bound to this space will lose access.
            </p>
          </div>

          <div className="flex items-center justify-center gap-2.5 pt-2">
            <button
              onClick={() => setDeleteModalTarget(null)}
              className="px-4 py-2 bg-[#131316] border border-graphite rounded-xl text-xs text-muted hover:text-fg transition-colors cursor-pointer"
            >
              Cancel
            </button>
            <button
              onClick={handleConfirmDeleteSpace}
              disabled={deleting}
              className="px-4 py-2 bg-crimson text-white font-semibold rounded-xl text-xs hover:bg-crimson/80 flex items-center gap-1.5 transition-all cursor-pointer disabled:opacity-50"
            >
              {deleting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Delete Space
            </button>
          </div>
        </motion.div>
      </div>
    );
  }

  async function handleSaveEditSpace(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedSpaceId || !editName.trim()) return;
    setSavingEdit(true);
    try {
      const res = await authFetch(`/api/spaces/${selectedSpaceId}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editName.trim(),
          description: editDescription.trim(),
        }),
      });
      if (!res.ok) throw new Error("Failed to update space");
      setEditModalOpen(false);
      await loadSpaceDetails(selectedSpaceId);
      await loadSpaces();
      setToast({ message: "Space updated successfully", type: "success" });
    } catch (err: any) {
      setToast({ message: err.message || "Update failed", type: "error" });
    } finally {
      setSavingEdit(false);
    }
  }

  function renderEditModal() {
    if (!editModalOpen) return null;
    return (
      <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
        <motion.div
          initial={{ opacity: 0, scale: 0.96 }}
          animate={{ opacity: 1, scale: 1 }}
          className="bg-[#0E0E10] border border-graphite rounded-2xl w-full max-w-md p-6 space-y-4 shadow-2xl"
        >
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
              <Edit3 className="w-4 h-4 text-[#C8F432]" /> Edit Knowledge Space
            </h3>
            <button
              onClick={() => setEditModalOpen(false)}
              className="text-muted hover:text-fg p-1 rounded-lg cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          <form onSubmit={handleSaveEditSpace} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-fg mb-1">Space Name</label>
              <input
                type="text"
                required
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                className="w-full px-3 py-2 bg-[#131316] border border-graphite rounded-xl text-xs text-fg focus:outline-none focus:border-[#C8F432]"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-fg mb-1">Description</label>
              <textarea
                rows={3}
                value={editDescription}
                onChange={(e) => setEditDescription(e.target.value)}
                className="w-full px-3 py-2 bg-[#131316] border border-graphite rounded-xl text-xs text-fg focus:outline-none focus:border-[#C8F432]"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditModalOpen(false)}
                className="px-4 py-2 bg-[#131316] border border-graphite rounded-xl text-xs text-muted hover:text-fg cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={savingEdit || !editName.trim()}
                className="px-4 py-2 bg-[#C8F432] text-black font-semibold rounded-xl text-xs hover:bg-[#b5e025] flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
              >
                {savingEdit && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Save Changes
              </button>
            </div>
          </form>
        </motion.div>
      </div>
    );
  }
}

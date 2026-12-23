"use client";

import React, { useState, useEffect, useMemo } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  Bot,
  Plus,
  Copy,
  Check,
  ExternalLink,
  Globe,
  Lock,
  Loader2,
  AlertCircle,
  Search,
  ArrowLeft,
  Trash2,
  Sparkles,
  BookOpen,
  Briefcase,
  Cpu,
  Send,
  MessageSquare,
  Layers,
  Folder,
  Sliders,
  Code2,
  CheckCircle2,
  Settings,
  Shield,
  HelpCircle,
  Edit3,
  X,
} from "lucide-react";
import { authFetch } from "@/lib/auth";
import ChatMarkdownRenderer from "@/components/ChatMarkdownRenderer";
import CitationDrawer, { CitationData } from "@/components/CitationDrawer";

interface AssistantLLMConfig {
  provider: string;
  base_url?: string;
  has_api_key?: boolean;
  api_key_hint?: string;
}

interface AssistantItem {
  id: number;
  name: string;
  slug: string;
  description?: string;
  tone?: "professional" | "friendly" | "concise";
  business_info?: string;
  model: string;
  llm_config?: AssistantLLMConfig;
  retrieval_k?: number;
  min_score?: number;
  starter_prompts?: string[];
  allow_diagrams?: boolean;
  strict_citations?: boolean;
  is_public: boolean;
  allowed_origins?: string[];
  rate_limit_rpm: number;
  spaces: Array<{ id: number; name: string; slug: string }>;
  created_at?: string;
}

function inferProviderFromModelName(model: string): "gemini" | "openai" | "anthropic" | "ollama" {
  const m = (model || "").toLowerCase();
  if (m.startsWith("gpt-") || m.startsWith("o1-") || m.startsWith("o3-") || m.startsWith("o4-")) return "openai";
  if (m.startsWith("claude-")) return "anthropic";
  if (m.startsWith("ollama/")) return "ollama";
  return "gemini";
}

interface SpaceOption {
  id: number;
  name: string;
  slug: string;
  sources_count?: number;
  description?: string;
}

const PERSONA_ICONS = [
  { id: "bot", label: "Default AI", icon: Bot },
  { id: "sparkles", label: "Copilot", icon: Sparkles },
  { id: "book", label: "Researcher", icon: BookOpen },
  { id: "briefcase", label: "Advisor", icon: Briefcase },
  { id: "cpu", label: "Tech Specialist", icon: Cpu },
  { id: "shield", label: "Compliance", icon: Shield },
];

const ASSISTANT_TEMPLATES = [
  {
    id: "study-tutor",
    label: "Study Tutor",
    name: "Study & Exam Tutor",
    tone: "friendly" as const,
    persona: "book",
    description: "Explains concepts clearly with step-by-step examples and diagrams from course notes.",
    business_info: "Break complex concepts into simple bullet points and draw visual flowcharts when helpful.",
    starter_prompts: [
      "Summarize the key topics in this unit",
      "Explain the core architecture with a diagram",
      "List important definitions and exam questions",
    ],
    allow_diagrams: true,
  },
  {
    id: "hr-policy",
    label: "HR / Policy Bot",
    name: "HR & Policy Assistant",
    tone: "professional" as const,
    persona: "shield",
    description: "Answers employee leave, benefits, and compliance questions strictly from policy docs.",
    business_info: "Quote exact eligibility rules, dates, and policy numbers. Never extrapolate uncovered benefits.",
    starter_prompts: [
      "How many days of annual leave are allowed?",
      "What are the reimbursement limits?",
    ],
    allow_diagrams: false,
  },
  {
    id: "data-analyst",
    label: "SQL Data Analyst",
    name: "Structured Data Analyst",
    tone: "concise" as const,
    persona: "cpu",
    description: "Specializes in exact counts, totals, comparisons, and table lookups across CSV/SQL data.",
    business_info: "Keep numerical answers concise and verify totals against exact table rows.",
    starter_prompts: [
      "Summarize the rows and key metrics in my dataset",
      "Compare top categories by count",
    ],
    allow_diagrams: false,
  },
];

export default function AssistantsPage() {
  const [assistants, setAssistants] = useState<AssistantItem[]>([]);
  const [availableSpaces, setAvailableSpaces] = useState<SpaceOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");

  // Navigation / View Modes: Directory | Dedicated Detail Page | Build Page
  const [selectedAssistantId, setSelectedAssistantId] = useState<number | null>(null);
  const [selectedAssistantData, setSelectedAssistantData] = useState<AssistantItem | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [isBuildingAssistant, setIsBuildingAssistant] = useState(false);

  // Form Fields for Dedicated Build Assistant Page
  const [createName, setCreateName] = useState("");
  const [createSlug, setCreateSlug] = useState("");
  const [isCustomSlug, setIsCustomSlug] = useState(false);
  const [createDescription, setCreateDescription] = useState("");
  const [selectedPersonaId, setSelectedPersonaId] = useState("bot");
  const [createTone, setCreateTone] = useState<"professional" | "friendly" | "concise">("professional");
  const [createBusinessInfo, setCreateBusinessInfo] = useState("");
  const [createModel, setCreateModel] = useState("gemini-3.5-flash-lite");
  const [createProvider, setCreateProvider] = useState<"gemini" | "openai" | "anthropic" | "ollama">("gemini");
  const [createLlmApiKey, setCreateLlmApiKey] = useState("");
  const [createLlmBaseUrl, setCreateLlmBaseUrl] = useState("");
  const [createRetrievalK, setCreateRetrievalK] = useState(5);
  const [createMinScore, setCreateMinScore] = useState(0.3);
  const [createIsPublic, setCreateIsPublic] = useState(true);
  const [createAllowDiagrams, setCreateAllowDiagrams] = useState(true);
  const [createStarterPrompts, setCreateStarterPrompts] = useState("");
  const [createAllowedOrigins, setCreateAllowedOrigins] = useState("");
  const [createSelectedSpaceIds, setCreateSelectedSpaceIds] = useState<number[]>([]);
  const [savingBuild, setSavingBuild] = useState(false);
  const [buildError, setBuildError] = useState<string | null>(null);
  const [assistantStats, setAssistantStats] = useState<{ total_queries: number; upvotes: number; downvotes: number; unanswered_count: number } | null>(null);

  // Playground / Live Test Chat State inside Dedicated Detail Page
  const [playgroundQuery, setPlaygroundQuery] = useState("");
  const [playgroundLoading, setPlaygroundLoading] = useState(false);
  const [playgroundMessages, setPlaygroundMessages] = useState<Array<{ role: "user" | "assistant"; content: string; citations?: any[] }>>([]);

  // Copy Key state for hosted link and embed snippets
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  // Delete Assistant Modal state
  const [deleteModalTarget, setDeleteModalTarget] = useState<AssistantItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  // Edit Assistant Modal state & Citation Inspector
  const [activeCitation, setActiveCitation] = useState<CitationData | null>(null);
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [editName, setEditName] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editTone, setEditTone] = useState<"professional" | "friendly" | "concise">("professional");
  const [editBusinessInfo, setEditBusinessInfo] = useState("");
  const [editModel, setEditModel] = useState("gemini-3.5-flash-lite");
  const [editProvider, setEditProvider] = useState<"gemini" | "openai" | "anthropic" | "ollama">("gemini");
  const [editLlmApiKey, setEditLlmApiKey] = useState("");
  const [editLlmBaseUrl, setEditLlmBaseUrl] = useState("");
  const [editHasApiKey, setEditHasApiKey] = useState(false);
  const [editApiKeyHint, setEditApiKeyHint] = useState("");
  const [editIsPublic, setEditIsPublic] = useState(true);
  const [editAllowDiagrams, setEditAllowDiagrams] = useState(true);
  const [editStarterPrompts, setEditStarterPrompts] = useState("");
  const [editSpaceIds, setEditSpaceIds] = useState<number[]>([]);
  const [savingEdit, setSavingEdit] = useState(false);

  // Toast Notification state
  const [toast, setToast] = useState<{ message: string; type: "success" | "error" } | null>(null);

  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => setToast(null), 4000);
      return () => clearTimeout(timer);
    }
  }, [toast]);

  // Load Assistants & Knowledge Spaces
  const loadData = async () => {
    try {
      setLoading(true);
      const [asstRes, spRes] = await Promise.all([
        authFetch("/api/assistants"),
        authFetch("/api/spaces"),
      ]);
      if (asstRes.ok) {
        const asstData = await asstRes.json();
        setAssistants(Array.isArray(asstData) ? asstData : []);
      }
      if (spRes.ok) {
        const spData = await spRes.json();
        setAvailableSpaces(Array.isArray(spData) ? spData : []);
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

  // Load Assistant Detail when an assistant is selected
  const loadAssistantDetails = async (assistantId: number) => {
    try {
      setLoadingDetail(true);
      const [res, statsRes] = await Promise.all([
        authFetch(`/api/assistants/${assistantId}`),
        authFetch(`/api/assistants/${assistantId}/stats`),
      ]);
      if (statsRes.ok) {
        setAssistantStats(await statsRes.json());
      } else {
        setAssistantStats(null);
      }
      if (res.ok) {
        const data = await res.json();
        setSelectedAssistantData(data);
        // Reset playground messages with an initial greeting
        setPlaygroundMessages([
          {
            role: "assistant",
            content: `Hello! I am ${data.name}. Ask me any question grounded in my bound knowledge spaces.`,
          },
        ]);
      }
    } catch {
      // ignore
    } finally {
      setLoadingDetail(false);
    }
  };

  useEffect(() => {
    if (selectedAssistantId) {
      loadAssistantDetails(selectedAssistantId);
    } else {
      setSelectedAssistantData(null);
    }
  }, [selectedAssistantId]);

  // Handle Slug Generation in Build Form
  const handleCreateNameChange = (val: string) => {
    setCreateName(val);
    if (!isCustomSlug) {
      setCreateSlug(val.toLowerCase().replace(/[^a-z0-9]/g, "-").replace(/-+/g, "-").replace(/^-|-$/g, ""));
    }
  };

  // Reset Build Form
  const resetBuildForm = () => {
    setCreateName("");
    setCreateSlug("");
    setIsCustomSlug(false);
    setCreateDescription("");
    setSelectedPersonaId("bot");
    setCreateTone("professional");
    setCreateBusinessInfo("");
    setCreateModel("gemini-3.5-flash-lite");
    setCreateProvider("gemini");
    setCreateLlmApiKey("");
    setCreateLlmBaseUrl("");
    setCreateRetrievalK(5);
    setCreateMinScore(0.3);
    setCreateIsPublic(true);
    setCreateAllowDiagrams(true);
    setCreateStarterPrompts("");
    setCreateAllowedOrigins("");
    setCreateSelectedSpaceIds(availableSpaces.length > 0 ? [availableSpaces[0].id] : []);
    setBuildError(null);
  };

  // Open Build Page
  const handleOpenBuildPage = () => {
    resetBuildForm();
    setIsBuildingAssistant(true);
    setSelectedAssistantId(null);
  };

  // Deploy Assistant Handler
  const handleDeploySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!createName.trim()) return;
    setBuildError(null);
    setSavingBuild(true);

    const finalSlug = (createSlug.trim() || createName.toLowerCase().replace(/[^a-z0-9]/g, "-")).replace(/-+/g, "-").replace(/^-|-$/g, "");
    const originsArray = createAllowedOrigins
      .split(",")
      .map((o) => o.trim())
      .filter(Boolean);

    try {
      const res = await authFetch("/api/assistants", {
        method: "POST",
        body: JSON.stringify({
          name: createName.trim(),
          slug: finalSlug,
          description: createDescription.trim(),
          tone: createTone,
          business_info: createBusinessInfo.trim(),
          model: createModel,
          llm_config: {
            provider: createProvider,
            api_key: createLlmApiKey.trim() || undefined,
            base_url: createLlmBaseUrl.trim() || undefined,
          },
          retrieval_k: createRetrievalK,
          min_score: createMinScore,
          strategy: "hybrid",
          answer_type: "grounded",
          is_public: createIsPublic,
          allow_diagrams: createAllowDiagrams,
          starter_prompts: createStarterPrompts
            .split("\n")
            .map((p) => p.trim())
            .filter(Boolean)
            .slice(0, 6),
          allowed_origins: originsArray,
          space_ids: createSelectedSpaceIds,
        }),
      });

      if (!res.ok) {
        let msg = "Failed to deploy assistant";
        try {
          const data = await res.json();
          msg = data.detail || msg;
        } catch {
          msg = `Server returned ${res.status}`;
        }
        setBuildError(msg);
        setSavingBuild(false);
        return;
      }

      const deployed = await res.json();
      await loadData();
      setIsBuildingAssistant(false);
      setSelectedAssistantId(deployed.id);
      setToast({
        message: `Assistant "${deployed.name}" deployed successfully!`,
        type: "success",
      });
    } catch (err: any) {
      setBuildError(err?.message || "Network error deploying assistant");
    } finally {
      setSavingBuild(false);
    }
  };

  // Delete Assistant Handler
  const handleConfirmDelete = async () => {
    if (!deleteModalTarget) return;
    setDeleting(true);
    try {
      const res = await authFetch(`/api/assistants/${deleteModalTarget.id}`, {
        method: "DELETE",
      });
      if (res.ok) {
        setDeleteModalTarget(null);
        if (selectedAssistantId === deleteModalTarget.id) {
          setSelectedAssistantId(null);
        }
        await loadData();
        setToast({ message: `Deleted assistant "${deleteModalTarget.name}"`, type: "success" });
      } else {
        throw new Error("Failed to delete assistant");
      }
    } catch (err: any) {
      setToast({ message: err.message || "Could not delete assistant", type: "error" });
    } finally {
      setDeleting(false);
    }
  };

  // Copy helper
  const copyText = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(id);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  // Test Chat Query in Dedicated Page
  const handleSendPlaygroundMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!playgroundQuery.trim() || !selectedAssistantData) return;

    const userText = playgroundQuery.trim();
    setPlaygroundQuery("");
    setPlaygroundMessages((prev) => [...prev, { role: "user", content: userText }]);
    setPlaygroundLoading(true);

    try {
      const res = await authFetch(`/api/v1/hosted/${selectedAssistantData.slug}/chat`, {
        method: "POST",
        body: JSON.stringify({
          message: userText,
          history: playgroundMessages.slice(-6).map((m) => ({ role: m.role, content: m.content })),
        }),
      });

      if (!res.ok) {
        if (res.status === 404) {
          setPlaygroundMessages((prev) => [
            ...prev,
            {
              role: "assistant",
              content: "This assistant is currently set to Private. Turn on 'Public Hosted Page' in settings to chat.",
            },
          ]);
        } else {
          setPlaygroundMessages((prev) => [
            ...prev,
            {
              role: "assistant",
              content: "An error occurred retrieving evidence from bound spaces. Please try again.",
            },
          ]);
        }
        return;
      }

      const data = await res.json();
      setPlaygroundMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.answer || "No grounded answer could be generated from available evidence.",
          citations: data.citations || [],
        },
      ]);
    } catch {
      setPlaygroundMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Network error connecting to the chat endpoint.",
        },
      ]);
    } finally {
      setPlaygroundLoading(false);
    }
  };

  // Filtered assistants in directory
  const filteredAssistants = useMemo(() => {
    if (!searchQuery.trim()) return assistants;
    const q = searchQuery.toLowerCase();
    return assistants.filter(
      (a) => a.name.toLowerCase().includes(q) || a.slug.toLowerCase().includes(q) || (a.description && a.description.toLowerCase().includes(q))
    );
  }, [assistants, searchQuery]);

  // ═══════════════════════════════════════════════════════════════════════════
  // VIEW 1: DEDICATED BUILD ASSISTANT PAGE (REPLACING THE OLD CRAMPED MODAL)
  // ═══════════════════════════════════════════════════════════════════════════
  if (isBuildingAssistant) {
    const SelectedPersonaComp = PERSONA_ICONS.find((p) => p.id === selectedPersonaId)?.icon || Bot;

    return (
      <div className="max-w-5xl mx-auto space-y-6">
        {/* Navigation Breadcrumb */}
        <div className="flex items-center justify-between">
          <button
            type="button"
            onClick={() => setIsBuildingAssistant(false)}
            className="inline-flex items-center gap-2 text-xs font-medium text-muted hover:text-fg transition-colors group cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5 group-hover:-translate-x-0.5 transition-transform" />
            <span>Grounded Assistants</span>
            <span className="text-graphite">/</span>
            <span className="text-fg font-semibold">Build New Assistant</span>
          </button>

          <button
            type="button"
            onClick={() => setIsBuildingAssistant(false)}
            className="text-xs text-muted hover:text-fg font-medium"
          >
            Cancel
          </button>
        </div>

        {/* Page Header */}
        <div className="border-b border-graphite pb-5 space-y-3">
          <div>
            <h1 className="text-2xl font-heading font-bold text-fg tracking-tight">
              Build Grounded Assistant
            </h1>
            <p className="text-xs text-muted mt-1.5 max-w-2xl leading-relaxed">
              Configure an AI agent strictly grounded in your Knowledge Spaces. Use it inside Workspace Chat or share it publicly.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <span className="text-[11px] text-muted font-mono">Quick Templates:</span>
            {ASSISTANT_TEMPLATES.map((tpl) => (
              <button
                key={tpl.id}
                type="button"
                onClick={() => {
                  handleCreateNameChange(tpl.name);
                  setSelectedPersonaId(tpl.persona);
                  setCreateTone(tpl.tone);
                  setCreateDescription(tpl.description);
                  setCreateBusinessInfo(tpl.business_info);
                  setCreateAllowDiagrams(tpl.allow_diagrams);
                  setCreateStarterPrompts(tpl.starter_prompts.join("\n"));
                }}
                className="px-2.5 py-1 rounded-lg bg-slate border border-graphite hover:border-primary/50 text-xs text-fg transition-colors cursor-pointer"
              >
                {tpl.label}
              </button>
            ))}
          </div>
        </div>

        {buildError && (
          <div className="p-4 rounded-xl bg-crimson/10 border border-crimson/30 flex items-start gap-3 text-xs text-crimson">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{buildError}</span>
          </div>
        )}

        <form onSubmit={handleDeploySubmit} className="space-y-8">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Left Column: Form Details (8 Cols) */}
            <div className="lg:col-span-8 space-y-6">
              {/* Section 1: Assistant Identity & Persona */}
              <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-5 shadow-card">
                <div className="flex items-center gap-2.5 pb-3 border-b border-graphite/60">
                  <div className="w-7 h-7 rounded-lg bg-primary/10 border border-primary/30 flex items-center justify-center text-primary">
                    <SelectedPersonaComp className="w-4 h-4" />
                  </div>
                  <div>
                    <h2 className="text-sm font-heading font-semibold text-fg">
                      Assistant Identity
                    </h2>
                    <p className="text-[11px] text-muted">
                      Set the name, avatar persona, and purpose of your assistant.
                    </p>
                  </div>
                </div>

                {/* Persona Icon Selection */}
                <div>
                  <label className="block text-xs font-medium text-fg mb-2">
                    Assistant Persona Icon
                  </label>
                  <div className="flex flex-wrap items-center gap-2">
                    {PERSONA_ICONS.map((item) => {
                      const IconComp = item.icon;
                      const active = selectedPersonaId === item.id;
                      return (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => setSelectedPersonaId(item.id)}
                          className={`flex items-center gap-2 px-3 py-2 rounded-xl text-xs font-medium transition-all cursor-pointer border ${
                            active
                              ? "bg-primary/15 border-primary text-fg shadow-[0_0_12px_rgb(var(--primary)/0.15)]"
                              : "bg-slate border-graphite text-muted hover:text-fg hover:border-muted/50"
                          }`}
                        >
                          <IconComp className={`w-3.5 h-3.5 ${active ? "text-primary" : "text-muted"}`} />
                          <span>{item.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Assistant Name */}
                <div>
                  <label className="block text-xs font-medium text-fg mb-1.5">
                    Assistant Name <span className="text-crimson">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={createName}
                    onChange={(e) => handleCreateNameChange(e.target.value)}
                    placeholder="e.g. Documentation Copilot"
                    className="w-full px-3.5 py-2.5 bg-input border border-graphite rounded-xl text-sm text-fg placeholder:text-muted focus:outline-none focus:border-primary transition-colors"
                  />
                </div>

                {/* Slug Preview & Customization */}
                <div className="p-3.5 rounded-xl bg-slate border border-graphite/60 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-muted">
                      Public Chat URL:{" "}
                      <code className="text-primary font-mono">
                        /a/{createSlug || "assistant-slug"}
                      </code>
                    </span>
                    <button
                      type="button"
                      onClick={() => setIsCustomSlug(!isCustomSlug)}
                      className="text-[11px] text-primary hover:underline font-mono"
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
                      className="w-full px-3 py-1.5 bg-carbon border border-graphite rounded-lg text-xs font-mono text-fg focus:outline-none focus:border-primary"
                    />
                  )}
                </div>

                {/* Description */}
                <div>
                  <label className="block text-xs font-medium text-fg mb-1.5">
                    Assistant Description (optional)
                  </label>
                  <textarea
                    rows={2}
                    value={createDescription}
                    onChange={(e) => setCreateDescription(e.target.value)}
                    placeholder="e.g. Answers technical questions and product architecture questions for engineers..."
                    className="w-full px-3.5 py-2 bg-input border border-graphite rounded-xl text-xs text-fg placeholder:text-muted focus:outline-none focus:border-primary transition-colors"
                  />
                </div>
              </div>

              {/* Section 2: Knowledge Space Bindings */}
              <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card">
                <div className="pb-3 border-b border-graphite/60">
                  <div className="flex items-center gap-2">
                    <h2 className="text-sm font-heading font-semibold text-fg">
                      Knowledge Spaces
                    </h2>
                    <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-primary/10 border border-primary/30 text-primary">
                      {createSelectedSpaceIds.length} Bound
                    </span>
                  </div>
                  <p className="text-[11px] text-muted mt-0.5">
                    Select which spaces this assistant can search. It will cite documents exclusively from these partitions.
                  </p>
                </div>

                {availableSpaces.length === 0 ? (
                  <div className="py-6 text-center text-xs text-muted border border-dashed border-graphite rounded-xl space-y-1">
                    <p>No Knowledge Spaces created yet.</p>
                    <Link href="/console/spaces" className="text-primary hover:underline font-medium">
                      Create a Space in the Knowledge Spaces tab first &rarr;
                    </Link>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {availableSpaces.map((sp) => {
                      const checked = createSelectedSpaceIds.includes(sp.id);
                      return (
                        <label
                          key={sp.id}
                          className={`flex items-start gap-3 p-3.5 rounded-xl border cursor-pointer transition-all ${
                            checked
                              ? "bg-primary/10 border-primary/40 text-fg shadow-[0_0_12px_rgb(var(--primary)/0.04)]"
                              : "bg-slate border-graphite text-muted hover:border-muted/50 hover:bg-elevated"
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              setCreateSelectedSpaceIds((prev) =>
                                checked ? prev.filter((id) => id !== sp.id) : [...prev, sp.id]
                              )
                            }
                            className="mt-0.5 rounded border-graphite text-primary focus:ring-0 focus:ring-offset-0 bg-carbon cursor-pointer"
                          />
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center justify-between gap-1">
                              <span className={`font-semibold text-xs truncate ${checked ? "text-fg" : "text-muted"}`}>
                                {sp.name}
                              </span>
                              <span className="text-[10px] font-mono text-muted shrink-0">
                                /{sp.slug}
                              </span>
                            </div>
                            <p className="text-[11px] text-muted line-clamp-1 mt-0.5">
                              {sp.description || "Knowledge partition"}
                            </p>
                          </div>
                        </label>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Section 3: Tone & Instructions */}
              <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-5 shadow-card">
                <div className="pb-3 border-b border-graphite/60">
                  <h2 className="text-sm font-heading font-semibold text-fg">
                    Behavior &amp; Guidelines
                  </h2>
                  <p className="text-[11px] text-muted">
                    Configure tone of voice and operational guidelines for the assistant.
                  </p>
                </div>

                {/* Tone Selector */}
                <div>
                  <label className="block text-xs font-medium text-fg mb-2">
                    Response Tone
                  </label>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <button
                      type="button"
                      onClick={() => setCreateTone("professional")}
                      className={`p-3 rounded-xl border text-left transition-all cursor-pointer ${
                        createTone === "professional"
                          ? "bg-primary/10 border-primary text-fg"
                          : "bg-slate border-graphite text-muted hover:text-fg"
                      }`}
                    >
                      <span className="font-semibold text-xs block text-fg">Professional</span>
                      <span className="text-[11px] text-muted block mt-0.5">Formal, clear, objective</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => setCreateTone("friendly")}
                      className={`p-3 rounded-xl border text-left transition-all cursor-pointer ${
                        createTone === "friendly"
                          ? "bg-primary/10 border-primary text-fg"
                          : "bg-slate border-graphite text-muted hover:text-fg"
                      }`}
                    >
                      <span className="font-semibold text-xs block text-fg">Friendly</span>
                      <span className="text-[11px] text-muted block mt-0.5">Warm, helpful, conversational</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => setCreateTone("concise")}
                      className={`p-3 rounded-xl border text-left transition-all cursor-pointer ${
                        createTone === "concise"
                          ? "bg-primary/10 border-primary text-fg"
                          : "bg-slate border-graphite text-muted hover:text-fg"
                      }`}
                    >
                      <span className="font-semibold text-xs block text-fg">Short &amp; Concise</span>
                      <span className="text-[11px] text-muted block mt-0.5">Bullet points, direct answers</span>
                    </button>
                  </div>
                </div>

                {/* Business Guidelines */}
                <div>
                  <label className="block text-xs font-medium text-fg mb-1.5">
                    Business Info &amp; Rules (optional)
                  </label>
                  <textarea
                    rows={3}
                    maxLength={500}
                    value={createBusinessInfo}
                    onChange={(e) => setCreateBusinessInfo(e.target.value)}
                    placeholder="e.g. We are Acme Corp. Business hours are 9am-6pm. Never quote discounts not explicitly mentioned in our documentation."
                    className="w-full px-3.5 py-2.5 bg-input border border-graphite rounded-xl text-xs text-fg placeholder:text-muted focus:outline-none focus:border-primary"
                  />
                  <div className="flex items-center justify-between text-[11px] text-muted mt-1">
                    <span>Grounding and anti-hallucination rules are mathematically enforced.</span>
                    <span className="font-mono">{createBusinessInfo.length}/500</span>
                  </div>
                </div>
              </div>

              {/* Section 4: Public Hosted Page & Advanced Tuning */}
              <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-5 shadow-card">
                <div className="flex items-center justify-between pb-3 border-b border-graphite/60">
                  <div>
                    <h2 className="text-sm font-heading font-semibold text-fg">
                      Public Hosted Page
                    </h2>
                    <p className="text-[11px] text-muted">
                      Allow users to chat with this assistant directly via a shareable web link.
                    </p>
                  </div>
                  <input
                    type="checkbox"
                    checked={createIsPublic}
                    onChange={(e) => setCreateIsPublic(e.target.checked)}
                    className="w-4 h-4 rounded text-primary focus:ring-0 bg-input border-graphite cursor-pointer"
                  />
                </div>

                {/* Collapsible Advanced Tuning */}
                <details className="group pt-2">
                  <summary className="text-xs font-mono text-muted hover:text-fg cursor-pointer py-1 list-none flex items-center justify-between">
                    <span className="flex items-center gap-1.5">
                      <Sliders className="w-3.5 h-3.5 text-muted" />
                      Advanced Tuning (Model, Retrieval Top K, Min Confidence, CORS)
                    </span>
                    <span className="text-muted group-open:rotate-180 transition-transform">▼</span>
                  </summary>

                  <div className="space-y-4 pt-4 border-t border-graphite/40 mt-3 text-xs">
                    {/* Model Tier */}
                    <div>
                      <label className="block font-medium text-fg mb-1.5">Model Tier</label>
                      <select
                        value={createModel}
                        onChange={(e) => {
                          const m = e.target.value;
                          setCreateModel(m);
                          setCreateProvider(inferProviderFromModelName(m));
                        }}
                        className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:border-primary outline-none"
                      >
                        <option value="gemini-3.5-flash-lite">Gemini Flash Lite (Default — Platform Key)</option>
                        <option value="gemini-3.5-pro">Gemini Pro (Default — Platform Key)</option>
                        <option value="gpt-4o-mini">OpenAI GPT-4o Mini (Client API Key)</option>
                        <option value="gpt-4o">OpenAI GPT-4o (Client API Key)</option>
                        <option value="claude-3-5-sonnet-latest">Anthropic Claude 3.5 Sonnet (Client API Key)</option>
                        <option value="ollama/llama3.1">Ollama Llama 3.1 (Self-Hosted)</option>
                      </select>
                    </div>

                    {createProvider !== "gemini" && (
                      <div className="p-3.5 rounded-xl bg-slate border border-primary/30 space-y-3">
                        <div className="text-[11px] font-mono text-primary uppercase">
                          {createProvider} Connection Credentials
                        </div>
                        {(createProvider === "openai" || createProvider === "anthropic") && (
                          <div>
                            <label className="block font-medium text-fg mb-1">
                              {createProvider === "openai" ? "OpenAI API Key" : "Anthropic API Key"} *
                            </label>
                            <input
                              type="password"
                              required
                              value={createLlmApiKey}
                              onChange={(e) => setCreateLlmApiKey(e.target.value)}
                              placeholder={createProvider === "openai" ? "sk-..." : "sk-ant-..."}
                              className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono focus:border-primary outline-none"
                            />
                          </div>
                        )}
                        <div>
                          <label className="block font-medium text-fg mb-1">
                            {createProvider === "ollama" ? "Ollama Base URL *" : "Custom Base URL (Optional)"}
                          </label>
                          <input
                            type="url"
                            required={createProvider === "ollama"}
                            value={createLlmBaseUrl}
                            onChange={(e) => setCreateLlmBaseUrl(e.target.value)}
                            placeholder={createProvider === "ollama" ? "https://your-ollama-host:11434" : "https://api.openai.com/v1"}
                            className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono focus:border-primary outline-none"
                          />
                        </div>
                      </div>
                    )}

                    {/* Sliders */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <div className="p-3 rounded-xl bg-slate border border-graphite">
                        <div className="flex justify-between mb-1">
                          <span className="text-muted font-medium">Retrieval Top K</span>
                          <span className="text-primary font-mono font-bold">{createRetrievalK}</span>
                        </div>
                        <input
                          type="range"
                          min={1}
                          max={20}
                          value={createRetrievalK}
                          onChange={(e) => setCreateRetrievalK(Number(e.target.value))}
                          className="w-full accent-primary"
                        />
                        <span className="text-[10px] text-muted block mt-1">Number of chunks fed to context</span>
                      </div>

                      <div className="p-3 rounded-xl bg-slate border border-graphite">
                        <div className="flex justify-between mb-1">
                          <span className="text-muted font-medium">Min Confidence Threshold</span>
                          <span className="text-primary font-mono font-bold">{createMinScore.toFixed(2)}</span>
                        </div>
                        <input
                          type="range"
                          min={0.1}
                          max={0.9}
                          step={0.05}
                          value={createMinScore}
                          onChange={(e) => setCreateMinScore(Number(e.target.value))}
                          className="w-full accent-primary"
                        />
                        <span className="text-[10px] text-muted block mt-1">Filters weak semantic matches</span>
                      </div>
                    </div>

                    {/* Starter Prompts & Diagrams */}
                    <div className="space-y-3 pt-1">
                      <div>
                        <label className="block font-medium text-fg mb-1">
                          Starter Prompt Chips (one per line, optional)
                        </label>
                        <textarea
                          rows={2}
                          value={createStarterPrompts}
                          onChange={(e) => setCreateStarterPrompts(e.target.value)}
                          placeholder={"Summarize this unit\nExplain the key diagram"}
                          className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-xs text-fg placeholder:text-muted focus:border-primary outline-none"
                        />
                      </div>
                      <label className="flex items-center justify-between p-3 rounded-xl bg-slate border border-graphite cursor-pointer">
                        <div>
                          <span className="font-medium text-fg block">Allow Mermaid Diagrams</span>
                          <span className="text-[11px] text-muted">Generate interactive flowcharts when asked</span>
                        </div>
                        <input
                          type="checkbox"
                          checked={createAllowDiagrams}
                          onChange={(e) => setCreateAllowDiagrams(e.target.checked)}
                          className="w-4 h-4 accent-primary"
                        />
                      </label>
                    </div>

                    {/* Allowed Origins */}
                    <div>
                      <label className="block font-medium text-fg mb-1">
                        Allowed Embedding Website Domains (optional)
                      </label>
                      <input
                        type="text"
                        value={createAllowedOrigins}
                        onChange={(e) => setCreateAllowedOrigins(e.target.value)}
                        placeholder="https://yourwebsite.com, https://app.example.com"
                        className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono placeholder:text-muted focus:border-primary outline-none"
                      />
                    </div>
                  </div>
                </details>
              </div>
            </div>

            {/* Right Column: Sticky Live Assistant Preview (4 Cols) */}
            <div className="lg:col-span-4 space-y-5 lg:sticky lg:top-6">
              <div className="p-5 rounded-2xl bg-gradient-to-b from-slate to-obsidian border border-graphite shadow-card space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-mono uppercase tracking-wider text-muted">
                    Live Assistant Simulation
                  </span>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-primary/10 border border-primary/30 text-primary">
                    Preview
                  </span>
                </div>

                <div className="flex items-center gap-3 pt-2">
                  <div className="w-10 h-10 rounded-xl bg-primary/10 border border-primary/30 flex items-center justify-center text-primary">
                    <SelectedPersonaComp className="w-5 h-5" />
                  </div>
                  <div className="min-w-0">
                    <h3 className="font-heading font-bold text-base text-fg truncate">
                      {createName.trim() || "Untitled Assistant"}
                    </h3>
                    <span className="text-[11px] font-mono text-muted">
                      /a/{createSlug || "assistant-slug"}
                    </span>
                  </div>
                </div>

                {/* Simulated Assistant Message Bubble */}
                <div className="p-3.5 rounded-xl bg-slate border border-graphite space-y-2 text-xs">
                  <div className="flex items-center gap-1.5 text-[10px] font-mono text-primary">
                    <Sparkles className="w-3 h-3" />
                    <span>Grounded in {createSelectedSpaceIds.length} space(s)</span>
                  </div>
                  <p className="text-muted leading-relaxed">
                    Hello! I answer questions strictly using evidence from your bound spaces with verified citations.
                  </p>
                </div>

                <div className="pt-3 border-t border-graphite/60 grid grid-cols-2 gap-2 text-center text-xs">
                  <div className="p-2 rounded-xl bg-carbon border border-graphite">
                    <span className="text-[10px] font-mono text-muted block">Tone</span>
                    <span className="font-heading font-bold text-fg text-xs mt-0.5 block capitalize">
                      {createTone}
                    </span>
                  </div>
                  <div className="p-2 rounded-xl bg-carbon border border-graphite">
                    <span className="text-[10px] font-mono text-muted block">Access</span>
                    <span className="font-heading font-bold text-emerald text-xs mt-0.5 block">
                      {createIsPublic ? "Public Hosted" : "Private"}
                    </span>
                  </div>
                </div>

                <div className="p-3 rounded-xl bg-slate border border-graphite/60 text-[11px] text-muted space-y-1">
                  <span className="text-fg font-medium flex items-center gap-1.5">
                    <CheckCircle2 className="w-3.5 h-3.5 text-primary" /> Mathematical Evidence Gate
                  </span>
                  <p>
                    Every answer produced by this assistant contains citation tags mapping back to exact source text chunks.
                  </p>
                </div>
              </div>

              {/* Action Buttons */}
              <div className="flex flex-col gap-2.5">
                <button
                  type="submit"
                  disabled={savingBuild || !createName.trim()}
                  className="w-full py-2.5 bg-primary text-primary-foreground font-semibold rounded-xl text-xs hover:bg-primary-hover flex items-center justify-center gap-2 transition-all shadow-[0_0_20px_rgb(var(--primary)/0.2)] disabled:opacity-50 cursor-pointer"
                >
                  {savingBuild ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Deploying Assistant...</span>
                    </>
                  ) : (
                    <>
                      <Bot className="w-4 h-4" />
                      <span>Deploy Grounded Assistant</span>
                    </>
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => setIsBuildingAssistant(false)}
                  className="w-full py-2 bg-carbon border border-graphite rounded-xl text-xs text-muted hover:text-fg transition-colors cursor-pointer text-center"
                >
                  Cancel &amp; Return
                </button>
              </div>
            </div>
          </div>
        </form>
      </div>
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // VIEW 2: DEDICATED ASSISTANT DETAIL & PLAYGROUND PAGE
  // ═══════════════════════════════════════════════════════════════════════════
  if (selectedAssistantId && selectedAssistantData) {
    const asst = selectedAssistantData;
    const publicOrigin = (
      process.env.NEXT_PUBLIC_SITE_URL ||
      (typeof window !== "undefined" &&
      !/^(localhost|127\.0\.0\.1|10\.|192\.168\.)/.test(window.location.hostname)
        ? window.location.origin
        : "https://ragify.rajgohel.tech")
    ).replace(/\/+$/, "");
    const hostedUrl = `${publicOrigin}/a/${asst.slug}`;
    const embedCode = `<script src="${publicOrigin}/widget.js" data-assistant="${asst.slug}" async></script>`;

    return (
      <div className="max-w-6xl mx-auto space-y-6">
        {/* Toast */}
        {toast && (
          <div
            className={`fixed top-4 right-4 z-50 px-4 py-3 rounded-xl border shadow-xl flex items-center gap-3 text-xs ${
              toast.type === "success"
                ? "bg-slate border-emerald/40 text-emerald"
                : "bg-slate border-crimson/40 text-crimson"
            }`}
          >
            {toast.type === "success" ? <CheckCircle2 className="w-4 h-4" /> : <AlertCircle className="w-4 h-4" />}
            <span className="text-fg font-medium">{toast.message}</span>
          </div>
        )}

        {/* Breadcrumb Navigation */}
        <div className="flex items-center justify-between">
          <button
            onClick={() => setSelectedAssistantId(null)}
            className="inline-flex items-center gap-2 text-xs font-medium text-muted hover:text-fg transition-colors group cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5 group-hover:-translate-x-0.5 transition-transform" />
            <span>Grounded Assistants</span>
            <span className="text-graphite">/</span>
            <span className="text-fg font-semibold">{asst.name}</span>
          </button>

          <div className="flex items-center gap-2">
            <button
              onClick={() => {
                setEditName(asst.name);
                setEditDescription(asst.description || "");
                setEditTone((asst.tone as "professional" | "friendly" | "concise") || "professional");
                setEditBusinessInfo(asst.business_info || "");
                setEditModel(asst.model || "gemini-3.5-flash-lite");
                setEditProvider((asst.llm_config?.provider as any) || inferProviderFromModelName(asst.model || "gemini-3.5-flash-lite"));
                setEditLlmApiKey("");
                setEditLlmBaseUrl(asst.llm_config?.base_url || "");
                setEditHasApiKey(Boolean(asst.llm_config?.has_api_key));
                setEditApiKeyHint(asst.llm_config?.api_key_hint || "");
                setEditIsPublic(asst.is_public);
                setEditAllowDiagrams(asst.allow_diagrams ?? true);
                setEditStarterPrompts((asst.starter_prompts || []).join("\n"));
                setEditSpaceIds((asst.spaces || []).map((s) => s.id));
                setEditModalOpen(true);
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-carbon border border-graphite text-xs text-muted hover:text-fg transition-colors cursor-pointer"
              title="Edit Assistant Settings"
            >
              <Edit3 className="w-3.5 h-3.5" />
              Edit Settings
            </button>

            <Link
              href={`/ask?assistant=${asst.id}`}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate border border-graphite text-xs text-fg hover:border-primary/50 transition-colors"
            >
              <MessageSquare className="w-3.5 h-3.5 text-primary" />
              Open in Workspace Chat
            </Link>

            {asst.is_public && (
              <a
                href={hostedUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-all shadow-[0_0_20px_rgb(var(--primary)/0.15)] cursor-pointer"
              >
                <ExternalLink className="w-3.5 h-3.5" />
                Open Public Chat
              </a>
            )}

            <button
              onClick={() => setDeleteModalTarget(asst)}
              className="p-1.5 rounded-xl bg-carbon border border-graphite text-muted hover:text-crimson hover:border-crimson/40 transition-colors cursor-pointer"
              title="Delete Assistant"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Hero Banner with Assistant Info */}
        <div className="p-6 rounded-2xl bg-gradient-to-b from-slate to-obsidian border border-graphite shadow-card relative overflow-hidden">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 relative z-10">
            <div className="space-y-2 max-w-2xl">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-primary/10 border border-primary/30 flex items-center justify-center text-primary">
                  <Bot className="w-5 h-5" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <h1 className="text-2xl font-heading font-bold text-fg tracking-tight">
                      {asst.name}
                    </h1>
                    {asst.is_public ? (
                      <span className="flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-emerald/10 border border-emerald/30 text-emerald font-mono">
                        <Globe className="w-2.5 h-2.5" /> Public
                      </span>
                    ) : (
                      <span className="flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-slate border border-graphite text-muted font-mono">
                        <Lock className="w-2.5 h-2.5" /> Private
                      </span>
                    )}
                  </div>
                  <span className="text-[11px] font-mono text-muted">
                    Endpoint: <code className="text-primary">/a/{asst.slug}</code> &bull; Model: {asst.model}
                  </span>
                </div>
              </div>
              <p className="text-xs text-muted leading-relaxed pl-1">
                {asst.description || "Grounded assistant bound to workspace knowledge spaces."}
              </p>
            </div>

            {/* Quick Metrics Strip */}
            <div className="grid grid-cols-3 gap-3 p-3 rounded-xl bg-carbon/80 border border-graphite self-start md:self-auto min-w-[280px]">
              <div className="flex flex-col px-2">
                <span className="text-[10px] font-mono uppercase tracking-wider text-muted">Spaces</span>
                <span className="text-lg font-heading font-bold text-fg mt-0.5">
                  {asst.spaces?.length || 0}
                </span>
              </div>
              <div className="flex flex-col px-2 border-x border-graphite">
                <span className="text-[10px] font-mono uppercase tracking-wider text-muted">Tone</span>
                <span className="text-xs font-heading font-bold text-emerald mt-1.5 capitalize">
                  {asst.tone || "Professional"}
                </span>
              </div>
              <div className="flex flex-col px-2">
                <span className="text-[10px] font-mono uppercase tracking-wider text-muted">Queries / 👍</span>
                <span className="text-xs font-mono font-bold text-primary mt-1.5">
                  {assistantStats ? `${assistantStats.total_queries} (${assistantStats.upvotes}👍)` : `${asst.rate_limit_rpm} RPM`}
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Two-Column Grid: Sharing & Configuration (Left) + Interactive Playground (Right) */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Column: Sharing, Spaces & Rules (6 Cols) */}
          <div className="lg:col-span-6 space-y-5">
            {/* Shareable Links & Embed Code */}
            <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card">
              <h2 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
                <Globe className="w-4 h-4 text-primary" /> Share &amp; Embed
              </h2>

              {asst.is_public ? (
                <div className="space-y-3">
                  <div>
                    <label className="block text-[11px] text-muted mb-1 font-mono uppercase tracking-wider">
                      Hosted Chat Page URL
                    </label>
                    <div className="flex items-center justify-between p-2.5 rounded-xl bg-slate border border-graphite text-xs">
                      <span className="font-mono text-fg truncate mr-2">{hostedUrl}</span>
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          onClick={() => copyText(hostedUrl, "hosted-url")}
                          className="px-2.5 py-1 rounded-lg bg-primary/10 text-primary border border-primary/30 hover:bg-primary/20 text-[11px] font-semibold flex items-center gap-1 cursor-pointer"
                        >
                          {copiedKey === "hosted-url" ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                          Copy Link
                        </button>
                      </div>
                    </div>
                  </div>

                  <div>
                    <label className="block text-[11px] text-muted mb-1 font-mono uppercase tracking-wider">
                      Website Embed Script
                    </label>
                    <div className="flex items-center justify-between p-2.5 rounded-xl bg-slate border border-graphite text-xs">
                      <span className="font-mono text-muted truncate mr-2">{embedCode}</span>
                      <button
                        onClick={() => copyText(embedCode, "embed-code")}
                        className="px-2.5 py-1 rounded-lg bg-slate text-fg border border-graphite hover:bg-slate/80 text-[11px] font-mono flex items-center gap-1 shrink-0 cursor-pointer"
                      >
                        {copiedKey === "embed-code" ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                        Copy Code
                      </button>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="p-3.5 rounded-xl bg-slate border border-graphite text-xs text-muted">
                  This assistant is private. Enable &quot;Public Hosted Page&quot; in settings to get a shareable chat link and embed code.
                </div>
              )}
            </div>

            {/* Bound Knowledge Spaces */}
            <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-3 shadow-card">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
                  <Folder className="w-4 h-4 text-primary" /> Bound Knowledge Spaces
                </h2>
                <span className="text-[11px] font-mono text-muted">
                  {asst.spaces?.length || 0} Partition(s)
                </span>
              </div>
              <p className="text-xs text-muted">
                The assistant strictly searches and retrieves context from the following spaces:
              </p>

              <div className="flex flex-wrap gap-2 pt-1">
                {asst.spaces && asst.spaces.length > 0 ? (
                  asst.spaces.map((sp) => (
                    <div
                      key={sp.id}
                      className="px-3 py-1.5 rounded-xl bg-slate border border-graphite flex items-center gap-2 text-xs"
                    >
                      <Folder className="w-3.5 h-3.5 text-primary" />
                      <span className="font-medium text-fg">{sp.name}</span>
                      <span className="text-[10px] font-mono text-muted">/{sp.slug}</span>
                    </div>
                  ))
                ) : (
                  <span className="text-xs text-muted italic">All workspace spaces (unrestricted)</span>
                )}
              </div>
            </div>

            {/* Business Rules & Guidelines */}
            {asst.business_info && (
              <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-2 shadow-card text-xs">
                <h2 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
                  <Shield className="w-4 h-4 text-emerald" /> Business Guidelines &amp; Rules
                </h2>
                <p className="text-muted leading-relaxed p-3 rounded-xl bg-slate border border-graphite">
                  {asst.business_info}
                </p>
              </div>
            )}
          </div>

          {/* Right Column: Interactive Live Playground (6 Cols) */}
          <div className="lg:col-span-6 space-y-3">
            <div className="p-5 rounded-2xl bg-carbon border border-graphite shadow-card flex flex-col h-[520px]">
              {/* Playground Header */}
              <div className="flex items-center justify-between pb-3 border-b border-graphite">
                <div className="flex items-center gap-2">
                  <MessageSquare className="w-4 h-4 text-primary" />
                  <h3 className="text-sm font-heading font-semibold text-fg">
                    Test Chat Playground
                  </h3>
                </div>
                <span className="text-[10px] font-mono text-muted">
                  Grounded Simulation
                </span>
              </div>

              {/* Chat Message List */}
              <div className="flex-1 overflow-y-auto p-3 space-y-3">
                {playgroundMessages.map((msg, idx) => (
                  <div
                    key={idx}
                    className={`flex flex-col ${msg.role === "user" ? "items-end" : "items-start"}`}
                  >
                    <div
                      className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed ${
                        msg.role === "user"
                          ? "bg-primary text-primary-foreground font-medium"
                          : "bg-slate border border-graphite text-fg"
                      }`}
                    >
                      {msg.role === "assistant" ? (
                        <ChatMarkdownRenderer content={msg.content} />
                      ) : (
                        <div className="whitespace-pre-wrap">{msg.content}</div>
                      )}
                    </div>

                    {msg.citations && msg.citations.length > 0 && (
                      <div className="mt-1 flex flex-wrap gap-1">
                        {msg.citations.map((c, i) => (
                          <button
                            key={i}
                            type="button"
                            onClick={() => setActiveCitation(c)}
                            className="text-[10px] font-mono px-2 py-0.5 rounded bg-carbon border border-graphite hover:border-primary/50 text-primary cursor-pointer transition-colors"
                            title="Click to inspect source paragraph"
                          >
                            [{c.source_name || "Chunk"} #{c.chunk_id}]
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))}

                {playgroundLoading && (
                  <div className="flex items-center gap-2 text-xs font-mono text-muted py-2">
                    <Loader2 className="w-3.5 h-3.5 animate-spin text-primary" />
                    <span>Searching bound spaces &amp; synthesizing grounded response...</span>
                  </div>
                )}
              </div>

              {/* Chat Input Bar */}
              <form onSubmit={handleSendPlaygroundMessage} className="pt-3 border-t border-graphite flex items-center gap-2">
                <input
                  type="text"
                  placeholder="Ask a question to test this assistant..."
                  value={playgroundQuery}
                  onChange={(e) => setPlaygroundQuery(e.target.value)}
                  disabled={playgroundLoading}
                  className="flex-1 px-3.5 py-2 bg-input border border-graphite rounded-xl text-xs text-fg placeholder:text-muted focus:outline-none focus:border-primary"
                />
                <button
                  type="submit"
                  disabled={playgroundLoading || !playgroundQuery.trim()}
                  className="p-2 rounded-xl bg-primary text-primary-foreground hover:bg-primary-hover disabled:opacity-50 transition-colors cursor-pointer"
                  title="Send message"
                >
                  <Send className="w-4 h-4" />
                </button>
              </form>
            </div>
          </div>
        </div>

        {/* Modals & Citation Drawer */}
        {renderEditAssistantModal()}
        {renderDeleteModal()}
        <CitationDrawer citation={activeCitation} onClose={() => setActiveCitation(null)} />
      </div>
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // VIEW 3: GROUNDED ASSISTANTS DIRECTORY (OVERVIEW)
  // ═══════════════════════════════════════════════════════════════════════════
  return (
    <div className="max-w-6xl mx-auto space-y-6">
      {/* Toast Notification */}
      {toast && (
        <div
          className={`fixed top-4 right-4 z-50 px-4 py-3 rounded-xl border shadow-xl flex items-center gap-3 text-xs ${
            toast.type === "success"
              ? "bg-slate border-emerald/40 text-emerald"
              : "bg-slate border-crimson/40 text-crimson"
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
            Grounded Assistants
          </h1>
          <p className="text-xs text-muted mt-1">
            Build AI agents bound to specific spaces with citation enforcement and hosted chat endpoints.
          </p>
        </div>

        <button
          onClick={handleOpenBuildPage}
          className="inline-flex items-center gap-1.5 px-4 py-2 bg-primary text-primary-foreground font-semibold rounded-xl text-xs hover:bg-primary-hover transition-all shadow-[0_0_20px_rgb(var(--primary)/0.15)] self-start sm:self-auto cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          Build Assistant
        </button>
      </div>

      {/* Directory Search & Summary Bar */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
        <div className="relative w-full sm:w-72">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input
            type="text"
            placeholder="Search assistants by name or slug..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-2 bg-carbon border border-graphite rounded-xl text-xs text-fg placeholder:text-muted focus:outline-none focus:border-primary/50"
          />
        </div>

        <div className="text-xs text-muted font-mono self-end sm:self-auto">
          {assistants.length} Assistant{assistants.length !== 1 ? "s" : ""} deployed
        </div>
      </div>

      {/* Main Assistants Grid */}
      {loading ? (
        <div className="p-16 text-center text-primary flex flex-col items-center justify-center space-y-3">
          <Loader2 className="w-7 h-7 animate-spin" />
          <span className="text-xs font-mono text-muted">Loading assistants...</span>
        </div>
      ) : assistants.length === 0 ? (
        <div className="p-16 text-center rounded-2xl bg-carbon border border-dashed border-graphite space-y-4">
          <div className="w-14 h-14 rounded-2xl bg-slate border border-graphite mx-auto flex items-center justify-center text-muted">
            <Bot className="w-7 h-7" />
          </div>
          <div className="space-y-1">
            <h3 className="text-base font-heading font-semibold text-fg">
              No Assistants Deployed Yet
            </h3>
            <p className="text-xs text-muted max-w-sm mx-auto">
              Build your first assistant to expose grounded knowledge retrieval via API, hosted web chat, or embed widgets.
            </p>
          </div>
          <button
            onClick={handleOpenBuildPage}
            className="inline-flex items-center gap-1.5 px-4 py-2 bg-primary text-primary-foreground font-semibold rounded-xl text-xs hover:bg-primary-hover transition-all cursor-pointer shadow-[0_0_15px_rgb(var(--primary)/0.15)]"
          >
            <Plus className="w-4 h-4" />
            Build Your First Assistant
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {filteredAssistants.map((a) => {
            const hostedUrl = typeof window !== "undefined" ? `${window.location.origin}/a/${a.slug}` : `/a/${a.slug}`;

            return (
              <div
                key={a.id}
                onClick={() => setSelectedAssistantId(a.id)}
                className="p-5 rounded-2xl bg-carbon border border-graphite hover:border-primary/40 hover:shadow-[0_4px_25px_rgb(var(--primary)/0.06)] transition-all cursor-pointer flex flex-col justify-between group relative overflow-hidden space-y-4"
              >
                <div>
                  <div className="flex items-start justify-between gap-3 mb-2">
                    <div className="flex items-center gap-2.5">
                      <div className="w-8 h-8 rounded-lg bg-slate border border-graphite group-hover:border-primary/40 flex items-center justify-center text-primary transition-colors">
                        <Bot className="w-4 h-4" />
                      </div>
                      <div>
                        <div className="flex items-center gap-2">
                          <h3 className="text-sm font-heading font-semibold text-fg group-hover:text-fg transition-colors">
                            {a.name}
                          </h3>
                          {a.is_public ? (
                            <span className="flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-emerald/10 border border-emerald/30 text-emerald font-mono">
                              <Globe className="w-2.5 h-2.5" /> Public
                            </span>
                          ) : (
                            <span className="flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-slate border border-graphite text-muted font-mono">
                              <Lock className="w-2.5 h-2.5" /> Private
                            </span>
                          )}
                        </div>
                        <span className="text-[10px] font-mono text-muted">
                          /a/{a.slug}
                        </span>
                      </div>
                    </div>

                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate text-muted border border-graphite">
                      {a.model}
                    </span>
                  </div>

                  <p className="text-xs text-muted line-clamp-2 mt-2 leading-relaxed">
                    {a.description || "Grounded assistant bound to workspace knowledge spaces."}
                  </p>

                  <div className="mt-3 flex flex-wrap gap-1.5">
                    <span className="text-[10px] text-muted py-0.5 font-mono">Bound Spaces:</span>
                    {a.spaces && a.spaces.length > 0 ? (
                      a.spaces.map((sp) => (
                        <span
                          key={sp.id}
                          className="px-2 py-0.5 rounded bg-slate border border-graphite text-[10px] text-fg font-mono"
                        >
                          {sp.name}
                        </span>
                      ))
                    ) : (
                      <span className="text-[10px] text-muted italic py-0.5">All workspace spaces</span>
                    )}
                  </div>
                </div>

                {/* Hosted URL Box */}
                <div className="pt-3 border-t border-graphite space-y-2 text-xs">
                  {a.is_public ? (
                    <div
                      onClick={(e) => e.stopPropagation()}
                      className="flex items-center justify-between p-2 rounded-xl bg-slate border border-graphite"
                    >
                      <span className="text-[11px] text-muted truncate font-mono">
                        {hostedUrl}
                      </span>
                      <div className="flex items-center gap-2 shrink-0 ml-2">
                        <button
                          onClick={() => copyText(hostedUrl, `url-${a.id}`)}
                          className="text-primary hover:underline text-[11px] flex items-center gap-1 cursor-pointer"
                        >
                          {copiedKey === `url-${a.id}` ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                          Copy URL
                        </button>
                        <a
                          href={hostedUrl}
                          target="_blank"
                          rel="noreferrer"
                          className="text-muted hover:text-fg"
                        >
                          <ExternalLink className="w-3.5 h-3.5" />
                        </a>
                      </div>
                    </div>
                  ) : (
                    <div className="p-2 rounded-xl bg-slate border border-graphite text-[11px] text-muted">
                      Private assistant &bull; Click to open details and enable public chat link.
                    </div>
                  )}

                  <div className="flex items-center justify-between pt-1 text-xs">
                    <span className="text-[11px] font-mono text-muted">
                      Rate limit: {a.rate_limit_rpm} RPM
                    </span>
                    <span className="text-xs font-semibold text-primary group-hover:translate-x-0.5 transition-transform flex items-center gap-1">
                      Details &amp; Test Chat &rarr;
                    </span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {renderDeleteModal()}
    </div>
  );

  // ═══════════════════════════════════════════════════════════════════════════
  // MODAL: CONFIRM DELETE ASSISTANT
  // ═══════════════════════════════════════════════════════════════════════════
  function renderDeleteModal() {
    if (!deleteModalTarget) return null;

    return (
      <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
        <motion.div
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          className="bg-carbon border border-graphite rounded-2xl w-full max-w-sm p-6 space-y-4 shadow-2xl text-center"
        >
          <div className="w-12 h-12 rounded-2xl bg-crimson/10 border border-crimson/30 flex items-center justify-center text-crimson mx-auto">
            <Trash2 className="w-6 h-6" />
          </div>

          <div className="space-y-1">
            <h3 className="text-sm font-heading font-semibold text-fg">
              Delete Grounded Assistant?
            </h3>
            <p className="text-xs text-muted leading-relaxed">
              Are you sure you want to delete <span className="text-fg font-medium">&ldquo;{deleteModalTarget.name}&rdquo;</span>? The hosted chat URL and embed scripts will stop working immediately.
            </p>
          </div>

          <div className="flex items-center justify-center gap-2.5 pt-2">
            <button
              onClick={() => setDeleteModalTarget(null)}
              className="px-4 py-2 bg-slate border border-graphite rounded-xl text-xs text-muted hover:text-fg transition-colors cursor-pointer"
            >
              Cancel
            </button>
            <button
              onClick={handleConfirmDelete}
              disabled={deleting}
              className="px-4 py-2 bg-crimson text-white font-semibold rounded-xl text-xs hover:bg-crimson/80 flex items-center gap-1.5 transition-all cursor-pointer disabled:opacity-50"
            >
              {deleting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Delete Assistant
            </button>
          </div>
        </motion.div>
      </div>
    );
  }

  async function handleSaveEditAssistant(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedAssistantId || !editName.trim()) return;
    setSavingEdit(true);
    try {
      const res = await authFetch(`/api/assistants/${selectedAssistantId}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editName.trim(),
          description: editDescription.trim(),
          tone: editTone,
          business_info: editBusinessInfo.trim(),
          model: editModel,
          llm_config: {
            provider: editProvider,
            api_key: editLlmApiKey.trim() || undefined,
            base_url: editLlmBaseUrl.trim() || undefined,
          },
          is_public: editIsPublic,
          allow_diagrams: editAllowDiagrams,
          starter_prompts: editStarterPrompts
            .split("\n")
            .map((p) => p.trim())
            .filter(Boolean)
            .slice(0, 6),
          space_ids: editSpaceIds,
        }),
      });
      if (!res.ok) throw new Error("Failed to update assistant");
      setEditModalOpen(false);
      await loadAssistantDetails(selectedAssistantId);
      await loadData();
      setToast({ message: "Assistant settings updated!", type: "success" });
    } catch (err: any) {
      setToast({ message: err.message || "Update failed", type: "error" });
    } finally {
      setSavingEdit(false);
    }
  }

  function renderEditAssistantModal() {
    if (!editModalOpen) return null;
    return (
      <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4 overflow-y-auto">
        <motion.div
          initial={{ opacity: 0, scale: 0.96 }}
          animate={{ opacity: 1, scale: 1 }}
          className="bg-carbon border border-graphite rounded-2xl w-full max-w-lg p-6 space-y-4 shadow-2xl my-8"
        >
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
              <Edit3 className="w-4 h-4 text-primary" /> Edit Assistant Settings
            </h3>
            <button
              onClick={() => setEditModalOpen(false)}
              className="text-muted hover:text-fg p-1 rounded-lg cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          <form onSubmit={handleSaveEditAssistant} className="space-y-4 text-xs">
            <div>
              <label className="block font-medium text-fg mb-1">Assistant Name</label>
              <input
                type="text"
                required
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:outline-none focus:border-primary"
              />
            </div>

            <div>
              <label className="block font-medium text-fg mb-1">Description</label>
              <textarea
                rows={2}
                value={editDescription}
                onChange={(e) => setEditDescription(e.target.value)}
                className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:outline-none focus:border-primary"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block font-medium text-fg mb-1">Response Tone</label>
                <select
                  value={editTone}
                  onChange={(e) => setEditTone(e.target.value as "professional" | "friendly" | "concise")}
                  className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:outline-none focus:border-primary"
                >
                  <option value="professional">Professional</option>
                  <option value="friendly">Friendly</option>
                  <option value="concise">Short &amp; Concise</option>
                </select>
              </div>
              <div>
                <label className="block font-medium text-fg mb-1">Model</label>
                <select
                  value={editModel}
                  onChange={(e) => {
                    const m = e.target.value;
                    setEditModel(m);
                    setEditProvider(inferProviderFromModelName(m));
                  }}
                  className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:outline-none focus:border-primary"
                >
                  <option value="gemini-3.5-flash-lite">Gemini Flash Lite (Default)</option>
                  <option value="gemini-3.5-pro">Gemini Pro (Default)</option>
                  <option value="gpt-4o-mini">OpenAI GPT-4o Mini</option>
                  <option value="gpt-4o">OpenAI GPT-4o</option>
                  <option value="claude-3-5-sonnet-latest">Anthropic Claude 3.5 Sonnet</option>
                  <option value="ollama/llama3.1">Ollama Llama 3.1</option>
                </select>
              </div>
            </div>

            {editProvider !== "gemini" && (
              <div className="p-3.5 rounded-xl bg-slate border border-primary/30 space-y-2.5">
                <div className="flex items-center justify-between text-[11px] font-mono">
                  <span className="text-primary uppercase">{editProvider} Credentials</span>
                  {editHasApiKey && (
                    <span className="text-emerald">Saved ({editApiKeyHint})</span>
                  )}
                </div>
                {(editProvider === "openai" || editProvider === "anthropic") && (
                  <div>
                    <label className="block font-medium text-fg mb-1">
                      {editProvider === "openai" ? "OpenAI API Key" : "Anthropic API Key"}
                      {!editHasApiKey && " *"}
                    </label>
                    <input
                      type="password"
                      required={!editHasApiKey}
                      value={editLlmApiKey}
                      onChange={(e) => setEditLlmApiKey(e.target.value)}
                      placeholder={editHasApiKey ? "Leave blank to keep saved key" : "Enter API key"}
                      className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono focus:outline-none focus:border-primary"
                    />
                  </div>
                )}
                <div>
                  <label className="block font-medium text-fg mb-1">
                    {editProvider === "ollama" ? "Ollama Base URL *" : "Custom Base URL (Optional)"}
                  </label>
                  <input
                    type="url"
                    required={editProvider === "ollama"}
                    value={editLlmBaseUrl}
                    onChange={(e) => setEditLlmBaseUrl(e.target.value)}
                    placeholder={editProvider === "ollama" ? "https://your-ollama-host:11434" : "https://api.openai.com/v1"}
                    className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono focus:outline-none focus:border-primary"
                  />
                </div>
              </div>
            )}

            <div>
              <label className="block font-medium text-fg mb-1">Business Info &amp; Rules</label>
              <textarea
                rows={2}
                maxLength={500}
                value={editBusinessInfo}
                onChange={(e) => setEditBusinessInfo(e.target.value)}
                className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:outline-none focus:border-primary"
              />
            </div>

            <div>
              <label className="block font-medium text-fg mb-1.5">Bound Knowledge Spaces</label>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-32 overflow-y-auto p-2 bg-slate border border-graphite rounded-xl">
                {availableSpaces.map((sp) => {
                  const checked = editSpaceIds.includes(sp.id);
                  return (
                    <label key={sp.id} className="flex items-center gap-2 cursor-pointer py-1 px-1.5 rounded hover:bg-fg/[0.04]">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setEditSpaceIds((prev) =>
                            checked ? prev.filter((id) => id !== sp.id) : [...prev, sp.id]
                          )
                        }
                        className="accent-primary"
                      />
                      <span className="truncate text-fg">{sp.name}</span>
                    </label>
                  );
                })}
              </div>
            </div>

            <div>
              <label className="block font-medium text-fg mb-1">Starter Prompts (one per line)</label>
              <textarea
                rows={2}
                value={editStarterPrompts}
                onChange={(e) => setEditStarterPrompts(e.target.value)}
                placeholder={"Summarize key concepts\nShow a diagram"}
                className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:outline-none focus:border-primary"
              />
            </div>

            <div className="flex items-center justify-between pt-2 border-t border-graphite">
              <div>
                <span className="font-medium text-fg block">Allow Mermaid Diagrams</span>
                <span className="text-[11px] text-muted">Generate visual flowcharts when requested</span>
              </div>
              <input
                type="checkbox"
                checked={editAllowDiagrams}
                onChange={(e) => setEditAllowDiagrams(e.target.checked)}
                className="w-4 h-4 accent-primary cursor-pointer"
              />
            </div>

            <div className="flex items-center justify-between pt-2 border-t border-graphite">
              <div>
                <span className="font-medium text-fg block">Public Hosted Page</span>
                <span className="text-[11px] text-muted">Allow public chat &amp; embed widget</span>
              </div>
              <input
                type="checkbox"
                checked={editIsPublic}
                onChange={(e) => setEditIsPublic(e.target.checked)}
                className="w-4 h-4 accent-primary cursor-pointer"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditModalOpen(false)}
                className="px-4 py-2 bg-slate border border-graphite rounded-xl text-muted hover:text-fg cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={savingEdit || !editName.trim()}
                className="px-4 py-2 bg-primary text-primary-foreground font-semibold rounded-xl hover:bg-primary-hover flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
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

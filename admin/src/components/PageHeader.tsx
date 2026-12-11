"use client";

import React from "react";
import Link from "next/link";
import { RefreshCw } from "lucide-react";

export function PageHeader({
  title,
  description,
  onRefresh,
  loading,
  actions,
}: {
  title: string;
  description: string;
  onRefresh?: () => void;
  loading?: boolean;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-6">
      <div>
        <h1 className="font-heading font-bold text-xl text-fg tracking-tight">{title}</h1>
        <p className="text-xs text-muted mt-0.5">{description}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2 shrink-0">
        {actions}
        {onRefresh && (
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-graphite bg-card hover:bg-elevated text-xs text-fg transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        )}
      </div>
    </div>
  );
}

export function KpiCard({
  label,
  value,
  sub,
  icon: Icon,
  href,
}: {
  label: string;
  value: string | number;
  sub?: string;
  icon?: React.ComponentType<{ className?: string }>;
  href?: string;
}) {
  const card = (
    <div
      className={`bg-card border border-graphite rounded-card p-4 shadow-subtle h-full ${
        href ? "hover:border-primary/50 transition-colors cursor-pointer" : ""
      }`}
    >
      <div className="flex items-center justify-between text-muted">
        <span className="text-xs font-medium">{label}</span>
        {Icon && <Icon className="w-4 h-4 text-primary" />}
      </div>
      <div className="font-heading font-bold text-2xl text-fg mt-2">{value}</div>
      {sub && <div className="text-[11px] font-mono text-subtle mt-1">{sub}</div>}
    </div>
  );

  if (href) {
    return (
      <Link href={href} className="block group">
        {card}
      </Link>
    );
  }

  return card;
}

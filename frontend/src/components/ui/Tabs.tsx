"use client";

import React from "react";
import { motion } from "framer-motion";
import { ease } from "@/lib/motion";

export interface TabOption<T extends string = string> {
  id: T;
  label: string;
  icon?: React.ComponentType<{ className?: string }>;
}

export interface TabsProps<T extends string = string> {
  tabs: TabOption<T>[];
  value: T;
  onChange: (value: T) => void;
  layoutId?: string;
  className?: string;
}

export function Tabs<T extends string = string>({
  tabs,
  value,
  onChange,
  layoutId = "ui-tab-line",
  className = "",
}: TabsProps<T>) {
  return (
    <div
      role="tablist"
      className={`flex items-center gap-1 overflow-x-auto border-b border-graphite ${className}`}
    >
      {tabs.map((tab) => {
        const Icon = tab.icon;
        const active = value === tab.id;
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(tab.id)}
            className={`relative shrink-0 h-10 px-3 inline-flex items-center gap-1.5 text-[13px] font-medium transition-colors cursor-pointer ${
              active ? "text-primary" : "text-muted hover:text-fg"
            }`}
          >
            {Icon && <Icon className="w-4 h-4 shrink-0" />}
            <span>{tab.label}</span>
            {active && (
              <motion.span
                layoutId={layoutId}
                transition={{ duration: 0.25, ease }}
                className="absolute inset-x-0 bottom-0 h-0.5 bg-primary"
              />
            )}
          </button>
        );
      })}
    </div>
  );
}

export default Tabs;

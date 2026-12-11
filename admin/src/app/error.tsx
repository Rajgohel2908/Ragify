"use client";

import React, { useEffect } from "react";

export default function AdminError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Unhandled Admin UI error:", error);
  }, [error]);

  return (
    <div className="min-h-[60vh] flex items-center justify-center p-6">
      <div className="max-w-md w-full bg-card border border-graphite rounded-card p-6 text-center space-y-4 shadow-card">
        <h2 className="font-heading font-bold text-lg text-fg">Control Plane Error</h2>
        <p className="text-xs text-muted">
          An unexpected error occurred while rendering this admin view.
        </p>
        <button
          type="button"
          onClick={() => reset()}
          className="px-4 py-2 rounded-lg bg-primary hover:bg-primary-hover text-primary-foreground text-xs font-semibold transition-colors"
        >
          Reload View
        </button>
      </div>
    </div>
  );
}

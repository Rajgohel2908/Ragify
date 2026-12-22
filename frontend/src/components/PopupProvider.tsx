"use client";

import React, { createContext, useCallback, useContext, useState } from "react";
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";

type ToastVariant = "success" | "error" | "info";

interface ToastItem {
  id: number;
  message: string;
  variant: ToastVariant;
}

interface ConfirmOptions {
  title?: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: "danger" | "primary";
}

interface PopupContextValue {
  notify: (message: string, variant?: ToastVariant, durationMs?: number) => void;
  confirm: (opts: ConfirmOptions) => Promise<boolean>;
}

const PopupContext = createContext<PopupContextValue>({
  notify: () => {},
  confirm: async () => false,
});

export function usePopup() {
  return useContext(PopupContext);
}

export function PopupProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [confirmState, setConfirmState] = useState<{
    opts: ConfirmOptions;
    resolve: (v: boolean) => void;
  } | null>(null);

  const notify = useCallback((message: string, variant: ToastVariant = "info", durationMs = 3500) => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setToasts((prev) => [...prev, { id, message, variant }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, durationMs);
  }, []);

  const confirm = useCallback((opts: ConfirmOptions) => {
    return new Promise<boolean>((resolve) => {
      setConfirmState({ opts, resolve });
    });
  }, []);

  const handleConfirmClose = (result: boolean) => {
    if (confirmState) {
      confirmState.resolve(result);
      setConfirmState(null);
    }
  };

  return (
    <PopupContext.Provider value={{ notify, confirm }}>
      {children}

      {/* Floating Toast Notifications */}
      {toasts.length > 0 && (
        <div className="fixed top-4 right-4 z-[100] flex flex-col gap-2 max-w-sm w-full pointer-events-none px-4 sm:px-0">
          {toasts.map((t) => {
            const styles =
              t.variant === "success"
                ? "border-emerald/40 bg-carbon text-fg"
                : t.variant === "error"
                ? "border-red-500/40 bg-carbon text-red-200"
                : "border-primary/40 bg-carbon text-fg";
            const Icon =
              t.variant === "success"
                ? CheckCircle2
                : t.variant === "error"
                ? XCircle
                : Info;
            const iconColor =
              t.variant === "success"
                ? "text-emerald"
                : t.variant === "error"
                ? "text-red-400"
                : "text-primary";

            return (
              <div
                key={t.id}
                className={`pointer-events-auto flex items-start gap-2.5 p-3.5 rounded-xl border shadow-card text-xs ${styles}`}
              >
                <Icon className={`w-4 h-4 shrink-0 mt-0.5 ${iconColor}`} />
                <span className="flex-1 leading-relaxed">{t.message}</span>
                <button
                  type="button"
                  onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
                  className="text-subtle hover:text-fg shrink-0"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            );
          })}
        </div>
      )}

      {/* In-App Confirmation Popup */}
      {confirmState && (
        <div
          className="fixed inset-0 z-[110] bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => handleConfirmClose(false)}
        >
          <div
            className="bg-carbon border border-graphite rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start gap-3">
              <div
                className={`p-2 rounded-xl border shrink-0 ${
                  confirmState.opts.variant === "danger"
                    ? "bg-red-950/40 border-red-800/50 text-red-400"
                    : "bg-primary/10 border-primary/30 text-primary"
                }`}
              >
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="space-y-1">
                <h3 className="font-heading font-semibold text-sm text-fg">
                  {confirmState.opts.title || "Confirm Action"}
                </h3>
                <p className="text-xs text-muted leading-relaxed">
                  {confirmState.opts.message}
                </p>
              </div>
            </div>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-graphite">
              <button
                type="button"
                onClick={() => handleConfirmClose(false)}
                className="px-4 py-2 rounded-xl bg-slate border border-graphite text-xs text-fg hover:bg-graphite transition-colors"
              >
                {confirmState.opts.cancelLabel || "Cancel"}
              </button>
              <button
                type="button"
                onClick={() => handleConfirmClose(true)}
                className={`px-4 py-2 rounded-xl text-xs font-semibold transition-colors ${
                  confirmState.opts.variant === "danger"
                    ? "bg-red-600 hover:bg-red-500 text-white"
                    : "bg-primary hover:bg-primary-hover text-primary-foreground"
                }`}
              >
                {confirmState.opts.confirmLabel || "Confirm"}
              </button>
            </div>
          </div>
        </div>
      )}
    </PopupContext.Provider>
  );
}

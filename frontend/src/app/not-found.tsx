import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import RagifyLogo from "@/components/RagifyLogo";

export default function NotFound() {
  return (
    <div className="fixed inset-0 z-[200] overflow-y-auto min-h-screen w-full bg-obsidian flex flex-col items-center justify-center text-center px-4 py-10 space-y-5">
      <Link href="/" className="mb-2">
        <RagifyLogo size="lg" iconSize={38} />
      </Link>
      <div className="w-14 h-14 rounded-2xl bg-red-500/10 border border-red-500/20 flex items-center justify-center text-red-400 font-mono font-bold text-xl">
        404
      </div>
      <h2 className="font-heading font-bold text-2xl text-fg tracking-tight">Page Not Found</h2>
      <p className="text-sm text-muted max-w-md">
        The requested resource or page does not exist in Ragify.
      </p>
      <Link
        href="/console"
        className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-primary text-primary-foreground font-semibold text-xs transition-colors hover:bg-primary-hover mt-2 shadow-lg shadow-primary/10"
      >
        <ArrowLeft className="w-3.5 h-3.5" /> Return to Workspace
      </Link>
    </div>
  );
}

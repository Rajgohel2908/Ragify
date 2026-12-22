"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { getMe } from "@/lib/auth";

export default function LandingSessionRedirect() {
  const router = useRouter();

  useEffect(() => {
    if (typeof window !== "undefined" && new URLSearchParams(window.location.search).has("home")) {
      return;
    }
    let mounted = true;
    getMe().then((me) => {
      if (mounted && me) {
        router.replace("/console");
      }
    });
    return () => {
      mounted = false;
    };
  }, [router]);

  return null;
}

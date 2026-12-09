"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { getUser } from "@/lib/auth";
import { homeFor } from "../login/auth-flow";

export default function DashboardRedirect() {
  const router = useRouter();
  useEffect(() => {
    const user = getUser();
    if (!user) { router.replace("/login"); return; }
    router.replace(homeFor(user));
  }, [router]);
  return null;
}

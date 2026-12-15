"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

// Архив объединён с репозиторием в раздел «База работ». Старый адрес ведёт на вкладку архивов.
export default function AdminArchivePage() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/admin/repository?tab=archives");
  }, [router]);
  return null;
}

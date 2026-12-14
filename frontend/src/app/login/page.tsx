"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { AuthFlow } from "./auth-flow";

function Login() {
  const params = useSearchParams();
  return <AuthFlow next={params.get("next")} invite={params.get("invite")} />;
}

export default function LoginPage() {
  return (
    <Suspense>
      <Login />
    </Suspense>
  );
}

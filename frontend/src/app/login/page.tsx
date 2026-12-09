"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { AuthFlow } from "./auth-flow";

function Login() {
  const params = useSearchParams();
  return <AuthFlow mode="login" next={params.get("next")} />;
}

export default function LoginPage() {
  return (
    <Suspense>
      <Login />
    </Suspense>
  );
}

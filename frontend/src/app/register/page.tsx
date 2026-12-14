"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { AuthFlow } from "../login/auth-flow";

function Register() {
  const params = useSearchParams();
  return <AuthFlow next={params.get("next")} invite={params.get("invite")} />;
}

export default function RegisterPage() {
  return (
    <Suspense>
      <Register />
    </Suspense>
  );
}

"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { AuthFlow, type AccountType } from "../login/auth-flow";

const TYPES: AccountType[] = ["individual", "teacher", "org", "developer"];

function Register() {
  const params = useSearchParams();
  const raw = params.get("type");
  const type = TYPES.includes(raw as AccountType) ? (raw as AccountType) : null;
  return <AuthFlow mode="register" initialType={type} next={params.get("next")} invite={params.get("invite")} />;
}

export default function RegisterPage() {
  return (
    <Suspense>
      <Register />
    </Suspense>
  );
}

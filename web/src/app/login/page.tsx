import type { Metadata } from "next";
import { LoginForm } from "@/components/login-form";

export const metadata: Metadata = { title: "Sign in · Vendor Evidence Desk" };

export default function LoginPage() {
  return (
    <div className="mx-auto max-w-lg space-y-6 py-6">
      <div>
        <h1 className="text-2xl font-semibold">Sign in</h1>
        <p className="mt-1 text-muted">
          Each team has its own vendor pages, answers and change history. Pick a demo account to see one.
        </p>
      </div>
      <LoginForm />
    </div>
  );
}

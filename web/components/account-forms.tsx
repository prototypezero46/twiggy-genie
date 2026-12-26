"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/client";
import type { Me } from "@/lib/types";
import { Form } from "./form";
import { Field, ProfileFields, readProfile } from "./profile-fields";

function Credentials({ isNew }: { isNew: boolean }) {
  return (
    <>
      <Field label="Email">
        <input className="field" name="email" type="email" autoComplete="email" required />
      </Field>
      <Field label={isNew ? "Password (8 characters or more)" : "Password"}>
        <input
          className="field" name="password" type="password" required minLength={isNew ? 8 : undefined}
          autoComplete={isNew ? "new-password" : "current-password"}
        />
      </Field>
    </>
  );
}

const credentials = (form: FormData) => ({ email: String(form.get("email")).trim(), password: String(form.get("password")) });

export function LogInForm() {
  const router = useRouter();
  return (
    <>
      <Form submit="Log in" action={async (form) => {
        await api("/api/auth/login", "POST", credentials(form));
        router.replace("/");
        router.refresh();
      }}>
        <Credentials isNew={false} />
      </Form>
      <p className="mt-5 text-quiet">New here? <Link className="font-medium text-leaf underline" href="/signup">Create an account</Link></p>
    </>
  );
}

export function SignUpForm() {
  const router = useRouter();
  return (
    <>
      <Form submit="Create account" action={async (form) => {
        await api("/api/auth/signup", "POST", { ...credentials(form), ...readProfile(form) });
        router.replace("/");
        router.refresh();
      }}>
        <Credentials isNew />
        <ProfileFields />
      </Form>
      <p className="mt-5 text-quiet">Have an account? <Link className="font-medium text-leaf underline" href="/login">Log in</Link></p>
    </>
  );
}

export function ProfileForm({ me }: { me: Me }) {
  const router = useRouter();
  const [saved, setSaved] = useState(false);
  return (
    <div onChange={() => setSaved(false)}>
      <Form submit="Save changes" action={async (form) => {
        await api("/api/twiggy/me", "PATCH", readProfile(form));
        setSaved(true);
        router.refresh();
      }}>
        <ProfileFields values={me} />
      </Form>
      <p role="status" className="mt-3 font-medium text-leaf">{saved && "Saved. Genie will use this from your next message."}</p>
    </div>
  );
}

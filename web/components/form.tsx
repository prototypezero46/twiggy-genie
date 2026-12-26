"use client";

import { useState } from "react";

/** A form that shows what went wrong and keeps what was typed. */
export function Form({ action, submit, children }: {
  action: (form: FormData) => Promise<void>;
  submit: string;
  children: React.ReactNode;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <form
      className="space-y-5"
      onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        setError("");
        try {
          await action(new FormData(event.currentTarget));
        } catch (cause) {
          setError((cause as Error).message);
        }
        setBusy(false);
      }}
    >
      {children}
      {error && <p role="alert" className="rounded-lg bg-alarm-soft px-3 py-2 text-alarm">{error}</p>}
      <button className="button w-full" disabled={busy}>{submit}</button>
    </form>
  );
}

"use client";

export default function ErrorPage() {
  return (
    <main className="mx-auto max-w-lg px-5 py-16">
      <h1 className="font-display text-2xl font-bold">This page didn't load</h1>
      <p className="mt-2 mb-6 text-quiet">Something went wrong on our side. Your cart and orders are safe.</p>
      <button className="button" onClick={() => window.location.reload()}>Try again</button>
    </main>
  );
}

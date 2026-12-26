import { Logo } from "./logo";

export function AccountPage({ title, intro, children }: { title: string; intro: string; children: React.ReactNode }) {
  return (
    <main className="mx-auto max-w-lg px-5 py-10">
      <div className="text-leaf"><Logo /></div>
      <h1 className="mt-8 font-display text-3xl font-bold tracking-tight">{title}</h1>
      <p className="mt-1 mb-7 text-quiet">{intro}</p>
      {children}
    </main>
  );
}

import { redirect } from "next/navigation";
import { Genie } from "@/components/genie";
import { currentUser } from "@/lib/twiggy";

export default async function Home() {
  const me = await currentUser();
  if (!me) redirect("/login");
  return <Genie me={me} />;
}

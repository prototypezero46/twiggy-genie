import Link from "next/link";
import { redirect } from "next/navigation";
import { ProfileForm } from "@/components/account-forms";
import { AccountPage } from "@/components/account-page";
import { currentUser } from "@/lib/twiggy";

export default async function ProfilePage() {
  const me = await currentUser();
  if (!me) redirect("/login");
  return (
    <AccountPage title="Your profile" intro="These rules apply to every order, whatever is said in the chat.">
      <ProfileForm me={me} />
      <Link className="mt-5 inline-block font-medium text-leaf underline" href="/">Back to Genie</Link>
    </AccountPage>
  );
}

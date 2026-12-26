import { redirect } from "next/navigation";
import { SignUpForm } from "@/components/account-forms";
import { AccountPage } from "@/components/account-page";
import { currentUser } from "@/lib/twiggy";

export default async function SignUpPage() {
  if (await currentUser()) redirect("/");
  return (
    <AccountPage title="Create your account" intro="Genie uses these details to pick food that is safe for you.">
      <SignUpForm />
    </AccountPage>
  );
}

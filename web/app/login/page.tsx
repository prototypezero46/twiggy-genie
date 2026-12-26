import { redirect } from "next/navigation";
import { LogInForm } from "@/components/account-forms";
import { AccountPage } from "@/components/account-page";
import { currentUser } from "@/lib/twiggy";

export default async function LogInPage() {
  if (await currentUser()) redirect("/");
  return <AccountPage title="Log in" intro="Tell Genie what you feel like eating."><LogInForm /></AccountPage>;
}

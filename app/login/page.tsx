import type { Metadata } from "next";
import { AuthPage } from "@/components/auth/AuthPage";

export const metadata: Metadata = { title: "Log in · MountTrave" };

export default function Page() {
  return <AuthPage initial="login" />;
}

import type { Metadata } from "next";
import { AdminPanel } from "@/components/account/AdminPanel";

export const metadata: Metadata = { title: "Admin Panel · MountTrave" };

export default function Page() {
  return <AdminPanel />;
}

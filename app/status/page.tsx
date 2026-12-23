import type { Metadata } from "next";
import { StatusPage } from "@/components/status/StatusPage";

export const metadata: Metadata = {
  title: "System status · MountTrave",
  description: "Live health, uptime, error budget and latency of the MountTrave booking platform.",
};

export default function Page() {
  return <StatusPage />;
}

import type { Metadata } from "next";
import { ArchitecturePage } from "@/components/architecture/ArchitecturePage";

export const metadata: Metadata = {
  title: "How it works · MountTrave",
  description: "How a MountTrave booking is processed, how code reaches production, how a bad release is caught, and how it runs for $0 a month.",
};

export default function Page() {
  return <ArchitecturePage />;
}

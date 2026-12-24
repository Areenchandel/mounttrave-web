import type { Metadata } from "next";
import { MyBookings } from "@/components/account/MyBookings";

export const metadata: Metadata = { title: "My Bookings · MountTrave" };

export default function Page() {
  return <MyBookings />;
}

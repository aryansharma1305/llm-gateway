import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "GatewayHQ",
  description: "One API to route, control, observe, and govern LLM traffic."
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

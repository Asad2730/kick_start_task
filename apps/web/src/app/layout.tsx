import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "BookGen",
  description: "Automated book generation with human-in-the-loop gates",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

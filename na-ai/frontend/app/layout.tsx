import type { Metadata } from "next";
import "../styles/globals.css";

export const metadata: Metadata = {
  title: "NA — Indraprastha NEET Academy",
  description:
    "AI Biology Tutor with Grounded Knowledge, Voice Narration & Synchronized Digital Whiteboard",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}


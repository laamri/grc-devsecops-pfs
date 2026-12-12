import type { Metadata } from "next";
import { connection } from "next/server";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "GovernSecOps — Tableau de bord",
  description: "DevSecOps & GRC — Application de démonstration. Gestion des tâches et état des microservices.",
  icons: { icon: "/icon.svg" },
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  // Render scripts with the fresh nonce supplied by proxy.ts on this request.
  await connection();
  return (
    <html
      lang="fr"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}

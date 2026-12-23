import type { Metadata, Viewport } from "next";
import { Archivo } from "next/font/google";
import { AppShell } from "@/components/AppShell";
import "./globals.css";

const archivo = Archivo({ subsets: ["latin"], variable: "--font-archivo", axes: ["wdth"], display: "swap" });

export const metadata: Metadata = {
  title: "Skaith",
  description: "Give an AI a little money and one job: grow it.",
};

export const viewport: Viewport = { themeColor: "#0b0e0d", colorScheme: "dark" };

/**
 * Runs before anything is drawn. The Mac window has its buttons inside the page, so the page leaves room for them, and
 * the desktop app opens where it was left.
 */
const START = `(function () {
  if (/SkaithMac/.test(navigator.userAgent)) document.documentElement.dataset.window = "mac";
  if (location.search !== "?launch") return;
  var last = "/";
  try { last = localStorage.getItem("skaith.last") || "/"; } catch (e) {}
  location.replace(/^\\/(?!\\/)/.test(last) ? last : "/");
})();`;

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={archivo.variable} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: START }} />
      </head>
      <body>
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-ink focus:p-2 focus:text-ground">
          Skip to content
        </a>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}

import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { SessionProvider } from "@/components/session";
import { SiteHeader } from "@/components/site-header";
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
  title: { default: "Proofline: vendor answers, with proof", template: "%s · Proofline" },
  description: "Cited answers to vendor pricing and contract questions, from captured vendor pages.",
  applicationName: "Proofline",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col font-sans">
        <SessionProvider>
          <SiteHeader />
          <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-8">{children}</main>
        </SessionProvider>
        <footer className="border-t border-line py-4 text-center text-xs text-muted">
          Answers come only from captured vendor pages. Check anything marked unverified before sending it on.
        </footer>
      </body>
    </html>
  );
}

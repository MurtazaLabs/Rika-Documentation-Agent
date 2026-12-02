import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import "@fontsource-variable/inter";
import "@fontsource-variable/newsreader";
import "@fontsource-variable/jetbrains-mono";
import "./globals.css";

import { Providers } from "@/components/providers";
import { AppShell } from "@/components/shell/app-shell";

export const metadata: Metadata = {
  applicationName: "Rika",
  title: {
    default: "Rika — Project intelligence",
    template: "%s · Rika",
  },
  description:
    "Ask questions about your project and get answers with citations, entirely on your machine.",
  openGraph: {
    type: "website",
    siteName: "Rika",
    title: "Rika — Project intelligence",
    description:
      "A local-first project assistant: private file ingestion, hybrid retrieval and cited answers, all on your machine.",
  },
  other: {
    "apple-mobile-web-app-title": "Rika",
  },
};

export const viewport: Viewport = {
  themeColor: "#0a0d18",
  colorScheme: "dark",
};

// ``suppressHydrationWarning`` on <body> is for third-party mutations, not our
// own: browser extensions and antivirus web shields stamp attributes such as
// ``__processed_<uuid>__`` onto the body tag before React hydrates. The server
// HTML contains a plain <body> (verified with curl), so silencing this one
// element's attribute comparison removes a false alarm without hiding any
// markup mismatch we could actually fix.
export default function RootLayout({
  children,
}: Readonly<{
  children: ReactNode;
}>) {
  return (
    <html lang="en" data-scroll-behavior="smooth">
      <body suppressHydrationWarning>
        <Providers>
          <AppShell>{children}</AppShell>
        </Providers>
      </body>
    </html>
  );
}

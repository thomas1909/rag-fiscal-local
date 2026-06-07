import type { Metadata } from "next";
import { ThemeProvider, themeInitScript } from "@/components/theme-provider";
import { Header } from "@/components/header";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { API_BASE_URL } from "@/lib/api";
import "./globals.css";

export const metadata: Metadata = {
  title: "RAG Fiscal — Documentation fiscale française",
  description:
    "Interface web Next.js pour le RAG local sur la documentation fiscale française (DGFiP / service-public.fr). Réponse grounded en français, citations vérifiées, 100% local.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fr" className="h-full" suppressHydrationWarning>
      <head>
        {/* Pre-paint: set the right theme class before React hydrates so we
            don't flash a white screen on a dark-mode reload. */}
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body className="min-h-full antialiased">
        <ThemeProvider>
          <TooltipProvider delayDuration={150}>
            <div className="relative flex min-h-dvh flex-col">
              <Header />
              <main className="flex-1">{children}</main>
              <footer className="border-t py-6 text-center text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-1.5">
                  <span
                    className="inline-block size-1.5 rounded-full bg-success"
                    aria-hidden
                  />
                  RAG 100% local · retrieval hybride → rerank cross-encoder →
                  génération vérifiée
                </span>
                <span className="mx-2 text-border">·</span>
                <a
                  href={`${API_BASE_URL}/docs`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline-offset-4 hover:text-foreground hover:underline"
                >
                  OpenAPI FastAPI
                </a>
              </footer>
            </div>
            <Toaster />
          </TooltipProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}

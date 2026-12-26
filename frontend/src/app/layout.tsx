import type { Metadata } from "next";
import "./globals.css";
import { AuthProvider } from "@/components/AuthContext";
import { Navbar } from "@/components/Navbar";

export const metadata: Metadata = {
  title: "Twiggy Genie — AI-Powered Food Ordering",
  description:
    "Order food with natural language, deterministic safety guardrails, explicit confirmation, and authenticated MCP integration.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen flex flex-col">
        <AuthProvider>
          <Navbar />
          <main className="flex-1">{children}</main>
          <footer className="mt-16 border-t border-stone-200 bg-white py-8 text-center text-xs text-stone-500">
            <div className="mx-auto max-w-7xl px-4">
              Twiggy Genie · India AI Open Round 2 · Demo platform with simulated payments and delivery tracking.
            </div>
          </footer>
        </AuthProvider>
      </body>
    </html>
  );
}

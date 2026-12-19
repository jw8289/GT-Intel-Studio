import type { Metadata } from "next";
import { Barlow, Barlow_Semi_Condensed } from "next/font/google";
import "./globals.css";

const barlow = Barlow({
  weight: ["300", "400", "500", "600", "700", "800"],
  subsets: ["latin"],
  variable: "--font-barlow",
  display: "swap",
});

const barlowSemi = Barlow_Semi_Condensed({
  weight: ["400", "500", "600", "700", "800"],
  subsets: ["latin"],
  variable: "--font-barlow-semi",
  display: "swap",
});

export const metadata: Metadata = {
  title: "GT Intel Studio · Autonomous Documentary Production",
  description:
    "Autonomous automotive engineering documentary production platform for the GT Intel Factory Archive.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-GB" className={`dark ${barlow.variable} ${barlowSemi.variable}`}>
      <body className="font-sans antialiased bg-[#0C0C0E] text-[#F5F5F7] selection:bg-[#C8102E]/25">
        {children}
      </body>
    </html>
  );
}

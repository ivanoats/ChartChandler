import type { Metadata } from "next";
import "@fontsource-variable/newsreader/standard.css";
import "@fontsource-variable/dm-sans";
import "./globals.css";
import { Footer, Header } from "./navigation";

export const metadata: Metadata = {
  metadataBase: new URL("https://chartchandler.netlify.app"),
  title: {
    default: "ChartChandler — Open-source cartography for print and web",
    template: "%s | ChartChandler",
  },
  description:
    "Explore interactive maps, plan a print or web map locally, and work with a cartographer on custom maps and GIS workflows.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Header />
        <main id="main">{children}</main>
        <Footer />
      </body>
    </html>
  );
}

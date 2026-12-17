import type { Metadata, Viewport } from "next";
import "./globals.css";
import { RegistroPWA } from "@/components/pwa";
import MarcaNaAba from "@/components/marca-na-aba";
import { ScriptDaGuarda } from "@/components/guarda-navegador";
import SinalDeVida from "@/components/sinal-de-vida";

export const metadata: Metadata = {
  // ⚠️ O nome daqui é só o ponto de partida: quem escreve o título e o ícone da
  // aba é `MarcaNaAba`, com o nome e a logo do cadastro da empresa.
  title: "Sistema de gestão",
  description: "Cadastros, fichas técnicas, compras, estoque, vendas, CMV e reservas",
  applicationName: "Sistema de gestão",
  manifest: "/manifest.webmanifest",
  icons: {
    icon: [{ url: "/favicon-32.png", sizes: "32x32", type: "image/png" }],
    apple: "/apple-touch-icon.png",
  },
  appleWebApp: { capable: true, title: "Gestão", statusBarStyle: "default" },
  other: {
    // O Next 16 emite só o nome padronizado `mobile-web-app-capable`, que o
    // Safari do iPhone só entende do iOS 17.4 em diante. Sem o nome antigo,
    // aparelho mais velho instala o ícone e abre uma aba do Safari com barra de
    // endereço, em vez da tela cheia.
    "apple-mobile-web-app-capable": "yes",
  },
};

export const viewport: Viewport = {
  themeColor: "#24503a",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR">
      <head>
        {/* 🔑 Primeiro de tudo: avisa quando o navegador é antigo demais para o sistema (guarda-navegador.tsx). */}
        <ScriptDaGuarda />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Figtree:wght@400;500;600;700;800&family=Lora:ital,wght@0,400;0,500;0,600;1,400;1,500&family=IBM+Plex+Mono:wght@400;500&family=Barlow+Condensed:wght@500;600&display=swap"
        />
      </head>
      <body>
        {children}
        <RegistroPWA />
        <MarcaNaAba />
        <SinalDeVida />
      </body>
    </html>
  );
}

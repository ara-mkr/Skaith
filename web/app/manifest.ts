import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Helix Quant Terminal",
    short_name: "Helix",
    description:
      "Self-hosted AI quant trading terminal with honest backtesting and deterministic risk controls.",
    start_url: "/",
    display: "standalone",
    background_color: "#131722",
    theme_color: "#131722",
    icons: [
      {
        src: "/icon.svg",
        sizes: "any",
        type: "image/svg+xml",
      },
    ],
  };
}

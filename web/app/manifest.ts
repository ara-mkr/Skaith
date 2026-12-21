import type { MetadataRoute } from "next";

export const dynamic = "force-static";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Helix",
    short_name: "Helix",
    description: "Test trading strategies honestly, then run them inside hard limits.",
    start_url: "/",
    display: "standalone",
    background_color: "#0f181d",
    theme_color: "#0f181d",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
  };
}

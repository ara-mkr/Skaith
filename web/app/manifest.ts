import type { MetadataRoute } from "next";

export const dynamic = "force-static";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "quAIntitative",
    short_name: "quAIntitative",
    description: "Give an AI a little money and one job: grow it.",
    start_url: "/",
    display: "standalone",
    background_color: "#0f181d",
    theme_color: "#0f181d",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
  };
}

import type { MetadataRoute } from "next";

export const dynamic = "force-static";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Skaith",
    short_name: "Skaith",
    description: "Give an AI a little money and one job: grow it.",
    start_url: "/",
    display: "standalone",
    background_color: "#0b0e0d",
    theme_color: "#0b0e0d",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
  };
}

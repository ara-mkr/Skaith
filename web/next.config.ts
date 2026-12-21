import type { NextConfig } from "next";

// HELIX_STATIC=1 builds plain files that the desktop app serves itself.
// Without it the build is a standalone Node server, used by the Docker image.
const isStatic = process.env.HELIX_STATIC === "1";

const nextConfig: NextConfig = {
  // A separate build folder, so packaging never disturbs a running dev server.
  distDir: process.env.NEXT_DIST_DIR ?? ".next",
  output: isStatic ? "export" : "standalone",
  trailingSlash: isStatic,
  images: { unoptimized: true },
  outputFileTracingRoot: process.cwd(),
  reactStrictMode: true,
  devIndicators: false,
};

export default nextConfig;

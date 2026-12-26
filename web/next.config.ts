import type { NextConfig } from "next";

function backendOrigin(): string {
  const configured = process.env.BACKEND_URL?.trim();
  if (configured) {
    return configured.replace(/\/+$/, "");
  }
  const port = process.env.BACKEND_PORT?.trim() || "8765";
  return `http://127.0.0.1:${port}`;
}

const nextConfig: NextConfig = {
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
  async rewrites() {
    return [
      {
        source: "/backend/:path*",
        destination: `${backendOrigin()}/:path*`,
      },
    ];
  },
};

export default nextConfig;

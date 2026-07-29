import type { NextConfig } from "next";
import path from "node:path";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  turbopack: {
    root: path.resolve(__dirname)
  },
  async rewrites() {
    return [
      { source: "/auth/:path*", destination: `${apiBaseUrl}/auth/:path*` },
      { source: "/orgs/:path*", destination: `${apiBaseUrl}/orgs/:path*` },
      { source: "/v1/:path*", destination: `${apiBaseUrl}/v1/:path*` },
      { source: "/health", destination: `${apiBaseUrl}/health` },
      { source: "/metrics", destination: `${apiBaseUrl}/metrics` }
    ];
  }
};

export default nextConfig;

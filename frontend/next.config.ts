import type { NextConfig } from "next";

/**
 * In development the browser talks only to Next.js (localhost:3000); API and
 * console calls are proxied to Django, so session cookies and CSRF work on a
 * single origin. In production the nginx gateway does the same routing.
 */
const BACKEND = process.env.IMBONI_BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // Tailwind CSS v4 runs as a Turbopack loader on CSS files.
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
  // Django URLs end with "/": don't let Next.js strip the slash before proxying.
  skipTrailingSlashRedirect: true,
  poweredByHeader: false,
  async rewrites() {
    return [
      { source: "/api/:path*/", destination: `${BACKEND}/api/:path*/` },
      { source: "/api/:path*", destination: `${BACKEND}/api/:path*` },
      { source: "/admin/:path*/", destination: `${BACKEND}/admin/:path*/` },
      { source: "/admin/:path*", destination: `${BACKEND}/admin/:path*` },
      { source: "/admin", destination: `${BACKEND}/admin/` },
      { source: "/static/:path*", destination: `${BACKEND}/static/:path*` },
    ];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "same-origin" },
          { key: "X-Frame-Options", value: "DENY" },
        ],
      },
    ];
  },
};

export default nextConfig;

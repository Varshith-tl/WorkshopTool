import type { NextConfig } from "next";

// The API runs on its own host in production. Proxying it under this origin is
// not a convenience: the participant session is a `__Host-` cookie with
// `SameSite=Lax`, which a browser silently withholds on a cross-site request.
// Same-origin is what makes the attendee's join survive the next page load.
//
// Unset in development, where NEXT_PUBLIC_API_URL points straight at :8000.
const API_ORIGIN = process.env.API_ORIGIN?.replace(/\/$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    if (!API_ORIGIN) return [];
    // Every route the API serves is under /api/v1 — see the router prefixes in
    // api/app/routers. Nothing in the App Router claims that path.
    return [{ source: "/api/v1/:path*", destination: `${API_ORIGIN}/api/v1/:path*` }];
  },
  async headers() {
    return [
      {
        // Generated workshop documents are served from a separate host. These
        // headers protect the *application* origin — Technical PRD §3.
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "X-Frame-Options", value: "DENY" },
        ],
      },
    ];
  },
};

export default nextConfig;

import type { NextConfig } from "next";

// On small dev machines Turbopack's cache can grow past what earlyoom tolerates;
// NEXT_TURBOPACK_MEMORY_LIMIT_MB caps it (unset = Next's default).
const turbopackMemoryLimitMb = Number(process.env.NEXT_TURBOPACK_MEMORY_LIMIT_MB || 0);

const nextConfig: NextConfig = {
  output: "standalone",
  images: { remotePatterns: [{ protocol: "http", hostname: "localhost" }, { protocol: "https", hostname: "**" }] },
  ...(turbopackMemoryLimitMb > 0
    ? { experimental: { turbopackMemoryLimit: turbopackMemoryLimitMb * 1024 * 1024 } }
    : {}),
};

export default nextConfig;

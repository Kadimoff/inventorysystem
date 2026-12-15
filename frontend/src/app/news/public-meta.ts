import type { Metadata } from "next";

/**
 * Server-side title + description for public detail pages (news, events,
 * announcements, programmes). Falls back to a generic title when the API is
 * slow or unreachable; the page itself still renders from the client query.
 */
const API_BASE = (
  process.env.API_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://localhost:7777/api/v2"
).replace(/\/$/, "");

type PublicRecord = { title?: string; name?: string; summary?: string };

export async function publicMetadata(
  path: string,
  fallback: string,
): Promise<Metadata> {
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      next: { revalidate: 60 },
      signal: AbortSignal.timeout(2500),
    });
    if (!response.ok) return { title: fallback };
    const body = (await response.json()) as { data?: PublicRecord };
    const title = body.data?.title || body.data?.name;
    if (!title) return { title: fallback };
    return {
      title,
      description: body.data?.summary || undefined,
      openGraph: {
        title,
        description: body.data?.summary || undefined,
      },
    };
  } catch {
    return { title: fallback };
  }
}

import type { Metadata } from "next";
import { TrackView } from "./track-view";

type Props = { params: Promise<{ token: string }> };

export const metadata: Metadata = {
  title: "Müraciətin izlənməsi",
  // the link is personal: keep it out of search engines and referrers
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default async function TrackPage({ params }: Props) {
  const { token } = await params;
  return <TrackView token={token} />;
}

import type { Metadata } from "next";
import { ReserveLanding } from "./reserve-landing";

export const metadata: Metadata = {
  title: "Məkan və avadanlıq rezervasiyası",
  description:
    "ADNSU–AİM İnnovasiya Mərkəzi və Prototip Dizayn Lab: avadanlıq, iş zonası və material üçün onlayn müraciət.",
};

export default function ReservePage() {
  return <ReserveLanding />;
}

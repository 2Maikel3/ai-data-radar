import { notFound } from "next/navigation";

import { TrendsView } from "@/components/TrendsView";
import { TREND_PERIODS } from "@/lib/data";

export const revalidate = 3600;
export const dynamicParams = false;

export function generateStaticParams() {
  return TREND_PERIODS.map((days) => ({ days: String(days) }));
}

export default async function TrendsPeriod({ params }: PageProps<"/tendencias/[days]">) {
  const days = Number((await params).days);
  if (!(TREND_PERIODS as readonly number[]).includes(days)) notFound();
  return <TrendsView days={days} />;
}

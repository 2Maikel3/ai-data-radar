import { notFound } from "next/navigation";

import { DigestView } from "@/components/DigestView";
import { WEEK_NAME } from "@/lib/data";

export const revalidate = 3600;

export default async function DigestWeek({ params }: PageProps<"/digest/[week]">) {
  const { week } = await params;
  if (!WEEK_NAME.test(week)) notFound();
  return <DigestView name={week} />;
}

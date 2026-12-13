import { notFound } from "next/navigation";

import { FeedView } from "@/components/FeedView";
import { CONTENT_TYPES, parsePage, parseType } from "@/lib/data";

export const revalidate = 3600;

export function generateStaticParams() {
  return CONTENT_TYPES.map((type) => ({ type, page: "1" }));
}

export default async function FeedPage({ params }: PageProps<"/f/[type]/[page]">) {
  const { type: rawType, page: rawPage } = await params;
  const type = parseType(rawType);
  const page = parsePage(rawPage);
  if (!type || !page) notFound();
  return <FeedView type={type} page={page} />;
}

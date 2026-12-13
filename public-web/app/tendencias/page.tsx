import { TrendsView } from "@/components/TrendsView";

export const revalidate = 3600;

export default function TrendsPage() {
  return <TrendsView days={7} />;
}

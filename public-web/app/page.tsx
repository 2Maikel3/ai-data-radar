import { FeedView } from "@/components/FeedView";

export const revalidate = 3600;

export default function Home() {
  return <FeedView type="todo" page={1} />;
}

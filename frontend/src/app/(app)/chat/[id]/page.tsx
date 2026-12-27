import { Thread } from "@/components/chat/Thread";

export default async function ConversationPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Thread key={id} id={id} />;
}

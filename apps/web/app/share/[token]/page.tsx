// app/share/[token]/page.tsx
import { PublicShareViewer } from '@/components/preview/PublicShareViewer';

export default async function PublicSharePage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;
  return <PublicShareViewer token={token} />;
}

// app/(preview)/layout.tsx
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'ForgeUI Preview',
  description: 'Headless Sandpack Preview',
};

export default function PreviewLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="fixed inset-0 w-screen h-screen overflow-hidden bg-slate-950 m-0 p-0">
      {children}
    </div>
  );
}

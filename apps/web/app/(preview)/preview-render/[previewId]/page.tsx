// app/(preview)/preview-render/[previewId]/page.tsx
import { getPreview } from '@/lib/previewStore';
import PreviewClientWrapper from '@/components/preview/PreviewClientWrapper';

interface PreviewPageProps {
  params: Promise<{
    previewId: string;
  }>;
  searchParams?: Promise<{
    route?: string;
    viewMode?: 'desktop' | 'mobile';
    headless?: string;
  }>;
}

export default async function PreviewRenderPage({ params, searchParams }: PreviewPageProps) {
  const { previewId } = await params;
  const resolvedSearchParams = searchParams ? await searchParams : undefined;
  const session = getPreview(previewId);

  const route = resolvedSearchParams?.route;
  const viewMode = resolvedSearchParams?.viewMode;
  const isHeadless = resolvedSearchParams?.headless === 'true';

  return (
    <>
      <script
        dangerouslySetInnerHTML={{
          __html: `
            window.__PREVIEW_STATUS__ = "BOOTING";
            window.__PREVIEW_ERROR__ = null;
          `,
        }}
      />
      <PreviewClientWrapper
        previewId={previewId}
        files={session?.files}
        dependencies={session?.dependencies}
        currentRoute={route}
        viewMode={viewMode}
        headless={isHeadless}
      />
    </>
  );
}

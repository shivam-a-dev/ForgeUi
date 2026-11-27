// app/api/preview/[previewId]/route.ts
import { NextResponse } from 'next/server';
import { getPreview } from '@/lib/previewStore';

export async function GET(
  request: Request,
  { params }: { params: Promise<{ previewId: string }> }
) {
  try {
    const { previewId } = await params;
    if (!previewId) {
      return NextResponse.json({ error: 'previewId is required' }, { status: 400 });
    }

    const session = getPreview(previewId);
    if (!session) {
      return NextResponse.json(
        { error: 'Preview session not found or expired' },
        { status: 404 }
      );
    }

    return NextResponse.json(
      {
        previewId,
        files: session.files,
        dependencies: session.dependencies,
        createdAt: session.createdAt,
      },
      { status: 200 }
    );
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : 'Internal server error';
    return NextResponse.json({ error: message }, { status: 500 });
  }
}

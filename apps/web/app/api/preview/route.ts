// app/api/preview/route.ts
import { NextResponse } from 'next/server';
import { createPreview } from '@/lib/previewStore';

export async function POST(request: Request) {
  try {
    const body = await request.json();
    const { previewId: customId, files, dependencies = {}, reactCode } = body;

    let projectFiles: Record<string, string> = {};

    if (files && typeof files === 'object' && Object.keys(files).length > 0) {
      projectFiles = files;
    } else if (reactCode && typeof reactCode === 'string') {
      projectFiles = {
        'src/App.tsx': reactCode,
      };
    } else {
      return NextResponse.json(
        { error: 'Either files (Record<string, string>) or reactCode (string) is required' },
        { status: 400 }
      );
    }

    const previewId = customId || crypto.randomUUID();
    createPreview(previewId, projectFiles, dependencies);

    return NextResponse.json({ previewId }, { status: 200 });
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : 'Invalid request';
    return NextResponse.json({ error: message }, { status: 500 });
  }
}

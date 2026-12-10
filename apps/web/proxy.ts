// middleware.ts
import { createServerClient } from '@supabase/ssr'
import { NextResponse, NextRequest } from 'next/server'

export async function proxy(request: NextRequest) {
  let response = NextResponse.next({ request })

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll()
        },
        setAll(cookiesToSet) {
          cookiesToSet.forEach(({ name, value }) => request.cookies.set(name, value))
          response = NextResponse.next({ request })
          cookiesToSet.forEach(({ name, value, options }) => response.cookies.set(name, value, options))
        },
      },
    }
  )

  const { data: { user } } = await supabase.auth.getUser()

  // Protect studio/project routes; keep public product page (/), login, auth callback, and preview endpoints open
  const pathname = request.nextUrl.pathname
  const isPublicRoute =
    pathname === '/' ||
    pathname.startsWith('/login') ||
    pathname.startsWith('/auth') ||
    pathname.startsWith('/share') ||
    pathname.startsWith('/api/preview') ||
    pathname.startsWith('/preview-render')

  if (!user && !isPublicRoute) {
    // For background prefetch requests, return 204 No Content to prevent client router retry loops
    if (request.headers.get('next-router-prefetch') || request.headers.get('purpose') === 'prefetch') {
      return new NextResponse(null, { status: 204 })
    }
    const loginUrl = new URL('/login', request.url)
    const nextTarget = `${pathname}${request.nextUrl.search}`
    if (nextTarget && nextTarget.startsWith('/')) {
      loginUrl.searchParams.set('next', nextTarget)
    }
    return NextResponse.redirect(loginUrl)
  }

  return response
}

export default proxy

export const config = {
  matcher: ['/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)'],
}
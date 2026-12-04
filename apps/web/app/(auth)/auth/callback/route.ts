// app/auth/callback/route.ts
import { NextResponse } from 'next/server'
import { createSupabaseServerClient } from '@/lib/supabase/server'

export async function GET(request: Request) {
  const requestUrl = new URL(request.url)
  const code = requestUrl.searchParams.get('code')
  const errorParam = requestUrl.searchParams.get('error_description') || requestUrl.searchParams.get('error')
  const rawNext = requestUrl.searchParams.get('next') || '/studio'
  // Allow only safe internal relative redirect paths (e.g. /studio, /project/..., /invite/<token>)
  const safeNext = rawNext.startsWith('/') && !rawNext.startsWith('//') ? rawNext : '/studio'

  if (errorParam) {
    return NextResponse.redirect(`${requestUrl.origin}/login?error=${encodeURIComponent(errorParam)}`)
  }

  if (code) {
    const supabase = await createSupabaseServerClient()
    const { error } = await supabase.auth.exchangeCodeForSession(code)
    if (error) {
      console.error('Auth callback exchangeCodeForSession error:', error)
      return NextResponse.redirect(`${requestUrl.origin}/login?error=${encodeURIComponent(error.message)}`)
    }
  }

  return NextResponse.redirect(`${requestUrl.origin}${safeNext}`)
}
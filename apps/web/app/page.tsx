// app/page.tsx
import { createSupabaseServerClient } from '@/lib/supabase/server';
import { ProductLandingPage } from '@/components/marketing/ProductLandingPage';

export default async function HomePage() {
  let isAuthenticated = false;

  try {
    const supabase = await createSupabaseServerClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();
    isAuthenticated = Boolean(user);
  } catch {
    isAuthenticated = false;
  }

  return <ProductLandingPage isAuthenticated={isAuthenticated} />;
}

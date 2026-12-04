export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-[#090B10] text-[#F8FAFC] overflow-x-clip">
      {children}
    </div>
  );
}

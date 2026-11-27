// app/(auth)/auth/preview-demo/page.tsx
'use client';

import * as React from 'react';
import ChatWorkspace from '@/components/chat/ChatWorkspace';
import { useGenerationStore } from '@/store/generationStore';

const SAMPLE_CODE = `import React, { useState } from 'react';
import { 
  Activity, 
  ArrowUpRight, 
  CreditCard, 
  DollarSign, 
  Users, 
  TrendingUp,
  Search,
  Bell
} from 'lucide-react';

export default function AnalyticsDashboard() {
  const [timeRange, setTimeRange] = useState('7d');

  const stats = [
    { name: 'Total Revenue', value: '$45,231.89', change: '+20.1%', icon: DollarSign },
    { name: 'Active Subscriptions', value: '+2,350', change: '+180.1%', icon: Users },
    { name: 'Sales Completed', value: '+12,234', change: '+19%', icon: CreditCard },
    { name: 'Active Now', value: '+573', change: '+201', icon: Activity },
  ];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 p-8 font-sans">
      <header className="flex items-center justify-between pb-8 border-b border-slate-800">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Analytics Overview</h1>
          <p className="text-sm text-slate-400 mt-1">Real-time metrics and financial performance.</p>
        </div>
        <div className="flex items-center gap-3">
          <button className="px-3 py-1.5 text-xs font-medium rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700">
            Export Report
          </button>
          <button className="px-3 py-1.5 text-xs font-medium rounded-lg bg-blue-600 hover:bg-blue-500 text-white">
            Create Project
          </button>
        </div>
      </header>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mt-8">
        {stats.map((stat) => {
          const Icon = stat.icon;
          return (
            <div key={stat.name} className="p-6 rounded-2xl bg-slate-900 border border-slate-800 hover:border-slate-700 transition-all">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-400">{stat.name}</span>
                <Icon size={16} className="text-slate-400" />
              </div>
              <div className="mt-4 flex items-baseline justify-between">
                <span className="text-2xl font-bold tracking-tight">{stat.value}</span>
                <span className="text-xs font-semibold text-emerald-400 flex items-center gap-0.5">
                  <ArrowUpRight size={12} />
                  {stat.change}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
`;

export default function PreviewDemoPage() {
  React.useEffect(() => {
    // Populate store with sample code for demo
    useGenerationStore.getState().setArtifacts('demo-project', {
      reactCode: SAMPLE_CODE,
    });
  }, []);

  return (
    <div className="h-screen w-full bg-slate-950">
      <ChatWorkspace projectId="demo-project" projectTitle="Analytics Dashboard Demo" />
    </div>
  );
}

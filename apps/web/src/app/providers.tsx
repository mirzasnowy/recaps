'use client';

import React from 'react';
import { reportFailure } from '@/lib/report-failure';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { isUnauthorized } from '@/lib/errors';

export default function Providers({ children }: { children: React.ReactNode }) {
  React.useEffect(() => {
    const runtime = () => reportFailure('runtime');
    const promise = () => reportFailure('promise');
    window.addEventListener('error', runtime);
    window.addEventListener('unhandledrejection', promise);
    return () => {
      window.removeEventListener('error', runtime);
      window.removeEventListener('unhandledrejection', promise);
    };
  }, []);
  const [client] = React.useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 15_000,
            retry: (count, err) => !isUnauthorized(err) && count < 2,
            refetchOnWindowFocus: false,
          },
          mutations: { retry: false },
        },
      }),
  );
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

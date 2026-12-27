"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { ApiError, loadChecks } from "@/lib/api/client";
import { isSignedOut } from "@/lib/api/errors";
import { onSessionEvent, reportSession } from "@/lib/auth/sessionEvents";
import { forgetAllStreams } from "@/lib/chat/streams";

export function createQueryClient(): QueryClient {
  const onError = (error: unknown) => {
    if (isSignedOut(error)) reportSession("ended");
  };
  return new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        // Only a lost connection is worth trying again without asking. Every other answer is final.
        retry: (count, error) => count < 2 && error instanceof ApiError && (error.status === 0 || error.status === 502),
      },
    },
  });
}

/** For every page that needs an account. Private data lives in here and is thrown away with the session. */
export function AppProviders({ children }: { children: ReactNode }) {
  const [client] = useState(createQueryClient);
  const router = useRouter();
  const pathname = usePathname();
  const here = useRef(pathname);
  useEffect(() => {
    here.current = pathname;
  }, [pathname]);

  useEffect(() => {
    loadChecks().catch(() => undefined);
  }, []);

  useEffect(
    () =>
      onSessionEvent((event) => {
        forgetAllStreams();
        client.clear();
        router.replace(event === "signedOut" ? "/" : `/login?ended=1&next=${encodeURIComponent(here.current)}`);
      }),
    [client, router],
  );
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

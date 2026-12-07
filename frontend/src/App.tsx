import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { api } from "./api/client";
import { AppShell } from "./components/AppShell";
import { AuthPage } from "./pages/AuthPage";
import { FeedPage } from "./pages/FeedPage";
import { ProfilePage } from "./pages/ProfilePage";
import { SystemPage } from "./pages/SystemPage";
import { TrackerPage } from "./pages/TrackerPage";

export function JobRadarRoutes() {
  const meQuery = useQuery({
    queryKey: ["auth", "me"],
    queryFn: api.getMe,
    retry: false,
  });

  if (meQuery.isLoading) {
    return (
      <div className="min-h-screen nothing-grid flex items-center justify-center font-mono text-xs uppercase tracking-[0.2em] text-neutral-400">
        INITIALIZING WORKSPACE...
      </div>
    );
  }

  if (meQuery.isError || !meQuery.data) {
    return (
      <Routes>
        <Route
          path="*"
          element={<AuthPage onAuthenticated={() => void meQuery.refetch()} />}
        />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route
        element={
          <AppShell
            user={meQuery.data}
            onSignedOut={() => void meQuery.refetch()}
          />
        }
      >
        <Route path="/" element={<Navigate to="/jobs" replace />} />
        <Route path="/jobs" element={<FeedPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/tracker" element={<TrackerPage />} />
        <Route path="/system" element={<SystemPage />} />
        {/* Backwards-compatible redirects from previous 8-tab paths */}
        <Route path="/feed" element={<Navigate to="/jobs" replace />} />
        <Route path="/presets" element={<Navigate to="/jobs" replace />} />
        <Route path="/resumes" element={<Navigate to="/profile" replace />} />
        <Route path="/alerts" element={<Navigate to="/tracker" replace />} />
        <Route path="/usage" element={<Navigate to="/system" replace />} />
        <Route path="/providers" element={<Navigate to="/system" replace />} />
        <Route path="*" element={<Navigate to="/jobs" replace />} />
      </Route>
    </Routes>
  );
}

const rootQueryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={rootQueryClient}>
      <BrowserRouter>
        <JobRadarRoutes />
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;

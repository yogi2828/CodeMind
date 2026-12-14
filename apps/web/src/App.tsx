import React from "react";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { api } from "@/lib/api";
import { ThemeProvider } from "@/lib/theme";
import { AppShell } from "@/components/AppShell";
import { LoadingState } from "@/components/EmptyAndErrorStates";
import { LandingPage } from "@/features/auth/LandingPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { OnboardingPage } from "@/features/auth/OnboardingPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { CodeMindIdePage } from "@/features/ide/CodeMindIdePage";
import { RepositoriesPage } from "@/features/repositories/RepositoriesPage";
import { RepositoryDetailPage } from "@/features/repositories/RepositoryDetailPage";
import { NewTaskPage } from "@/features/tasks/NewTaskPage";
import { TasksHistoryPage } from "@/features/tasks/TasksHistoryPage";
import { TaskWorkspacePage } from "@/features/tasks/TaskWorkspacePage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { AdminOperationsPage } from "@/features/settings/AdminOperationsPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 10_000,
    },
  },
});

const ProtectedShell: React.FC = () => {
  const authQuery = useQuery({ queryKey: ["authMe"], queryFn: api.authMe });
  if (authQuery.isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-950 p-6">
        <LoadingState label="Checking session..." />
      </div>
    );
  }
  if (!authQuery.data?.authenticated || !authQuery.data.user) {
    return <Navigate to="/login" replace />;
  }
  return <AppShell user={authQuery.data.user} />;
};

export const AppRoutes: React.FC = () => (
  <Routes>
    <Route path="/" element={<LandingPage />} />
    <Route path="/login" element={<LoginPage />} />
    <Route element={<ProtectedShell />}>
      <Route path="/onboarding" element={<OnboardingPage />} />
      <Route path="/dashboard" element={<DashboardPage />} />
      <Route path="/repositories" element={<RepositoriesPage />} />
      <Route path="/repositories/:id" element={<RepositoryDetailPage />} />
      <Route path="/repositories/:id/ide" element={<CodeMindIdePage />} />
      <Route path="/tasks" element={<TasksHistoryPage />} />
      <Route path="/tasks/new" element={<NewTaskPage />} />
      <Route path="/tasks/:id" element={<TaskWorkspacePage />} />
      <Route path="/settings" element={<SettingsPage />} />
      <Route path="/admin" element={<AdminOperationsPage />} />
    </Route>
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>
);

export const App: React.FC = () => (
  <ThemeProvider>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </QueryClientProvider>
  </ThemeProvider>
);

export default App;

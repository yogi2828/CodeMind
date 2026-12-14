import React, { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Bot,
  FolderGit2,
  LayoutDashboard,
  ListTodo,
  LogOut,
  Menu,
  Palette,
  Plus,
  Search,
  Server,
  Settings,
  ShieldAlert,
  X,
} from "lucide-react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { UI_THEMES, useTheme } from "@/lib/theme";
import type { User } from "@/lib/types";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { to: "/repositories", label: "Repositories", icon: FolderGit2 },
  { to: "/tasks", label: "Tasks", icon: ListTodo },
  { to: "/onboarding", label: "Onboarding", icon: Bot },
  { to: "/settings", label: "Settings", icon: Settings },
  { to: "/admin", label: "Operations", icon: Activity },
];

export const AppShell: React.FC<{ user: User }> = ({ user }) => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { theme, resolvedMode, setTheme, currentMeta } = useTheme();
  const [themeMenuOpen, setThemeMenuOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [quickQuery, setQuickQuery] = useState("");
  const searchInputRef = useRef<HTMLInputElement | null>(null);

  const readyQuery = useQuery({
    queryKey: ["ready"],
    queryFn: api.ready,
    refetchInterval: 30_000,
  });
  const reposQuery = useQuery({ queryKey: ["repositories"], queryFn: api.listRepos });
  const tasksQuery = useQuery({ queryKey: ["tasks"], queryFn: () => api.listTasks() });

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const handleLogout = async () => {
    await api.logout();
    await queryClient.invalidateQueries({ queryKey: ["authMe"] });
    navigate("/login");
  };

  const qLower = quickQuery.trim().toLowerCase();
  const matchedRepos = qLower
    ? (reposQuery.data?.items ?? []).filter((r) => r.full_name.toLowerCase().includes(qLower)).slice(0, 4)
    : [];
  const matchedTasks = qLower
    ? (tasksQuery.data?.items ?? []).filter((t) => t.title.toLowerCase().includes(qLower)).slice(0, 4)
    : [];

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <aside className="hidden w-60 shrink-0 flex-col border-r border-slate-800/80 bg-slate-900/70 md:flex">
        <div className="flex h-14 items-center gap-2.5 border-b border-slate-800/80 px-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 font-mono text-sm font-bold text-white">
            CM
          </div>
          <div>
            <Link to="/dashboard" className="text-sm font-semibold tracking-tight text-slate-100">
              CodeMind
            </Link>
            <p className="text-[11px] text-slate-400">Autonomous Engineer</p>
          </div>
        </div>

        <div className="p-3">
          <Link
            to="/tasks/new"
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
          >
            <Plus className="h-4 w-4" />
            New Task
          </Link>
        </div>

        <nav className="flex-1 space-y-1 px-2 py-2" aria-label="Main navigation">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium transition-colors ${
                  isActive
                    ? "bg-indigo-600/20 text-indigo-300"
                    : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-200"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-800/80 p-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="truncate font-medium text-slate-200">{user.display_name}</span>
            <button
              type="button"
              onClick={handleLogout}
              title="Sign out"
              className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-200"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
          <p className="truncate text-[11px] text-slate-500">{user.email}</p>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileNavOpen ? (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="fixed inset-0 bg-slate-950/75" onClick={() => setMobileNavOpen(false)} />
          <div className="relative z-10 flex w-64 flex-col border-r border-slate-800 bg-slate-900 p-4">
            <div className="mb-4 flex items-center justify-between">
              <span className="font-mono text-sm font-bold text-indigo-300">CodeMind</span>
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setMobileNavOpen(false)}
                className="rounded-md p-1 text-slate-400 hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <Link
              to="/tasks/new"
              onClick={() => setMobileNavOpen(false)}
              className="mb-3 flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white"
            >
              <Plus className="h-4 w-4" /> New Task
            </Link>
            <nav className="flex-1 space-y-1">
              {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={() => setMobileNavOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium ${
                      isActive ? "bg-indigo-600/20 text-indigo-300" : "text-slate-300 hover:bg-slate-800"
                    }`
                  }
                >
                  <Icon className="h-4 w-4" />
                  {label}
                </NavLink>
              ))}
            </nav>
            <button
              type="button"
              onClick={handleLogout}
              className="mt-4 flex items-center gap-2 rounded-lg border border-slate-800 px-3 py-2 text-xs text-slate-300"
            >
              <LogOut className="h-4 w-4" /> Sign out
            </button>
          </div>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between gap-3 border-b border-slate-800/80 bg-slate-900/40 px-4 md:px-6">
          <div className="flex items-center gap-2 md:hidden">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setMobileNavOpen(true)}
              className="rounded-lg border border-slate-800 bg-slate-900 p-1.5 text-slate-300"
            >
              <Menu className="h-4 w-4" />
            </button>
            <Link to="/dashboard" className="font-mono text-sm font-bold text-indigo-400">
              CodeMind
            </Link>
          </div>

          <div className="hidden items-center gap-2.5 text-xs lg:flex">
            <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-800 bg-slate-900 px-2.5 py-1 text-slate-300">
              <Server className="h-3.5 w-3.5 text-emerald-400" />
              API: {readyQuery.data?.status ?? "checking"}
            </span>
            {readyQuery.data?.sandbox_unsafe ? (
              <span
                title="LocalUnsafeSandbox runs commands directly as a local subprocess without container isolation."
                className="inline-flex items-center gap-1.5 rounded-md border border-amber-700/60 bg-amber-950/50 px-2.5 py-1 text-amber-300"
              >
                <ShieldAlert className="h-3.5 w-3.5" />
                Sandbox: Local Unsafe
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-800 bg-slate-900 px-2.5 py-1 text-slate-300">
                Sandbox: {readyQuery.data?.sandbox_provider ?? "..."}
              </span>
            )}
          </div>

          {/* Quick Jump Search */}
          <div className="relative flex-1 max-w-xs">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
            <input
              ref={searchInputRef}
              value={quickQuery}
              onChange={(e) => setQuickQuery(e.target.value)}
              placeholder="Jump to repo or task (Ctrl+K)..."
              aria-label="Quick search repositories and tasks"
              className="w-full rounded-lg border border-slate-800 bg-slate-950/70 py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
            />
            {qLower && (matchedRepos.length > 0 || matchedTasks.length > 0) ? (
              <div className="absolute left-0 right-0 top-9 z-40 rounded-xl border border-slate-800 bg-slate-900 p-2 shadow-2xl text-xs">
                {matchedRepos.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => {
                      setQuickQuery("");
                      navigate(`/repositories/${r.id}`);
                    }}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-slate-200 hover:bg-slate-800"
                  >
                    <FolderGit2 className="h-3.5 w-3.5 text-indigo-400" />
                    <span className="truncate">{r.full_name}</span>
                  </button>
                ))}
                {matchedTasks.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => {
                      setQuickQuery("");
                      navigate(`/tasks/${t.id}`);
                    }}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-slate-200 hover:bg-slate-800"
                  >
                    <ListTodo className="h-3.5 w-3.5 text-emerald-400" />
                    <span className="truncate">{t.title}</span>
                  </button>
                ))}
              </div>
            ) : null}
          </div>

          {/* Theme Switcher */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setThemeMenuOpen((prev) => !prev)}
              aria-label="Toggle theme"
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
            >
              <Palette className="h-3.5 w-3.5 text-indigo-400" />
              <span className="hidden sm:inline">
                {theme === "system" ? `System (${resolvedMode})` : currentMeta.name}
              </span>
            </button>

            {themeMenuOpen ? (
              <div
                role="menu"
                aria-label="Select UI theme"
                className="absolute right-0 top-10 z-50 w-60 rounded-xl border border-slate-800 bg-slate-900 p-1.5 shadow-2xl"
              >
                {UI_THEMES.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setTheme(item.id);
                      setThemeMenuOpen(false);
                    }}
                    className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-xs ${
                      theme === item.id
                        ? "bg-indigo-600/20 font-semibold text-indigo-300"
                        : "text-slate-300 hover:bg-slate-800"
                    }`}
                  >
                    <div>
                      <div>{item.name}</div>
                      <div className="text-[10px] text-slate-400">
                        {item.mode === "auto" ? `auto (now ${resolvedMode})` : `${item.mode} mode`}
                      </div>
                    </div>
                    <div className="flex items-center gap-1">
                      {item.swatches.map((hex) => (
                        <span
                          key={hex}
                          className="h-3 w-3 rounded-full border border-slate-700"
                          style={{ backgroundColor: hex }}
                        />
                      ))}
                    </div>
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        </header>

        <main className="flex-1 p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
};

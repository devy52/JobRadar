import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Briefcase, Kanban, LogOut, RefreshCw, Settings, User } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { api } from "../api/client";
import type { UserResponse } from "../api/types";

interface AppShellProps {
  user: UserResponse;
  onSignedOut: () => void;
}

const PRIMARY_NAV = [
  { to: "/jobs", label: "Jobs", icon: Briefcase },
  { to: "/profile", label: "Profile", icon: User },
  { to: "/tracker", label: "Tracker", icon: Kanban },
];

export function AppShell({ user, onSignedOut }: AppShellProps) {
  const queryClient = useQueryClient();
  const inboxQuery = useQuery({
    queryKey: ["alerts", "inbox"],
    queryFn: api.getAlertInbox,
  });
  const unreadCount = inboxQuery.data?.unread_count ?? 0;

  async function handleLogout() {
    try {
      await api.logout();
    } finally {
      queryClient.clear();
      onSignedOut();
    }
  }

  return (
    <div className="min-h-screen nothing-grid flex flex-col md:flex-row text-neutral-100">
      <aside className="w-full md:w-64 bg-[#0A0A0A] border-b md:border-b-0 md:border-r border-[#242424] flex flex-col justify-between shrink-0">
        <div>
          <div className="px-5 py-5 border-b border-[#242424]">
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full bg-[#D71921] inline-block" />
              <div className="font-ndot text-2xl tracking-wider text-white uppercase">Job Radar</div>
            </div>
          </div>

          <nav className="px-3 py-4 space-y-1.5" aria-label="Primary Navigation">
            {PRIMARY_NAV.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `flex items-center justify-between px-4 py-2.5 rounded-full font-mono text-xs uppercase tracking-wider transition ${
                    isActive
                      ? "bg-white text-black font-semibold"
                      : "text-neutral-400 hover:bg-[#161616] hover:text-white"
                  }`
                }
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="w-4 h-4" />
                  {label}
                </span>
                {to === "/tracker" && unreadCount > 0 && (
                  <span className="bg-[#D71921] text-white text-[10px] font-bold px-2 py-0.5 rounded-full">
                    {unreadCount}
                  </span>
                )}
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="px-3 py-4 border-t border-[#242424]">
          <NavLink
            to="/system"
            className={({ isActive }) =>
              `flex items-center justify-between px-4 py-2.5 rounded-full font-mono text-xs uppercase tracking-wider transition ${
                isActive
                  ? "bg-white text-black font-semibold"
                  : "text-neutral-400 hover:bg-[#161616] hover:text-white"
              }`
            }
          >
            <span className="flex items-center gap-2.5">
              <Settings className="w-4 h-4" />
              System
            </span>
          </NavLink>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-[#0A0A0A]/90 backdrop-blur border-b border-[#242424] px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
          <div className="font-mono text-xs text-neutral-400 uppercase tracking-wider flex items-center gap-2">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 inline-block" />
            WORKSPACE // <span className="text-white font-semibold">{user.display_name}</span>
          </div>
          <div className="flex items-center gap-3">
            <div className="text-right hidden sm:block">
              <div className="font-mono text-xs text-white">{user.display_name}</div>
              <div className="font-mono text-[11px] text-neutral-500">{user.email}</div>
            </div>
            <button
              type="button"
              onClick={() => void handleLogout()}
              className="nothing-btn-ghost inline-flex items-center gap-1.5 px-3.5 py-1.5"
            >
              <RefreshCw className="w-3 h-3" />
              Switch Account
            </button>
            <button
              type="button"
              onClick={() => void handleLogout()}
              className="nothing-btn-red inline-flex items-center gap-1.5 px-3.5 py-1.5"
            >
              <LogOut className="w-3 h-3" />
              Sign Out
            </button>
          </div>
        </header>

        <main className="flex-1 p-6 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

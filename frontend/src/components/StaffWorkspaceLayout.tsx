import { ReactNode, useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { LogOut, Menu, X } from "lucide-react";
import { fetchNotifications } from "../api/ops";
import { UserRole } from "../api/client";
import { useAuth } from "../features/auth/AuthContext";
import { useRealtimeEvents } from "../hooks/useRealtimeEvents";
import { offlineDb } from "../offline/db";

interface StaffWorkspaceLayoutProps {
  children: ReactNode;
  eventTitle?: string;
}

function formatRoleLabel(role: UserRole): string {
  switch (role) {
    case "SUPER_ADMIN":
      return "Admin";
    case "OFFICER":
      return "Officer";
    case "HELPDESK_MANAGER":
      return "Helpdesk Manager";
    case "REG_OPERATOR":
      return "Helpdesk Desk";
    case "VOLUNTEER":
      return "Volunteer";
    default:
      return role;
  }
}

export function StaffWorkspaceLayout({
  children,
  eventTitle = "Godavari Pushkaralu",
}: StaffWorkspaceLayoutProps) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [isOnline, setIsOnline] = useState(
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [pendingCount, setPendingCount] = useState(0);

  useRealtimeEvents();

  const notifQuery = useQuery({
    queryKey: ["notifications"],
    queryFn: fetchNotifications,
    enabled: Boolean(user),
  });

  useEffect(() => {
    const refreshPending = async () => {
      try {
        const items = await offlineDb.outbox.toArray();
        setPendingCount(items.filter((i) => i.sync_state === "PENDING" || i.sync_state === "CONFLICT").length);
      } catch {
        setPendingCount(0);
      }
    };
    void refreshPending();
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, [location.pathname]);

  if (!user) return null;

  const activeDesk = user.helpdesks[0];
  const deskBreadcrumb = activeDesk ? activeDesk.name : "All Desks";
  const deskCode = activeDesk ? activeDesk.code : "EVENT-WIDE";
  const deskZone = activeDesk ? activeDesk.zone : "All Gathering Zones";

  const canManageCases =
    user.role === "VOLUNTEER" ||
    user.role === "HELPDESK_MANAGER" ||
    user.role === "OFFICER" ||
    user.role === "SUPER_ADMIN";
  const canViewAnalytics =
    user.role === "HELPDESK_MANAGER" ||
    user.role === "OFFICER" ||
    user.role === "SUPER_ADMIN";
  const canViewAudit = user.role === "OFFICER" || user.role === "SUPER_ADMIN";

  const navItems: Array<{ label: string; to: string; match: (p: string) => boolean; visible: boolean }> = [
    {
      label: "Overview",
      to: "/staff",
      match: (p) => p === "/staff",
      visible: true,
    },
    {
      label: "Cases",
      to: "/staff/cases",
      match: (p) => p.startsWith("/staff/cases") || p.startsWith("/staff/reports"),
      visible: canManageCases,
    },
    {
      label: "Register family",
      to: "/staff/qr-inventory?view=register",
      match: (p) => p.startsWith("/staff/qr-inventory") && location.search.includes("register"),
      visible:
        user.role === "REG_OPERATOR" ||
        user.role === "HELPDESK_MANAGER" ||
        user.role === "OFFICER" ||
        user.role === "SUPER_ADMIN",
    },
    {
      label: "Face identification",
      to: "/staff/matches",
      match: (p) => p.startsWith("/staff/matches"),
      visible: canManageCases,
    },
    {
      label: "QR inventory",
      to: "/staff/qr-inventory",
      match: (p) => p.startsWith("/staff/qr-inventory") && !location.search.includes("register"),
      visible: true,
    },
    {
      label: "Offline queue",
      to: "/staff/sync",
      match: (p) => p.startsWith("/staff/sync"),
      visible: true,
    },
  ];

  const renderSidebarContent = () => (
    <div className="flex flex-col h-full px-4 py-6 text-white">
      <Link
        to="/staff"
        onClick={() => setMobileMenuOpen(false)}
        className="font-heading text-[22px] leading-[1.15] font-bold tracking-[-0.02em] px-2 block"
      >
        Sangam
        <br />
        Sahayak
      </Link>

      <div className="mt-7 mb-2 px-2 text-[10px] font-bold tracking-[0.08em] uppercase text-white/55">
        REUNIFICATION DESK
      </div>

      <nav className="space-y-1 flex-1" aria-label="Staff navigation">
        {navItems
          .filter((item) => item.visible)
          .map((item) => {
            const active = item.match(location.pathname);
            return (
              <Link
                key={item.label}
                to={item.to}
                onClick={() => setMobileMenuOpen(false)}
                className={`block px-3.5 py-2.5 rounded-[10px] text-[14px] font-medium transition ${
                  active
                    ? "bg-[#224A59] text-white font-semibold"
                    : "text-white/80 hover:bg-white/10 hover:text-white"
                }`}
              >
                {item.label}
              </Link>
            );
          })}

        {canViewAnalytics && (
          <Link
            to="/staff/analytics"
            onClick={() => setMobileMenuOpen(false)}
            className={`block px-3.5 py-2.5 rounded-[10px] text-[14px] font-medium transition ${
              location.pathname.startsWith("/staff/analytics")
                ? "bg-[#224A59] text-white font-semibold"
                : "text-white/65 hover:bg-white/10 hover:text-white"
            }`}
          >
            Analytics
          </Link>
        )}

        {canViewAudit && (
          <Link
            to="/staff/audit"
            onClick={() => setMobileMenuOpen(false)}
            className={`block px-3.5 py-2.5 rounded-[10px] text-[14px] font-medium transition ${
              location.pathname.startsWith("/staff/audit")
                ? "bg-[#224A59] text-white font-semibold"
                : "text-white/65 hover:bg-white/10 hover:text-white"
            }`}
          >
            Audit log
          </Link>
        )}
      </nav>

      <div className="pt-4 mt-4 border-t border-white/10 px-2 space-y-3">
        <div className="text-[12px] leading-relaxed text-white/75">
          <div className="font-semibold text-white/90 uppercase tracking-wide">{deskCode}</div>
          <div>{deskZone}</div>
        </div>

        <button
          type="button"
          onClick={async () => {
            await logout();
            navigate("/staff/login");
          }}
          className="inline-flex items-center gap-1.5 text-[12px] font-medium text-white/75 hover:text-white"
        >
          <LogOut className="w-3.5 h-3.5" aria-hidden="true" />
          Sign out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#F7F8F4] text-[#132F3B]">
      {/* Desktop Deep Navy Left Sidebar */}
      <aside className="hidden lg:block w-[224px] shrink-0 bg-[#132F3B] sticky top-0 h-screen">
        {renderSidebarContent()}
      </aside>

      {/* Mobile Sidebar Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div className="w-[240px] bg-[#132F3B] h-full shadow-xl">
            <div className="flex justify-end p-3">
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setMobileMenuOpen(false)}
                className="text-white/80 hover:text-white p-1"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="-mt-6 h-[calc(100%-2.5rem)]">{renderSidebarContent()}</div>
          </div>
          <div
            className="flex-1 bg-black/30"
            onClick={() => setMobileMenuOpen(false)}
          />
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-14 bg-white border-b border-[#EAEEEA] px-4 sm:px-7 flex items-center justify-between gap-4 sticky top-0 z-20">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-1.5 rounded-lg border border-[#DDE3DF] text-[#132F3B]"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="text-[13px] text-[#52646B] truncate">
              <span>{eventTitle}</span>
              <span className="mx-2 text-[#B8C2BD]">/</span>
              <span className="text-[#132F3B] font-medium">{deskBreadcrumb}</span>
            </div>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            {isOnline && pendingCount === 0 ? (
              <span className="px-3 py-1 rounded-lg bg-[#D9EEE5] text-[#087F70] text-[12px] font-semibold">
                Online · synced
              </span>
            ) : (
              <Link
                to="/staff/sync"
                className="px-3 py-1 rounded-lg bg-[#FFF1D9] text-[#5C4110] text-[12px] font-semibold"
              >
                {!isOnline ? `Offline · ${pendingCount} pending` : `${pendingCount} pending sync`}
              </Link>
            )}

            {(notifQuery.data?.unread_count ?? 0) > 0 && (
              <Link
                to="/notifications"
                className="px-2.5 py-1 rounded-lg bg-[#FCEBE7] text-[#A33327] text-[12px] font-semibold"
              >
                {notifQuery.data?.unread_count} alerts
              </Link>
            )}

            <span className="text-[13px] font-semibold text-[#132F3B] hidden sm:inline">
              {user.full_name} · {formatRoleLabel(user.role)}
            </span>
          </div>
        </header>

        <main className="flex-1 p-5 sm:p-7 max-w-[1160px] w-full">{children}</main>
      </div>
    </div>
  );
}

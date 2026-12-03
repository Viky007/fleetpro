import React, { useEffect, useState } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  LayoutDashboard,
  Truck,
  Users,
  UserCheck,
  CalendarClock,
  Fuel,
  Wrench,
  Wallet,
  Receipt,
  IndianRupee,
  TrendingUp,
  FileBarChart2,
  Bell,
  Settings,
  ChevronLeft,
  ChevronRight,
  Menu,
  Search,
  LogOut,
  X,
  ShieldCheck,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { api } from "../../lib/api";

interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/vehicles", label: "Vehicles", icon: Truck },
  { to: "/drivers", label: "Drivers", icon: UserCheck },
  { to: "/customers", label: "Customers", icon: Users },
  { to: "/bookings", label: "Bookings & Trips", icon: CalendarClock },
  { to: "/fuel", label: "Fuel Management", icon: Fuel },
  { to: "/maintenance", label: "Maintenance", icon: Wrench },
  { to: "/salaries", label: "Salary Management", icon: Wallet },
  { to: "/expenses", label: "Expenses", icon: Receipt },
  { to: "/payments", label: "Income & Payments", icon: IndianRupee },
  { to: "/pnl", label: "Profit & Loss", icon: TrendingUp },
  { to: "/reports", label: "Reports", icon: FileBarChart2 },
  { to: "/notifications", label: "Notifications", icon: Bell },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [searchQuery, setSearchQuery] = useState("");

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    let active = true;
    const fetchUnread = () => {
      api
        .get<{ unread_count: number }>("/notifications/unread-count")
        .then((res) => {
          if (active) setUnreadCount(res.unread_count || 0);
        })
        .catch(() => {});
    };
    fetchUnread();
    window.addEventListener("fleetpro:notifications-updated", fetchUnread);
    return () => {
      active = false;
      window.removeEventListener("fleetpro:notifications-updated", fetchUnread);
    };
  }, []);

  const currentNav =
    NAV_ITEMS.find((n) =>
      n.to === "/" ? location.pathname === "/" : location.pathname.startsWith(n.to)
    ) || NAV_ITEMS[0];

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    navigate(`/bookings?q=${encodeURIComponent(q)}`);
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const sidebarContent = (isMobile = false) => (
    <div className="flex flex-col h-full bg-white border-r border-[#E2E8F0]">
      <div className="flex items-center justify-between px-4 h-16 border-b border-[#E2E8F0] shrink-0">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="w-9 h-9 rounded-lg bg-[#2563EB] text-white flex items-center justify-center shrink-0 shadow-sm">
            <Truck className="w-5 h-5" />
          </div>
          {(!collapsed || isMobile) && (
            <div className="leading-tight truncate">
              <span className="font-bold text-base text-[#172B4D] tracking-tight block">
                FleetPro
              </span>
              <span className="text-[11px] text-[#64748B] font-medium block">
                Fleet & Profit Suite
              </span>
            </div>
          )}
        </div>
        {isMobile ? (
          <button
            onClick={() => setMobileOpen(false)}
            className="p-1.5 rounded-lg text-[#64748B] hover:bg-slate-100"
          >
            <X className="w-5 h-5" />
          </button>
        ) : (
          <button
            onClick={() => setCollapsed((c) => !c)}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden lg:flex p-1.5 rounded-lg text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB] transition-colors"
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        )}
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isNotifications = item.to === "/notifications";
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              title={collapsed && !isMobile ? item.label : undefined}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-[#2563EB] text-white shadow-sm"
                    : "text-[#475569] hover:bg-[#EFF6FF] hover:text-[#174EA6]"
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              {(!collapsed || isMobile) && (
                <span className="flex-1 truncate">{item.label}</span>
              )}
              {isNotifications && unreadCount > 0 && (!collapsed || isMobile) && (
                <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded-full bg-red-500 text-white">
                  {unreadCount}
                </span>
              )}
            </NavLink>
          );
        })}
      </nav>

      {(!collapsed || isMobile) && (
        <div className="p-3 border-t border-[#E2E8F0]">
          <div className="flex items-center gap-2.5 px-3 py-2 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
            <ShieldCheck className="w-4 h-4 text-[#2563EB] shrink-0" />
            <div className="min-w-0">
              <p className="text-xs font-semibold text-[#172B4D] truncate">
                {user?.full_name || "Owner"}
              </p>
              <p className="text-[11px] text-[#64748B] truncate">Administrator</p>
            </div>
          </div>
        </div>
      )}
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#F8FAFC]">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden lg:block shrink-0 transition-all duration-200 ${
          collapsed ? "w-[74px]" : "w-64"
        }`}
      >
        <div className="sticky top-0 h-screen">{sidebarContent(false)}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-900/40"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative w-64 max-w-[80vw] h-full z-10">
            {sidebarContent(true)}
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="sticky top-0 z-30 h-16 bg-white border-b border-[#E2E8F0] px-4 lg:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-[#E2E8F0] text-[#475569] hover:bg-[#F8FAFC]"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 text-[11px] text-[#64748B]">
                <span>FleetPro</span>
                <span>/</span>
                <span className="text-[#2563EB] font-medium truncate">
                  {currentNav.label}
                </span>
              </div>
              <h1 className="text-base lg:text-lg font-semibold text-[#172B4D] truncate">
                {currentNav.label}
              </h1>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <form onSubmit={handleSearchSubmit} className="hidden md:flex relative">
              <Search className="w-4 h-4 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search bookings, routes..."
                className="w-56 lg:w-64 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] pl-9 pr-3 py-1.5 text-sm text-[#172B4D] placeholder:text-[#94A3B8] focus:bg-white focus:border-[#2563EB] focus:outline-none"
              />
            </form>

            <button
              onClick={() => navigate("/notifications")}
              title="Notifications"
              className="relative p-2 rounded-lg border border-[#E2E8F0] text-[#475569] hover:bg-[#EFF6FF] hover:text-[#2563EB] transition-colors"
            >
              <Bell className="w-4 h-4" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-[#DC2626] text-white text-[10px] font-bold flex items-center justify-center">
                  {unreadCount > 9 ? "9+" : unreadCount}
                </span>
              )}
            </button>

            <div className="hidden sm:flex items-center gap-2 pl-2 border-l border-[#E2E8F0]">
              <div className="w-8 h-8 rounded-full bg-[#EFF6FF] text-[#2563EB] font-semibold text-xs flex items-center justify-center border border-blue-200">
                {(user?.full_name || "O")[0].toUpperCase()}
              </div>
              <div className="text-left leading-tight hidden xl:block">
                <p className="text-xs font-semibold text-[#172B4D]">
                  {user?.full_name || "Owner"}
                </p>
                <p className="text-[11px] text-[#64748B]">@{user?.username}</p>
              </div>
            </div>

            <button
              onClick={handleLogout}
              title="Sign Out"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#E2E8F0] text-xs font-medium text-[#475569] hover:bg-red-50 hover:text-[#DC2626] hover:border-red-200 transition-colors"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Logout</span>
            </button>
          </div>
        </header>

        {/* Page Body */}
        <main className="flex-1 p-4 lg:p-6 max-w-[1600px] w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}

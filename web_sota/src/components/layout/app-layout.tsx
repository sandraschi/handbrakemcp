import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { cn } from "@/common/utils";
import { LoggerPanel } from "./logger-panel";
import { Sidebar } from "./sidebar";
import { Topbar } from "./topbar";

// import { Toaster } from '@/components/ui/toaster';

interface AppLayoutProps {
  children: React.ReactNode;
}

const NARROW = window.matchMedia("(max-width: 767px)");

export function AppLayout({ children }: AppLayoutProps) {
  const [collapsed, setCollapsed] = useState(
    () => localStorage.getItem("sidebar-collapsed") === "true",
  );
  // Phones start with the icon rail; opening it there lays it over the page.
  const [narrow, setNarrow] = useState(NARROW.matches);
  const [openOnNarrow, setOpenOnNarrow] = useState(false);
  const { pathname } = useLocation();

  useEffect(() => {
    const update = () => setNarrow(NARROW.matches);
    NARROW.addEventListener("change", update);
    return () => NARROW.removeEventListener("change", update);
  }, []);

  // biome-ignore lint/correctness/useExhaustiveDependencies: close on every page change
  useEffect(() => setOpenOnNarrow(false), [pathname]);

  const handleToggle = () => {
    if (narrow) {
      setOpenOnNarrow(!openOnNarrow);
      return;
    }
    const newState = !collapsed;
    setCollapsed(newState);
    localStorage.setItem("sidebar-collapsed", String(newState));
  };

  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-50 font-sans selection:bg-emerald-500/30">
      <div className="flex flex-1 overflow-hidden pb-10">
        <div
          className={cn(
            "flex shrink-0",
            narrow && "w-16",
            narrow && openOnNarrow && "relative z-40",
          )}
        >
          <Sidebar
            collapsed={narrow ? !openOnNarrow : collapsed}
            onToggle={handleToggle}
          />
        </div>
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <Topbar />
          <main className="flex-1 overflow-y-auto p-3 scroll-smooth md:p-6">
            <div className="mx-auto max-w-7xl animate-in fade-in duration-500">
              {children}
            </div>
          </main>
        </div>
      </div>
      <LoggerPanel />
      {/* <Toaster /> */}
    </div>
  );
}

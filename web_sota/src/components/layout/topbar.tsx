"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { ExternalLink, HelpCircle, LayoutGrid } from "lucide-react";
import { APPS_CATALOG, type FleetMember } from "@/common/apps-catalog";
import { cn } from "@/common/utils";
import { useBackendStatus } from "@/lib/use-backend-status";

export function Topbar() {
  const { backendOk } = useBackendStatus();
  return (
    <header className="flex h-14 items-center justify-between border-b border-slate-800 bg-slate-950/50 px-3 backdrop-blur-xl md:px-6">
      <div className="hidden items-center gap-4 md:flex">
        <h1 className="text-sm font-medium text-slate-400">
          Navigation / <span className="text-slate-100">Control Center</span>
        </h1>
      </div>

      <div className="ml-auto flex items-center gap-2">
        {/* System Status Indicator */}
        <div
          className={cn(
            "flex items-center gap-2 whitespace-nowrap rounded-full md:mr-4 border px-3 py-1 text-xs",
            backendOk
              ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-400"
              : backendOk === false
                ? "border-red-500/30 bg-red-500/10 text-red-400"
                : "border-slate-700 text-slate-400",
          )}
        >
          <span className="h-2 w-2 rounded-full bg-current" />
          {backendOk
            ? "System Online"
            : backendOk === false
              ? "Backend offline"
              : "Connecting..."}
        </div>

        {/* Global Apps Navigation */}
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild>
            <button
              type="button"
              className="flex items-center gap-2 rounded-md border border-slate-800 bg-slate-900/50 px-3 py-1.5 text-sm text-slate-300 hover:bg-slate-800 transition-colors focus:outline-none focus:ring-2 focus:ring-slate-700"
            >
              <LayoutGrid className="h-4 w-4" />
              Apps
            </button>
          </DropdownMenu.Trigger>

          <DropdownMenu.Portal>
            <DropdownMenu.Content
              className="z-50 min-w-[220px] animate-in fade-in zoom-in-95 data-[side=bottom]:slide-in-from-top-2 rounded-md border border-slate-800 bg-slate-950 p-1 shadow-xl"
              sideOffset={5}
              align="end"
            >
              <DropdownMenu.Label className="px-2 py-1.5 text-xs font-semibold text-slate-500">
                Switch Application
              </DropdownMenu.Label>

              <div className="h-px bg-slate-800 my-1" />

              {APPS_CATALOG.map((app: FleetMember) => (
                <DropdownMenu.Item key={app.id} asChild>
                  <a
                    href={`http://127.0.0.1:${app.port}`}
                    className="flex w-full select-none items-center rounded-sm px-2 py-1.5 text-sm text-slate-300 hover:bg-slate-800 hover:text-white focus:bg-slate-800 focus:text-white outline-none cursor-pointer"
                  >
                    <app.icon className="mr-2 h-4 w-4 text-slate-400" />
                    <span>{app.name}</span>
                    <ExternalLink className="ml-auto h-3 w-3 opacity-50" />
                  </a>
                </DropdownMenu.Item>
              ))}
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>

        <button
          type="button"
          className="flex h-8 w-8 items-center justify-center rounded-md border border-slate-800 bg-slate-900/50 text-slate-400 hover:bg-slate-800 hover:text-white transition-colors"
        >
          <HelpCircle className="h-4 w-4" />
        </button>
      </div>
    </header>
  );
}

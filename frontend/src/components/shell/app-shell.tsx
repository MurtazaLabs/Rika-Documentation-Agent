"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import {
  ChevronRight,
  FolderKanban,
  LayoutDashboard,
  Menu as MenuIcon,
  MessagesSquare,
  Plus,
  Settings2,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";

import { RikaAvatar, RikaWordmark } from "@/components/ui/brand";
import { buttonClasses } from "@/components/ui/button";
import { ProjectAvatar } from "@/components/ui/project-avatar";
import { ReadinessPill, StatusDot } from "@/components/ui/status";
import { useProject, useProjects, useReadiness } from "@/hooks/use-api";
import type { Project } from "@/lib/types";
import {
  cn,
  getActiveProjectId,
  rememberProject,
  setActiveProjectId,
} from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard, exact: true },
  { href: "/projects", label: "Projects", icon: FolderKanban, exact: false },
  { href: "/conversations", label: "Conversations", icon: MessagesSquare, exact: false },
  { href: "/settings", label: "Settings", icon: Settings2, exact: false },
];

const SIDEBAR_WIDTH = "lg:pl-[268px]";

function isActive(pathname: string, href: string, exact: boolean) {
  if (exact) return pathname === href;
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** The live state of the machine, phrased the way the footer card needs it. */
function readinessLabel(status: string | undefined) {
  if (!status) return { label: "Offline", detail: "The API is not answering yet." };
  if (status === "ready") return { label: "Systems nominal", detail: "Everything is answering." };
  if (status === "degraded") return { label: "Degraded", detail: "Some dependencies are down." };
  return { label: "Unavailable", detail: "The API is not answering." };
}

function SidebarContent({
  pathname,
  projects,
  activeProjectId,
  onNavigate,
}: {
  pathname: string;
  projects: Project[];
  activeProjectId: string | null;
  onNavigate?: () => void;
}) {
  const readiness = useReadiness();
  const state = readinessLabel(readiness.data?.status);

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between px-5 pb-6 pt-6">
        <Link href="/" onClick={onNavigate} className="group rounded-lg">
          <RikaWordmark />
        </Link>
        {onNavigate ? (
          <button
            type="button"
            onClick={onNavigate}
            className="rounded-lg p-1.5 text-faint transition-colors hover:bg-surface-2 hover:text-foreground"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        ) : null}
      </div>

      <nav className="px-3" aria-label="Main navigation">
        <ul className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const active = isActive(pathname, item.href, item.exact);
            const Icon = item.icon;
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "group relative flex h-9 items-center gap-3 rounded-lg px-3 text-[13px] transition-[background-color,color,transform] duration-200 hover:translate-x-0.5",
                    active
                      ? "bg-accent/10 text-foreground"
                      : "text-muted hover:bg-surface-2/60 hover:text-foreground",
                  )}
                >
                  <span
                    aria-hidden="true"
                    className={cn(
                      "absolute left-0 top-1/2 h-4 w-[2px] -translate-y-1/2 rounded-full transition-opacity",
                      active ? "bg-accent opacity-100" : "opacity-0",
                    )}
                  />
                  <Icon
                    className={cn(
                      "h-[15px] w-[15px] transition-colors",
                      active ? "text-accent" : "text-faint group-hover:text-muted",
                    )}
                    strokeWidth={1.7}
                  />
                  {item.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="mt-7 flex items-center gap-2 px-5">
        <p className="font-mono text-[9px] uppercase tracking-[0.2em] text-faint">
          Projects
        </p>
        <span className="font-mono text-[9px] tabular-nums text-faint/70">
          {projects.length}
        </span>
        <Link
          href="/projects?create=1"
          onClick={onNavigate}
          className="ml-auto rounded-md p-1 text-faint transition-colors hover:bg-surface-2 hover:text-accent"
          aria-label="Create a project"
        >
          <Plus className="h-3.5 w-3.5" />
        </Link>
      </div>

      <div className="mt-2 flex-1 overflow-y-auto px-3 pb-4">
        {projects.length === 0 ? (
          <p className="px-2 py-3 text-[11px] leading-relaxed text-faint">
            No projects yet. Create one to start indexing files.
          </p>
        ) : (
          <ul className="space-y-0.5">
            {projects.slice(0, 5).map((project) => {
              const active = project.id === activeProjectId;
              return (
                <li key={project.id}>
                  <Link
                    href={`/projects/${project.id}`}
                    onClick={() => {
                      rememberProject(project.id);
                      onNavigate?.();
                    }}
                    className={cn(
                      "group relative flex h-9 items-center gap-2.5 rounded-lg px-2 text-[12px] transition-[background-color,color,transform] duration-200 hover:translate-x-0.5",
                      active
                        ? "bg-surface-2/80 text-foreground"
                        : "text-muted hover:bg-surface-2/50 hover:text-foreground",
                    )}
                  >
                    <span
                      aria-hidden="true"
                      className={cn(
                        "absolute left-0 top-1/2 h-3.5 w-[2px] -translate-y-1/2 rounded-full bg-lavender transition-opacity",
                        active ? "opacity-100" : "opacity-0",
                      )}
                    />
                    <ProjectAvatar name={project.name} size="sm" />
                    <span className="min-w-0 flex-1 truncate">{project.name}</span>
                    <ChevronRight
                      className={cn(
                        "h-3 w-3 shrink-0 transition-opacity",
                        active
                          ? "text-accent opacity-100"
                          : "text-faint opacity-0 group-hover:opacity-100",
                      )}
                    />
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
        {projects.length > 5 ? (
          <Link
            href="/projects"
            onClick={onNavigate}
            className="mt-1 block px-2 text-[10px] text-faint transition-colors hover:text-accent"
          >
            All {projects.length} projects →
          </Link>
        ) : null}
      </div>

      <div className="border-t border-line/70 p-3">
        <div className="flex items-center gap-3 rounded-xl border border-line/80 bg-surface-2/40 p-2.5">
          <span className="relative inline-flex shrink-0">
            <RikaAvatar size={40} />
            <StatusDot
              tone={
                readiness.data?.status === "ready"
                  ? "ok"
                  : readiness.data
                    ? "warning"
                    : "idle"
              }
              pulse={readiness.data?.status !== "ready"}
              className="absolute -bottom-0.5 -right-0.5 ring-2 ring-surface"
            />
          </span>
          <div className="min-w-0">
            <p className="truncate text-[12px] font-medium text-foreground">Rika</p>
            <p className="truncate text-[10px] text-faint">{state.label}</p>
          </div>
        </div>
        <p className="mt-2 flex items-center gap-1.5 px-1 text-[9.5px] leading-relaxed text-faint/80">
          <ShieldCheck className="h-3 w-3 shrink-0 text-success/80" />
          Local-first — nothing leaves this machine.
        </p>
      </div>
    </div>
  );
}

function Breadcrumbs({ pathname }: { pathname: string }) {
  const projectMatch = pathname.match(/^\/projects\/([^/]+)(?:\/([^/]+))?/);
  const projectId = projectMatch?.[1];
  const section = projectMatch?.[2];
  const project = useProject(projectId);

  const separator = (
    <ChevronRight className="h-3 w-3 shrink-0 text-faint/70" aria-hidden="true" />
  );

  if (pathname === "/") {
    return (
      <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-[12px]">
        <span className="text-foreground">Dashboard</span>
      </nav>
    );
  }

  if (projectId) {
    return (
      <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-[12px]">
        <Link href="/projects" className="hidden text-faint transition-colors hover:text-foreground sm:inline">
          Projects
        </Link>
        <span className="hidden sm:inline">{separator}</span>
        <Link
          href={`/projects/${projectId}`}
          className="max-w-[180px] truncate text-muted transition-colors hover:text-foreground"
        >
          {project.data?.name ?? "Project"}
        </Link>
        {separator}
        <span className="capitalize text-foreground">
          {section === "chat"
            ? "Chat"
            : section === "files"
              ? "Files"
              : section === "search"
                ? "Search"
                : section === "intelligence"
                  ? "Intelligence"
                  : "Overview"}
        </span>
      </nav>
    );
  }

  const labels: Record<string, string> = {
    "/projects": "Projects",
    "/conversations": "Conversations",
    "/settings": "Settings",
    "/chat": "Chat",
  };

  return (
    <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-[12px]">
      <span className="text-foreground">{labels[pathname] ?? "Workspace"}</span>
    </nav>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
  const projectsQuery = useProjects({ limit: 8 });
  const readiness = useReadiness();
  const projects = projectsQuery.data?.items ?? [];
  const routeProjectId = pathname.match(/^\/projects\/([^/]+)/)?.[1] ?? null;
  const currentProjectId = routeProjectId ?? activeProjectId ?? projects[0]?.id ?? null;

  useEffect(() => {
    setActiveProjectId(getActiveProjectId());
  }, []);

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (routeProjectId) {
      rememberProject(routeProjectId);
      setActiveProjectId(routeProjectId);
    }
  }, [routeProjectId]);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileOpen(false);
    };
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previous;
      document.removeEventListener("keydown", onKey);
    };
  }, [mobileOpen]);

  const askHref = currentProjectId
    ? `/projects/${currentProjectId}/chat`
    : "/chat";

  return (
    <div className="min-h-dvh">
      <aside
        className="fixed inset-y-0 left-0 z-40 hidden w-[268px] border-r border-line/80 bg-surface/70 backdrop-blur-xl lg:block"
        aria-label="Sidebar"
      >
        <SidebarContent
          pathname={pathname}
          projects={projects}
          activeProjectId={currentProjectId}
        />
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div
            className="absolute inset-0 bg-canvas/85 backdrop-blur-sm animate-[fade-in_150ms_ease-out]"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside
            role="dialog"
            aria-modal="true"
            aria-label="Navigation"
            className="relative h-full w-[284px] border-r border-line bg-surface shadow-[0_0_60px_-12px_rgba(0,0,0,0.8)] animate-[slide-in_180ms_ease-out]"
          >
            <SidebarContent
              pathname={pathname}
              projects={projects}
              activeProjectId={currentProjectId}
              onNavigate={() => setMobileOpen(false)}
            />
          </aside>
        </div>
      ) : null}

      <div className={SIDEBAR_WIDTH}>
        <header className="sticky top-0 z-30 border-b border-line/70 bg-canvas/75 backdrop-blur-xl">
          <div className="mx-auto flex h-14 w-full max-w-[1440px] items-center gap-3 px-4 sm:px-7 lg:px-10">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg p-1.5 text-muted transition-colors hover:bg-surface-2 hover:text-foreground lg:hidden"
              aria-label="Open navigation"
            >
              <MenuIcon className="h-4 w-4" />
            </button>
            <Breadcrumbs pathname={pathname} />
            <div className="ml-auto flex items-center gap-2.5">
              <div className="hidden sm:block">
                <ReadinessPill
                  readiness={readiness.data}
                  loading={readiness.isLoading}
                />
              </div>
              <span className="hidden h-5 w-px bg-line sm:block" aria-hidden="true" />
              <Link href={askHref} className={buttonClasses("primary", "sm")}>
                <Sparkles className="h-3.5 w-3.5" />
                Ask Rika
              </Link>
            </div>
          </div>
        </header>

        <main
          key={pathname}
          className="mx-auto w-full max-w-[1440px] px-4 pb-20 pt-7 sm:px-7 lg:px-10 lg:pt-9"
        >
          {children}
        </main>
      </div>
    </div>
  );
}

import { Mic, FileCheck2, Home, User, Shield } from "lucide-react";
import { Link, Outlet, useLocation } from "react-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/useAuth";

const STAGES = [
  { key: "capture", label: "Capture", match: ["/capture", "/"] },
  { key: "route", label: "Route", match: ["/route"] },
  { key: "draft", label: "Draft", match: ["/draft"] },
  { key: "confirm", label: "Confirm", match: ["/confirm"] },
  { key: "track", label: "File & Track", match: ["/packet", "/tracker", "/appeals"] },
] as const;

function getActiveStageIndex(pathname: string): number {
  const idx = STAGES.findIndex((stage) =>
    stage.match.some((prefix) =>
      prefix === "/" ? pathname === "/" : pathname.startsWith(prefix),
    ),
  );
  return idx === -1 ? 0 : idx;
}

export function AppShell() {
  const { pathname } = useLocation();
  const { user, isAuthenticated, isAdmin, logout } = useAuth();
  const activeStage = getActiveStageIndex(pathname);

  return (
    <div className="flex min-h-dvh flex-col bg-background text-foreground">
      {/* Top Header + Stage Stepper */}
      <header className="sticky top-0 z-40 border-b bg-card/95 backdrop-blur">
        <div className="mx-auto flex max-w-3xl items-center justify-between px-4 py-2.5">
          <Link to="/" className="flex items-center gap-2 font-bold tracking-tight text-primary">
            <span className="text-lg">NyayaVoice</span>
            <Badge variant="secondary" className="text-xs">
              RTI 2005
            </Badge>
          </Link>

          <div className="flex items-center gap-2">
            {isAdmin && (
              <Button asChild variant="outline" size="sm" data-compact="true">
                <Link to="/admin">
                  <Shield className="mr-1 h-4 w-4" />
                  Admin
                </Link>
              </Button>
            )}
            {isAuthenticated ? (
              <Button
                variant="ghost"
                size="sm"
                data-compact="true"
                onClick={() => void logout()}
                title={user?.email ?? user?.phone ?? "Account"}
              >
                Sign Out
              </Button>
            ) : (
              <Button asChild variant="outline" size="sm" data-compact="true">
                <Link to="/login">Sign In</Link>
              </Button>
            )}
          </div>
        </div>

        {/* 5-Stage Pipeline Stepper */}
        <nav
          aria-label="RTI filing stages"
          className="mx-auto flex max-w-3xl items-center justify-between gap-1 overflow-x-auto px-4 pb-2.5"
        >
          {STAGES.map((stage, idx) => {
            const isCurrent = idx === activeStage;
            const isDone = idx < activeStage;
            return (
              <div
                key={stage.key}
                className={`flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
                  isCurrent
                    ? "bg-primary text-primary-foreground"
                    : isDone
                      ? "bg-accent text-accent-foreground"
                      : "bg-muted text-muted-foreground"
                }`}
              >
                <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-background/20 text-[11px] font-bold">
                  {idx + 1}
                </span>
                <span>{stage.label}</span>
              </div>
            );
          })}
        </nav>
      </header>

      {/* Main Content */}
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-4 pb-24">
        <Outlet />
      </main>

      {/* Mobile-First Bottom Action Bar (>=48px touch targets) */}
      <nav
        aria-label="Primary navigation"
        className="fixed inset-x-0 bottom-0 z-40 border-t bg-card/95 backdrop-blur"
      >
        <div className="mx-auto grid max-w-3xl grid-cols-4 gap-1 px-2 py-1.5">
          <Link
            to="/"
            className={`flex min-h-12 flex-col items-center justify-center rounded-md text-xs font-medium ${
              pathname === "/" ? "text-primary" : "text-muted-foreground"
            }`}
          >
            <Home className="h-5 w-5" />
            <span>Home</span>
          </Link>
          <Link
            to="/capture"
            className={`flex min-h-12 flex-col items-center justify-center rounded-md text-xs font-medium ${
              pathname.startsWith("/capture") ? "text-primary" : "text-muted-foreground"
            }`}
          >
            <Mic className="h-5 w-5" />
            <span>Speak</span>
          </Link>
          <Link
            to="/tracker"
            className={`flex min-h-12 flex-col items-center justify-center rounded-md text-xs font-medium ${
              pathname.startsWith("/tracker") ? "text-primary" : "text-muted-foreground"
            }`}
          >
            <FileCheck2 className="h-5 w-5" />
            <span>Tracker</span>
          </Link>
          <Link
            to={isAuthenticated ? "/tracker" : "/login"}
            className={`flex min-h-12 flex-col items-center justify-center rounded-md text-xs font-medium ${
              pathname.startsWith("/login") || pathname.startsWith("/signup")
                ? "text-primary"
                : "text-muted-foreground"
            }`}
          >
            <User className="h-5 w-5" />
            <span>{isAuthenticated ? "Account" : "Sign In"}</span>
          </Link>
        </div>
      </nav>
    </div>
  );
}

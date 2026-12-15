import {
  ArrowLeftRight,
  LogOut,
  Menu,
  Moon,
  Plus,
  ReceiptText,
  Settings,
  Sun,
  Wallet,
} from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown";
import { useAuth, useUser } from "@/lib/auth/auth-context";
import { useTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";
import { NAV } from "./nav";

function initials(name: string): string {
  return (
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((p) => p[0]?.toUpperCase())
      .join("") || "?"
  );
}

function NewMenu({ className }: { className?: string }) {
  const navigate = useNavigate();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button size="sm" className={className}>
          <Plus /> New
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent>
        <DropdownMenuItem onSelect={() => void navigate("/transactions?new=expense")}>
          <ReceiptText /> Expense
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => void navigate("/transactions?new=income")}>
          <ReceiptText /> Income
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => void navigate("/transfers?new=1")}>
          <ArrowLeftRight /> Transfer
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => void navigate("/accounts?new=1")}>
          <Wallet /> Account
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function UserMenu() {
  const user = useUser();
  const { signOut } = useAuth();
  const [theme, setTheme] = useTheme();
  const navigate = useNavigate();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          className="border-line bg-raised text-fg hover:border-line-strong grid size-8 cursor-pointer place-items-center rounded-full border text-xs font-semibold"
          aria-label="Account menu"
        >
          <span aria-hidden>{initials(user.full_name)}</span>
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-56">
        <DropdownMenuLabel>
          <span className="text-fg block truncate text-[13px] font-medium">{user.full_name}</span>
          <span className="block truncate">{user.email}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => void navigate("/settings")}>
          <Settings /> Settings
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => setTheme(theme === "dark" ? "light" : "dark")}>
          {theme === "dark" ? <Sun /> : <Moon />} {theme === "dark" ? "Light theme" : "Dark theme"}
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => void signOut()}>
          <LogOut /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

const linkClass = ({ isActive }: { isActive: boolean }) =>
  cn(
    "flex items-center gap-3 rounded-md px-3 py-2 text-[13.5px] transition-colors [&_svg]:size-[18px]",
    isActive
      ? "bg-raised font-medium text-fg [&_svg]:text-accent"
      : "text-fg-muted hover:bg-raised/60 hover:text-fg",
  );

export function AppShell() {
  const [moreOpen, setMoreOpen] = useState(false);
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[232px_minmax(0,1fr)]">
      <a
        href="#main"
        className="bg-accent text-accent-fg sr-only z-50 rounded-md px-3 py-2 focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to content
      </a>

      {/* Desktop sidebar */}
      <div className="border-line bg-surface hidden border-r lg:block">
        <aside className="sticky top-0 flex h-dvh flex-col px-3 py-4">
          <Link to="/" className="mb-6 px-2" aria-label="PFMS home">
            <Logo />
          </Link>
          <nav aria-label="Main" className="flex flex-col gap-0.5">
            {NAV.map((item) => (
              <NavLink key={item.to} to={item.to} end={item.to === "/"} className={linkClass}>
                <item.icon aria-hidden />
                {item.label}
              </NavLink>
            ))}
          </nav>
        </aside>
      </div>

      <div className="flex min-w-0 flex-col">
        {/* Top bar */}
        <header className="border-line bg-bg/85 sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b px-4 backdrop-blur-md sm:px-6 lg:px-8">
          <Link to="/" className="lg:hidden" aria-label="PFMS home">
            <Logo />
          </Link>
          <div className="hidden lg:block" />
          <div className="flex items-center gap-3">
            <NewMenu />
            <UserMenu />
          </div>
        </header>

        <main
          id="main"
          tabIndex={-1}
          className="mx-auto w-full max-w-[1200px] flex-1 px-4 pt-6 pb-28 outline-none sm:px-6 lg:px-8 lg:pt-8 lg:pb-12"
        >
          <Outlet />
        </main>
      </div>

      {/* Mobile bottom navigation */}
      <nav
        aria-label="Main"
        className="border-line bg-surface/95 fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t pb-[env(safe-area-inset-bottom)] backdrop-blur-md lg:hidden"
      >
        {NAV.filter((i) => i.primary).map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === "/"}
            className={({ isActive }) =>
              cn(
                "flex flex-col items-center gap-1 py-2.5 text-[11px] [&_svg]:size-5",
                isActive ? "text-fg [&_svg]:text-accent" : "text-fg-muted",
              )
            }
          >
            <item.icon aria-hidden />
            {item.label}
          </NavLink>
        ))}
        <button
          onClick={() => setMoreOpen(true)}
          className="text-fg-muted flex cursor-pointer flex-col items-center gap-1 py-2.5 text-[11px] [&_svg]:size-5"
        >
          <Menu aria-hidden />
          More
        </button>
      </nav>
      <Dialog open={moreOpen} onOpenChange={setMoreOpen}>
        <DialogContent title="More">
          <nav aria-label="More" className="flex flex-col gap-0.5">
            {NAV.filter((i) => !i.primary).map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={linkClass}
                onClick={() => setMoreOpen(false)}
              >
                <item.icon aria-hidden />
                {item.label}
              </NavLink>
            ))}
          </nav>
        </DialogContent>
      </Dialog>
    </div>
  );
}

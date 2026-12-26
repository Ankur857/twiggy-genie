"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import {
  Bot,
  Menu,
  Package,
  Plug,
  ShoppingCart,
  SlidersHorizontal,
  Sparkles,
  Store,
  User as UserIcon,
  X,
  LogOut,
} from "lucide-react";
import { useAuth } from "@/components/AuthContext";

const NAV_ITEMS = [
  { href: "/restaurants", label: "Restaurants", icon: Store },
  { href: "/assistant", label: "Genie AI", icon: Bot },
  { href: "/orders", label: "Orders", icon: Package },
  { href: "/preferences", label: "Preferences", icon: SlidersHorizontal },
  { href: "/mcp", label: "MCP", icon: Plug },
];

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, cart, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const cartCount = cart?.total_items ?? 0;

  return (
    <header className="sticky top-0 z-40 border-b border-stone-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <Link href="/" className="flex items-center gap-2 font-bold text-stone-900">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white shadow-sm">
            <Sparkles className="h-5 w-5" />
          </span>
          <span className="text-lg tracking-tight">
            Twiggy <span className="text-brand-600">Genie</span>
          </span>
        </Link>

        <nav className="hidden items-center gap-1 md:flex">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
            const active = pathname === href || (href !== "/" && pathname.startsWith(href));
            return (
              <Link
                key={href}
                href={href}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-brand-50 text-brand-700"
                    : "text-stone-600 hover:bg-stone-100 hover:text-stone-900"
                }`}
              >
                <Icon className="h-4 w-4" />
                {label}
              </Link>
            );
          })}
        </nav>

        <div className="hidden items-center gap-3 md:flex">
          <Link
            href="/cart"
            className="relative flex items-center gap-1.5 rounded-lg border border-stone-200 px-3 py-2 text-sm font-medium text-stone-800 hover:bg-stone-50"
          >
            <ShoppingCart className="h-4 w-4" />
            <span>Cart</span>
            {cartCount > 0 && (
              <span className="ml-0.5 rounded-full bg-brand-600 px-1.5 py-0.5 text-xs font-bold text-white">
                {cartCount}
              </span>
            )}
          </Link>

          {user ? (
            <div className="flex items-center gap-2">
              <span className="flex items-center gap-1.5 rounded-lg bg-stone-100 px-3 py-2 text-xs font-medium text-stone-700">
                <UserIcon className="h-3.5 w-3.5" />
                {user.name.split(" ")[0]}
              </span>
              <button
                onClick={() => {
                  logout();
                  router.push("/");
                }}
                className="rounded-lg border border-stone-200 p-2 text-stone-600 hover:bg-stone-100 hover:text-stone-900"
                title="Logout"
                aria-label="Logout"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <Link href="/auth" className="btn-primary py-2">
              Sign in
            </Link>
          )}
        </div>

        <button
          onClick={() => setOpen((v) => !v)}
          className="rounded-lg p-2 text-stone-600 hover:bg-stone-100 md:hidden"
          aria-label="Toggle menu"
        >
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {open && (
        <div className="border-t border-stone-200 bg-white px-4 py-3 md:hidden">
          <div className="flex flex-col gap-1">
            {NAV_ITEMS.map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                onClick={() => setOpen(false)}
                className="flex items-center gap-2 rounded-lg px-3 py-2.5 text-sm font-medium text-stone-700 hover:bg-stone-100"
              >
                <Icon className="h-4 w-4" />
                {label}
              </Link>
            ))}
            <Link
              href="/cart"
              onClick={() => setOpen(false)}
              className="flex items-center justify-between rounded-lg px-3 py-2.5 text-sm font-medium text-stone-700 hover:bg-stone-100"
            >
              <span className="flex items-center gap-2">
                <ShoppingCart className="h-4 w-4" />
                Cart
              </span>
              <span className="rounded-full bg-brand-600 px-2 py-0.5 text-xs font-bold text-white">
                {cartCount}
              </span>
            </Link>
            <div className="mt-2 border-t border-stone-100 pt-2">
              {user ? (
                <button
                  onClick={() => {
                    logout();
                    setOpen(false);
                    router.push("/");
                  }}
                  className="btn-secondary w-full"
                >
                  <LogOut className="h-4 w-4" />
                  Sign out ({user.name})
                </button>
              ) : (
                <Link href="/auth" onClick={() => setOpen(false)} className="btn-primary w-full">
                  Sign in / Register
                </Link>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}

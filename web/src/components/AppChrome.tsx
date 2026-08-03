"use client";

/**
 * The organizer's app bar.
 *
 * Every staff screen sits under the same wordmark, the same navigation and the
 * same identity chip, so "where am I and who am I signed in as" is answered
 * without reading the URL.
 *
 * Not rendered on the participant-facing routes. Stage Mode is on a projector,
 * and the join and session screens belong to someone who is not staff and has
 * nothing to navigate to.
 */

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ThemeToggle } from "@/components/theme";
import { cx } from "@/components/ui";
import { api, type Workspace } from "@/lib/api";

const HIDDEN_ON = ["/join", "/session", "/invite"];

function initials(value: string) {
  const [name] = value.split("@");
  return (name?.slice(0, 1) ?? "?").toUpperCase();
}

export function AppChrome() {
  const pathname = usePathname();
  const [workspace, setWorkspace] = useState<Workspace | null>(null);

  // The workspace id is in the path on every screen that has one.
  const workspaceId = pathname.match(/^\/w\/([^/]+)/)?.[1];

  useEffect(() => {
    if (!workspaceId) {
      setWorkspace(null);
      return;
    }
    api
      .get<Workspace>(`/api/v1/workspaces/${workspaceId}`)
      .then(setWorkspace)
      .catch(() => setWorkspace(null));
  }, [workspaceId]);

  // Stage is the projector; Present is the laptop beside it. Both are working
  // surfaces where the app bar would only cost vertical space — and both carry
  // their own way back.
  const presenting = pathname.includes("/stage") || pathname.includes("/present");
  if (HIDDEN_ON.some((prefix) => pathname.startsWith(prefix)) || presenting) {
    return null;
  }

  const user = process.env.NEXT_PUBLIC_DEV_USER ?? "";

  return (
    <header className="border-b border-line bg-surface-2">
      {/* Nothing here collapses into a menu: at 390 the bar scrolls sideways
          instead, so every destination stays reachable rather than hidden
          behind a control the organizer has to discover. */}
      <div className="shell flex h-16 items-center justify-between gap-8 overflow-x-auto">
        <div className="flex shrink-0 items-baseline gap-4">
          <Link href="/" className="display-3 text-text-hi transition-colors hover:text-signal">
            Tilicho
          </Link>
          <span className="kicker hidden text-text-mute sm:inline">Workshop Studio</span>
        </div>

        <nav className="flex shrink-0 items-center gap-8">
          <NavLink href="/" active={pathname === "/"}>
            Workspaces
          </NavLink>
          {workspaceId ? (
            <>
              <NavLink
                href={`/w/${workspaceId}/intelligence`}
                active={pathname.endsWith("/intelligence")}
              >
                Intelligence
              </NavLink>
              <NavLink href={`/w/${workspaceId}/settings`} active={pathname.endsWith("/settings")}>
                Team
              </NavLink>
            </>
          ) : null}
        </nav>

        <div className="flex shrink-0 items-center gap-5">
          <ThemeToggle />
          {user ? (
            <span className="flex items-center gap-3" title={user}>
              <span className="meta hidden text-text-mute lg:inline">
                {workspace?.name ?? user}
              </span>
              <span
                aria-hidden
                className="flex h-8 w-8 items-center justify-center border border-line text-[13px] text-text-hi"
              >
                {initials(user)}
              </span>
            </span>
          ) : null}
        </div>
      </div>
    </header>
  );
}

function NavLink({
  href,
  active,
  children,
}: {
  href: string;
  active: boolean;
  children: React.ReactNode;
}) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={cx(
        "meta uppercase tracking-[0.14em] transition-colors",
        active
          ? "border-b-2 border-signal pb-1 text-text-hi"
          : "text-text-mute hover:text-text-hi",
      )}
    >
      {children}
    </Link>
  );
}

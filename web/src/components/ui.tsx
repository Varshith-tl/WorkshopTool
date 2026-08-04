/**
 * Tilicho primitives.
 *
 * Deliberately few. The brand is carried by type, whitespace and hairlines —
 * not by a component library. Nothing here has a shadow, a gradient, or a
 * border radius above 2px.
 */

import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";

export function cx(...parts: (string | false | null | undefined)[]) {
  return parts.filter(Boolean).join(" ");
}

export function Kicker({ children }: { children: ReactNode }) {
  return <p className="kicker text-text-mute">{children}</p>;
}

/** The single red moment on a view. Use once. */
export function AccentRule({ className }: { className?: string }) {
  return <div className={cx("h-[3px] w-16 bg-signal", className)} />;
}

type ButtonProps = ComponentProps<"button"> & {
  variant?: "primary" | "ghost";
};

export function Button({
  variant = "primary",
  // HTML defaults <button> to type="submit". Inside a form that means every
  // Button submits it unless told otherwise — default to "button" and let
  // submit buttons opt in explicitly.
  type = "button",
  className,
  children,
  ...rest
}: ButtonProps) {
  const base =
    "meta inline-flex items-center gap-2 px-5 py-3 uppercase tracking-[0.14em] " +
    "transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-40";

  const styles =
    variant === "primary"
      ? "bg-signal text-white hover:bg-signal-deep"
      : "border border-line text-text-hi hover:border-signal hover:text-signal-ink";

  return (
    <button type={type} className={cx(base, styles, className)} {...rest}>
      {children}
    </button>
  );
}

export function LinkButton({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link
      href={href}
      className="meta inline-flex items-center gap-2 border border-line px-5 py-3 uppercase tracking-[0.14em] text-text-hi transition-colors duration-150 hover:border-signal hover:text-signal-ink"
    >
      {children}
    </Link>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block">
      <span className="kicker mb-2 block text-text-mute">{label}</span>
      {children}
      {hint ? <span className="meta mt-2 block text-text-mute">{hint}</span> : null}
    </label>
  );
}

/**
 * One input treatment. There is no dark variant any more — the token flips.
 *
 * Boxed rather than underlined: an underline reads as a field only once you
 * have already found it, and these screens are dense enough that the edge of
 * the target needs to be visible before you aim. Still a hairline, still flat,
 * still square.
 */
export const inputStyles =
  "w-full border bg-surface px-4 py-3 text-[16px] outline-none transition-colors " +
  "border-line text-text-hi placeholder:text-text-mute focus:border-signal";

/** Status pill. Telemetry green means live — and nothing else, ever. */
export function StatusPill({ status }: { status: string }) {
  const live = status === "live";
  return (
    <span
      className={cx(
        "meta inline-flex items-center gap-2 uppercase",
        live ? "text-telemetry" : "text-text-mute",
      )}
    >
      <span
        aria-hidden
        className={cx("h-1.5 w-1.5 rounded-full", live ? "bg-telemetry" : "bg-current opacity-50")}
      />
      {status}
    </span>
  );
}

export function EmptyState({
  title,
  body,
  action,
}: {
  title: string;
  body: string;
  action?: ReactNode;
}) {
  return (
    <div className="border-t border-line py-20">
      <p className="display-3 text-text-hi">{title}</p>
      <p className="measure-lede mt-3">{body}</p>
      {action ? <div className="mt-8">{action}</div> : null}
    </div>
  );
}

/**
 * The end of a list that has more behind it.
 *
 * Full width and on the divider, so it reads as the continuation of the list
 * rather than an action sitting beside it.
 */
export function LoadMore({
  onClick,
  loading,
  count,
}: {
  onClick: () => void;
  loading?: boolean;
  count?: number;
}) {
  return (
    <button
      onClick={onClick}
      disabled={loading}
      className="meta w-full border-t border-line py-5 uppercase tracking-[0.14em] text-text-mute transition-colors hover:text-signal-ink disabled:opacity-50"
    >
      {loading ? "Loading…" : `Load more${count ? ` · ${count} shown` : ""}`}
    </button>
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="meta mt-4 border-l-2 border-signal pl-3 text-signal-ink">
      {children}
    </p>
  );
}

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

export function Kicker({ children, tone = "dark" }: { children: ReactNode; tone?: "dark" | "light" }) {
  return (
    <p className={cx("kicker", tone === "dark" ? "text-text-mute-dark" : "text-text-mute-light")}>
      {children}
    </p>
  );
}

/** The single red moment on a view. Use once. */
export function AccentRule({ className }: { className?: string }) {
  return <div className={cx("h-[3px] w-16 bg-signal", className)} />;
}

type ButtonProps = ComponentProps<"button"> & {
  variant?: "primary" | "ghost";
  tone?: "dark" | "light";
};

export function Button({
  variant = "primary",
  tone = "light",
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
      : tone === "dark"
        ? "border border-white/20 text-text-hi-dark hover:border-signal hover:text-white"
        : "border border-paper-line text-text-hi-light hover:border-signal hover:text-signal";

  return (
    <button type={type} className={cx(base, styles, className)} {...rest}>
      {children}
    </button>
  );
}

export function LinkButton({
  href,
  children,
  tone = "light",
}: {
  href: string;
  children: ReactNode;
  tone?: "dark" | "light";
}) {
  return (
    <Link
      href={href}
      className={cx(
        "meta inline-flex items-center gap-2 px-5 py-3 uppercase tracking-[0.14em] transition-colors duration-150 border",
        tone === "dark"
          ? "border-white/20 text-text-hi-dark hover:border-signal hover:text-white"
          : "border-paper-line text-text-hi-light hover:border-signal hover:text-signal",
      )}
    >
      {children}
    </Link>
  );
}

export function Field({
  label,
  hint,
  children,
  tone = "light",
}: {
  label: string;
  hint?: string;
  children: ReactNode;
  tone?: "dark" | "light";
}) {
  return (
    <label className="block">
      <span
        className={cx("kicker block mb-2", tone === "dark" ? "text-text-mute-dark" : "text-text-mute-light")}
      >
        {label}
      </span>
      {children}
      {hint ? (
        <span
          className={cx(
            "meta mt-2 block",
            tone === "dark" ? "text-text-mute-dark" : "text-text-mute-light",
          )}
        >
          {hint}
        </span>
      ) : null}
    </label>
  );
}

export const inputStyles =
  "w-full bg-transparent border-b px-0 py-3 text-[16px] outline-none transition-colors " +
  "border-paper-line text-text-hi-light placeholder:text-text-mute-light focus:border-signal";

export const inputStylesDark =
  "w-full bg-transparent border-b px-0 py-3 text-[16px] outline-none transition-colors " +
  "border-white/15 text-text-hi-dark placeholder:text-text-mute-dark focus:border-signal";

/** Status pill. Telemetry green means live — and nothing else, ever. */
export function StatusPill({ status }: { status: string }) {
  const live = status === "live";
  return (
    <span
      className={cx(
        "meta inline-flex items-center gap-2 uppercase",
        live ? "text-telemetry" : "text-text-mute-light",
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
    <div className="border-t border-paper-line py-20">
      <p className="display-3 text-text-hi-light">{title}</p>
      <p className="measure-lede mt-3">{body}</p>
      {action ? <div className="mt-8">{action}</div> : null}
    </div>
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="meta mt-4 border-l-2 border-signal pl-3 text-signal-deep">
      {children}
    </p>
  );
}

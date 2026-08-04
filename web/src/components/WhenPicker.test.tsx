/**
 * Choosing when a workshop runs.
 *
 * The date/time round trip gets the most attention because it fails silently:
 * a workshop scheduled for 10:00 that opens at 04:30 looks like a working
 * feature right up until someone in another country cannot get in.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  WhenPicker,
  combineLocal,
  dateKey,
  describeWindow,
  splitLocal,
} from "@/components/WhenPicker";

describe("the local-time round trip", () => {
  it("survives a trip through the fields and back", () => {
    const iso = new Date("2026-09-14T10:00:00Z").toISOString();
    const { date, time } = splitLocal(iso);

    expect(combineLocal(date, time)).toBe(iso);
  });

  it("reads the fields as local time, not UTC", () => {
    // A bare "2026-09-14T10:00" is local by spec; appending Z would shift it.
    const local = new Date("2026-09-14T10:00");

    expect(combineLocal("2026-09-14", "10:00")).toBe(local.toISOString());
  });

  it("treats no date as no schedule rather than the epoch", () => {
    expect(splitLocal(null)).toEqual({ date: "", time: "" });
    expect(combineLocal("", "10:00")).toBeNull();
  });

  it("returns null for a date the browser could not parse", () => {
    expect(combineLocal("not-a-date", "10:00")).toBeNull();
    expect(splitLocal("not-a-date")).toEqual({ date: "", time: "" });
  });

  it("defaults a missing time rather than producing an invalid instant", () => {
    expect(combineLocal("2026-09-14", "")).toBe(new Date("2026-09-14T09:00").toISOString());
  });
});

describe("dateKey", () => {
  it("uses the local calendar day, not the UTC one", () => {
    // 23:30 local on the 14th is the 15th in UTC for any positive offset —
    // toISOString().slice(0,10) would give the wrong day.
    const d = new Date(2026, 8, 14, 23, 30);

    expect(dateKey(d)).toBe("2026-09-14");
  });

  it("pads single-digit months and days", () => {
    expect(dateKey(new Date(2026, 0, 5))).toBe("2026-01-05");
  });
});

describe("describeWindow", () => {
  it("reads back the whole window before anything is saved", () => {
    const text = describeWindow("2026-09-14", "10:00", 180);

    expect(text).toContain("Monday");
    expect(text).toContain("2026");
    expect(text).toMatch(/–|-/);
  });

  it("says when the session runs past midnight", () => {
    expect(describeWindow("2026-09-14", "23:00", 180)).toContain("the next day");
  });

  it("says nothing without a date", () => {
    expect(describeWindow("", "10:00", 180)).toBeNull();
  });
});

describe("the picker", () => {
  const noop = { date: "", time: "10:00", minutes: 180 };

  it("offers a date and a time as separate fields", () => {
    render(<WhenPicker {...noop} onChange={vi.fn()} />);

    expect(screen.getByLabelText("Date")).toBeInTheDocument();
    expect(screen.getByLabelText("Start time")).toBeInTheDocument();
  });

  it("prompts for a date instead of describing an empty window", () => {
    render(<WhenPicker {...noop} onChange={vi.fn()} />);

    expect(screen.getByText(/pick a date/i)).toBeInTheDocument();
  });

  it("reads the choice back once there is a date", () => {
    render(<WhenPicker date="2026-09-14" time="10:00" minutes={180} onChange={vi.fn()} />);

    expect(screen.getByText(/Monday/)).toBeInTheDocument();
  });

  it("sets the date from a shortcut without touching the other fields", () => {
    const onChange = vi.fn();
    render(<WhenPicker {...noop} onChange={onChange} />);

    fireEvent.click(screen.getByRole("button", { name: /^today$/i }));

    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({ date: dateKey(new Date()), time: "10:00", minutes: 180 }),
    );
  });

  it("sets the time from a preset", () => {
    const onChange = vi.fn();
    render(<WhenPicker {...noop} onChange={onChange} />);

    fireEvent.click(screen.getByRole("button", { name: "09:00" }));

    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ time: "09:00" }));
  });

  it("changes the duration from a chip", () => {
    const onChange = vi.fn();
    render(<WhenPicker {...noop} onChange={onChange} />);

    fireEvent.click(screen.getByRole("button", { name: "Day" }));

    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ minutes: 480 }));
  });

  it("marks the chip in force so the state is visible, not just implied", () => {
    render(<WhenPicker date="" time="09:00" minutes={480} onChange={vi.fn()} />);

    expect(screen.getByRole("button", { name: "09:00" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Day" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "1h" })).toHaveAttribute("aria-pressed", "false");
  });

  it("will not offer a date in the past", () => {
    render(<WhenPicker {...noop} onChange={vi.fn()} />);

    expect(screen.getByLabelText("Date")).toHaveAttribute("min", dateKey(new Date()));
  });

  it("names the timezone, since the organizer and the room may not share one", () => {
    render(<WhenPicker date="2026-09-14" time="10:00" minutes={180} onChange={vi.fn()} />);

    expect(screen.getByText(/timezone/i)).toBeInTheDocument();
  });
});

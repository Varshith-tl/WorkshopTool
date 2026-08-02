/**
 * Who gets in, and when.
 *
 * The timezone round-trip gets its own tests because it is the part that fails
 * silently: a workshop scheduled for 10:00 that opens at 04:30 looks like a
 * working feature right up until someone in another country cannot get in.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  AdmissionState,
  AdmissionSwitch,
  formatWindow,
  fromLocalInput,
  toLocalInput,
} from "@/components/Admission";
import type { Workshop } from "@/lib/api";

function workshop(overrides: Partial<Workshop> = {}): Workshop {
  return {
    id: "w1",
    workspace_id: "ws1",
    title: "Acme AI Day",
    join_code: "ABC123",
    status: "live",
    origin: "new",
    source_workshop_ids: [],
    scheduled_at: null,
    duration_minutes: null,
    scheduled_ends_at: null,
    admission: "scheduled",
    open_to_attendees: true,
    created_at: "2026-08-01T10:00:00Z",
    ...overrides,
  };
}

afterEach(() => vi.restoreAllMocks());

describe("the local-time round trip", () => {
  it("survives a trip to the input and back", () => {
    const iso = new Date("2026-09-14T10:00:00Z").toISOString();

    const returned = fromLocalInput(toLocalInput(iso));

    expect(returned).toBe(iso);
  });

  it("renders an instant as local wall-clock time, not UTC", () => {
    const iso = "2026-09-14T10:00:00Z";
    const local = new Date(iso);

    const value = toLocalInput(iso);

    expect(value).toBe(
      `${local.getFullYear()}-${String(local.getMonth() + 1).padStart(2, "0")}-` +
        `${String(local.getDate()).padStart(2, "0")}T` +
        `${String(local.getHours()).padStart(2, "0")}:${String(local.getMinutes()).padStart(2, "0")}`,
    );
  });

  it("treats an empty field as no schedule rather than the epoch", () => {
    expect(toLocalInput(null)).toBe("");
    expect(fromLocalInput("")).toBeNull();
  });

  it("returns null for a value the browser could not parse", () => {
    expect(fromLocalInput("not-a-date")).toBeNull();
  });
});

describe("formatWindow", () => {
  it("says so when nothing is scheduled", () => {
    expect(formatWindow(workshop())).toBe("Not scheduled");
  });

  it("needs both ends before it will claim a window", () => {
    expect(formatWindow(workshop({ scheduled_at: "2026-09-14T10:00:00Z" }))).toBe("Not scheduled");
  });

  it("shows the day and both times when there is one", () => {
    const text = formatWindow(
      workshop({
        scheduled_at: "2026-09-14T10:00:00Z",
        scheduled_ends_at: "2026-09-14T13:00:00Z",
        duration_minutes: 180,
      }),
    );

    expect(text).toMatch(/2026/);
    expect(text).toContain("–");
  });
});

describe("the state line", () => {
  it("says attendees can join when the door is open", () => {
    render(<AdmissionState workshop={workshop({ open_to_attendees: true })} />);

    expect(screen.getByText(/attendees can join/i)).toBeInTheDocument();
  });

  it("blames the launch when it has not happened", () => {
    render(
      <AdmissionState workshop={workshop({ status: "draft", open_to_attendees: false })} />,
    );

    expect(screen.getByText(/not launched yet/i)).toBeInTheDocument();
  });

  it("blames the organizer when they disabled it", () => {
    render(
      <AdmissionState workshop={workshop({ admission: "closed", open_to_attendees: false })} />,
    );

    expect(screen.getByText(/disabled by you/i)).toBeInTheDocument();
  });

  it("blames the clock when the slot has not come round", () => {
    render(
      <AdmissionState
        workshop={workshop({
          scheduled_at: "2026-09-14T10:00:00Z",
          scheduled_ends_at: "2026-09-14T13:00:00Z",
          open_to_attendees: false,
        })}
      />,
    );

    expect(screen.getByText(/outside the scheduled time/i)).toBeInTheDocument();
  });
});

describe("the switch", () => {
  it("offers handing control back to the schedule, not just on and off", () => {
    render(<AdmissionSwitch workshop={workshop()} onChange={vi.fn()} />);

    expect(screen.getByRole("radio", { name: /scheduled/i })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /enabled/i })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /disabled/i })).toBeInTheDocument();
  });

  it("shows which one is in force", () => {
    render(<AdmissionSwitch workshop={workshop({ admission: "closed" })} onChange={vi.fn()} />);

    expect(screen.getByRole("radio", { name: /disabled/i })).toBeChecked();
    expect(screen.getByRole("radio", { name: /scheduled/i })).not.toBeChecked();
  });

  it("sends the change and hands back what the server said", async () => {
    const updated = workshop({ admission: "closed", open_to_attendees: false });
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ success: true, data: updated, error: null }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const onChange = vi.fn();
    render(<AdmissionSwitch workshop={workshop()} onChange={onChange} />);

    fireEvent.click(screen.getByRole("radio", { name: /disabled/i }));

    await waitFor(() => expect(onChange).toHaveBeenCalledWith(updated));
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toContain("/workshops/w1/admission");
    expect(init?.method).toBe("PUT");
    expect(JSON.parse(String(init?.body))).toEqual({ admission: "closed" });
  });

  it("says so when the change did not take, rather than lying about the state", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({ success: false, data: null, error: { code: "x", message: "nope" } }),
        { status: 500, headers: { "Content-Type": "application/json" } },
      ),
    );
    const onChange = vi.fn();
    render(<AdmissionSwitch workshop={workshop()} onChange={onChange} />);

    fireEvent.click(screen.getByRole("radio", { name: /disabled/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/could not change/i);
    expect(onChange).not.toHaveBeenCalled();
  });
});

/**
 * Who gets in, and when.
 *
 * The date/time round trip lives in WhenPicker.test.tsx, next to the component
 * that owns it.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdmissionState, AdmissionSwitch, formatWindow } from "@/components/Admission";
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
    closed_reason: null,
    live_version_id: null,
    analysis_version_id: null,
    stage_gate: "locked",
    open_to_attendees: true,
    created_at: "2026-08-01T10:00:00Z",
    ...overrides,
  };
}

afterEach(() => vi.restoreAllMocks());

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
  // The reason comes from the server. Re-deriving it here from a status, a
  // slot and an override is what made the organizer's screen and the
  // attendee's door disagree in the first place.
  it("says attendees can join when the door is open", () => {
    render(<AdmissionState workshop={workshop({ open_to_attendees: true })} />);

    expect(screen.getByText(/attendees can join/i)).toBeInTheDocument();
  });

  it("blames the launch when it has not happened", () => {
    render(
      <AdmissionState
        workshop={workshop({
          status: "draft",
          closed_reason: "not_launched",
          open_to_attendees: false,
        })}
      />,
    );

    expect(screen.getByText(/not launched yet/i)).toBeInTheDocument();
  });

  it("blames the organizer when they disabled it", () => {
    render(
      <AdmissionState
        workshop={workshop({
          admission: "disabled",
          closed_reason: "disabled_by_organizer",
          open_to_attendees: false,
        })}
      />,
    );

    expect(screen.getByText(/disabled by you/i)).toBeInTheDocument();
  });

  it("blames the clock when the slot has not come round", () => {
    render(
      <AdmissionState
        workshop={workshop({
          scheduled_at: "2026-09-14T10:00:00Z",
          scheduled_ends_at: "2026-09-14T13:00:00Z",
          closed_reason: "before_the_window",
          open_to_attendees: false,
        })}
      />,
    );

    expect(screen.getByText(/before the scheduled time/i)).toBeInTheDocument();
  });

  it("says which side of the window it is on", () => {
    // "Outside the scheduled time" left the organizer unsure whether to wait
    // or to open it by hand.
    render(
      <AdmissionState
        workshop={workshop({ closed_reason: "after_the_window", open_to_attendees: false })}
      />,
    );

    expect(screen.getByText(/after the scheduled time/i)).toBeInTheDocument();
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
    render(<AdmissionSwitch workshop={workshop({ admission: "disabled" })} onChange={vi.fn()} />);

    expect(screen.getByRole("radio", { name: /disabled/i })).toBeChecked();
    expect(screen.getByRole("radio", { name: /scheduled/i })).not.toBeChecked();
  });

  it("sends the change and hands back what the server said", async () => {
    const updated = workshop({ admission: "disabled", open_to_attendees: false });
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
    expect(JSON.parse(String(init?.body))).toEqual({ admission: "disabled" });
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

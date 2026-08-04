/**
 * Previewing as the organizer, and as an attendee.
 *
 * The document is the same in both. What differs is everything around it, and
 * that is the part an organizer gets wrong — they approve a workshop having
 * only ever seen it with their own controls on screen, then find in the room
 * that the attendee view has no Next on it yet.
 *
 * So "Preview as attendee" has to mean exactly what an attendee sees, gate and
 * all, rather than the same frame with a different label.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ExperiencePreview } from "@/components/ExperienceStep";
import type { Workshop } from "@/lib/api";

function workshop(overrides: Partial<Workshop> = {}): Workshop {
  return {
    id: "wk1",
    workspace_id: "ws1",
    title: "Enterprise AI Discovery",
    join_code: "ABC123",
    status: "live",
    origin: "new",
    source_workshop_ids: [],
    scheduled_at: null,
    duration_minutes: null,
    scheduled_ends_at: null,
    admission: "enabled",
    closed_reason: null,
    live_version_id: "v1",
    analysis_version_id: null,
    stage_gate: "locked",
    open_to_attendees: true,
    created_at: "2026-08-01T10:00:00Z",
    ...overrides,
  };
}

function show(
  props: Partial<React.ComponentProps<typeof ExperiencePreview>> = {},
) {
  return render(
    <ExperiencePreview
      contentUrl="http://content.test/v/1?token=t"
      workshop={workshop()}
      role="organizer"
      onRole={vi.fn()}
      {...props}
    />,
  );
}

describe("previewing the experience", () => {
  it("offers both roles", () => {
    show();

    expect(screen.getByRole("button", { name: /as organiser/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /as attendee/i })).toBeInTheDocument();
  });

  it("switches when the other role is chosen", () => {
    const onRole = vi.fn();
    show({ onRole });

    fireEvent.click(screen.getByRole("button", { name: /as attendee/i }));

    expect(onRole).toHaveBeenCalledWith("attendee");
  });

  it("shows the attendee's own bar in attendee mode", () => {
    show({ role: "attendee" });

    for (const label of ["Vote", "Ask", "Lab", "Score"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
  });

  it("does not show the attendee bar to the organiser", () => {
    show({ role: "organizer" });

    expect(screen.queryByText("Vote")).not.toBeInTheDocument();
  });

  it("withholds Next from the attendee while the gate is locked", () => {
    // The failure this exists to catch: approving a workshop having only seen
    // it with organizer controls on screen.
    show({
      role: "attendee",
      workshop: workshop({ analysis_version_id: "v2", stage_gate: "locked" }),
    });

    expect(screen.queryByText(/next/i)).not.toBeInTheDocument();
  });

  it("shows the attendee a Next once the gate is open", () => {
    show({
      role: "attendee",
      workshop: workshop({ analysis_version_id: "v2", stage_gate: "allowed" }),
    });

    expect(screen.getByText(/next/i)).toBeInTheDocument();
  });

  it("shows the organiser Next and Allow whatever the gate says", () => {
    show({
      role: "organizer",
      workshop: workshop({ analysis_version_id: "v2", stage_gate: "locked" }),
    });

    expect(screen.getByText(/next/i)).toBeInTheDocument();
    expect(screen.getByText(/allow/i)).toBeInTheDocument();
  });

  it("says the preview is a preview rather than working controls", () => {
    show({ role: "attendee" });

    expect(screen.getByText(/preview/i)).toBeInTheDocument();
  });
});

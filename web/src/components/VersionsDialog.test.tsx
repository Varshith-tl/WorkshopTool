/**
 * Going back to an earlier version.
 *
 * The dialog used to read `enabled_at` as "this is the one the room is on".
 * It is not — it records that a version was published at some point, so after
 * a revert several versions carry it. That mistake did two things: it labelled
 * every published version "live", and it hid "Make live" on exactly the
 * versions an organizer would want to go back to.
 */

import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { VersionsDialog } from "@/components/ExperienceStep";
import type { WorkshopVersion } from "@/lib/api";

function version(ordinal: number, enabled: boolean): WorkshopVersion {
  return {
    id: `v${ordinal}`,
    workshop_id: "w1",
    ordinal,
    kind: "primary",
    enabled_at: enabled ? "2026-08-01T10:00:00Z" : null,
    created_at: "2026-08-01T10:00:00Z",
  };
}

/** Two versions have been published; the organizer reverted to the first. */
const reverted = [version(1, true), version(2, true)];

function open(props: Partial<React.ComponentProps<typeof VersionsDialog>> = {}) {
  return render(
    <VersionsDialog
      versions={reverted}
      selectedId={null}
      liveVersionId="v1"
      onClose={() => {}}
      onSelect={() => {}}
      onMakeLive={() => {}}
      busy={false}
      {...props}
    />,
  );
}

describe("the versions dialog", () => {
  it("marks only the version the room is actually on", () => {
    open();

    expect(screen.getAllByText("live")).toHaveLength(1);
  });

  it("offers to go back to a version that was live before", () => {
    const onMakeLive = vi.fn();
    open({ onMakeLive });

    // v2 was published, then reverted away from. It must be reachable again.
    const rows = screen.getAllByRole("listitem");
    const second = rows.find((row) => row.textContent?.includes("v2"));
    fireEvent.click(within(second!).getByText("Make live"));

    expect(onMakeLive).toHaveBeenCalledWith("v2");
  });

  it("does not offer to re-publish the version already in front of the room", () => {
    open();

    const rows = screen.getAllByRole("listitem");
    const first = rows.find((row) => row.textContent?.includes("v1"));
    expect(within(first!).queryByText("Make live")).toBeNull();
  });
});

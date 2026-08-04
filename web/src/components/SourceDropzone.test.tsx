/**
 * The drop zone is a trust boundary with a slow failure mode: a file that the
 * server will reject after a 25MB upload. These cover the rejection paths, the
 * multi-file case, and the drag counting that makes the highlight stable.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SourceDropzone, formatSize } from "@/components/SourceDropzone";

function file(name: string, type: string, size = 10) {
  const f = new File(["x".repeat(size)], name, { type });
  // jsdom computes size from the parts; override for the large-file case.
  Object.defineProperty(f, "size", { value: size });
  return f;
}

function drop(target: HTMLElement, files: File[]) {
  fireEvent.drop(target, { dataTransfer: { files } });
}

function zone() {
  return screen.getByRole("button", { name: /drop files here or press to browse/i });
}

describe("accepting files", () => {
  it("hands over a dropped file", () => {
    const onFiles = vi.fn();
    render(<SourceDropzone onFiles={onFiles} />);

    drop(zone(), [file("brief.pdf", "application/pdf")]);

    expect(onFiles).toHaveBeenCalledWith([expect.objectContaining({ name: "brief.pdf" })]);
  });

  it("hands over every file when several are dropped at once", () => {
    const onFiles = vi.fn();
    render(<SourceDropzone onFiles={onFiles} />);

    drop(zone(), [
      file("a.pdf", "application/pdf"),
      file("b.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ]);

    expect(onFiles.mock.calls[0][0]).toHaveLength(2);
  });

  it("accepts a file the browser gave no MIME type for, by extension", () => {
    const onFiles = vi.fn();
    render(<SourceDropzone onFiles={onFiles} />);

    drop(zone(), [file("notes.md", "")]);

    expect(onFiles).toHaveBeenCalled();
  });
});

describe("rejecting files", () => {
  it("refuses a type the server cannot read, and says which", () => {
    const onFiles = vi.fn();
    render(<SourceDropzone onFiles={onFiles} />);

    drop(zone(), [file("photo.png", "image/png")]);

    expect(onFiles).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(/photo\.png is not a supported type/i);
  });

  it("refuses a file over the 25MB limit before uploading it", () => {
    const onFiles = vi.fn();
    render(<SourceDropzone onFiles={onFiles} />);

    drop(zone(), [file("huge.pdf", "application/pdf", 26 * 1024 * 1024)]);

    expect(onFiles).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(/the limit is 25MB/i);
  });

  it("refuses an empty file", () => {
    const onFiles = vi.fn();
    render(<SourceDropzone onFiles={onFiles} />);

    drop(zone(), [file("empty.txt", "text/plain", 0)]);

    expect(onFiles).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(/empty\.txt is empty/i);
  });

  it("still uploads the good files when one in the batch is bad", () => {
    const onFiles = vi.fn();
    render(<SourceDropzone onFiles={onFiles} />);

    drop(zone(), [file("good.pdf", "application/pdf"), file("bad.png", "image/png")]);

    expect(onFiles.mock.calls[0][0]).toEqual([expect.objectContaining({ name: "good.pdf" })]);
    expect(screen.getByRole("alert")).toHaveTextContent(/bad\.png/i);
  });

  it("ignores a drop while an upload is already running", () => {
    const onFiles = vi.fn();
    render(<SourceDropzone onFiles={onFiles} busy />);

    drop(zone(), [file("brief.pdf", "application/pdf")]);

    expect(onFiles).not.toHaveBeenCalled();
  });
});

describe("the drag state", () => {
  it("stays armed while the pointer crosses child elements", () => {
    render(<SourceDropzone onFiles={vi.fn()} />);
    const target = zone();

    // Entering the zone, then a child, then leaving the child: still inside.
    fireEvent.dragEnter(target);
    fireEvent.dragEnter(target);
    fireEvent.dragLeave(target);

    expect(target).toHaveTextContent(/drop to add/i);
  });

  it("disarms once the pointer has actually left", () => {
    render(<SourceDropzone onFiles={vi.fn()} />);
    const target = zone();

    fireEvent.dragEnter(target);
    fireEvent.dragLeave(target);

    expect(target).toHaveTextContent(/drag files here/i);
  });
});

describe("formatSize", () => {
  it.each([
    [512, "512 B"],
    [2048, "2 KB"],
    [5 * 1024 * 1024, "5.0 MB"],
  ])("renders %i as %s", (bytes, expected) => {
    expect(formatSize(bytes)).toBe(expected);
  });
});

"use client";

/**
 * Where the organizer hands over whatever the customer sent.
 *
 * Drag-and-drop is the primary gesture and the whole panel is the target — a
 * small "browse" link inside a large inert box is the usual way this gets
 * built, and it wastes the area the user is already aiming at. Clicking
 * anywhere still opens the file picker, because not everyone drags.
 *
 * Uploads are validated here AND on the server. This copy exists to fail in
 * under a second instead of after a 25MB round trip; the server's copy is the
 * one that actually protects anything.
 */

import { useCallback, useRef, useState } from "react";
import { cx } from "@/components/ui";

/** Mirrors SUPPORTED_TYPES in api/app/services/storage.py. */
const ACCEPTED: Record<string, string> = {
  "text/plain": "TXT",
  "text/markdown": "MD",
  "application/pdf": "PDF",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "DOCX",
};

/** Mirrors MAX_UPLOAD_BYTES. */
const MAX_BYTES = 25 * 1024 * 1024;

const ACCEPT_ATTR = ".pdf,.docx,.txt,.md," + Object.keys(ACCEPTED).join(",");

/**
 * Browsers are inconsistent about the MIME type of .md and sometimes .txt,
 * so fall back to the extension rather than rejecting a file we can read.
 */
function unsupportedReason(file: File): string | null {
  const byType = file.type && ACCEPTED[file.type];
  const byExtension = /\.(pdf|docx|txt|md)$/i.test(file.name);
  if (!byType && !byExtension) {
    return `${file.name} is not a supported type. Use PDF, DOCX, TXT or MD.`;
  }
  if (file.size > MAX_BYTES) {
    return `${file.name} is ${formatSize(file.size)} — the limit is 25MB.`;
  }
  if (file.size === 0) {
    return `${file.name} is empty.`;
  }
  return null;
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function SourceDropzone({
  onFiles,
  busy,
  disabled,
}: {
  /** Called with every file that passed local validation. */
  onFiles: (files: File[]) => void | Promise<void>;
  busy?: boolean;
  disabled?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [rejected, setRejected] = useState<string[]>([]);
  // dragenter/dragleave fire for every child element the pointer crosses, so a
  // boolean flag flickers. Counting enters and leaves is the fix.
  const depth = useRef(0);

  const accept = useCallback(
    (list: FileList | null) => {
      const files = Array.from(list ?? []);
      if (!files.length) return;
      const problems = files.map(unsupportedReason).filter((r): r is string => r !== null);
      const usable = files.filter((f) => unsupportedReason(f) === null);
      setRejected(problems);
      if (usable.length) void onFiles(usable);
    },
    [onFiles],
  );

  const inert = disabled || busy;

  return (
    <div>
      <div
        onDragEnter={(e) => {
          e.preventDefault();
          depth.current += 1;
          if (!inert) setDragging(true);
        }}
        onDragOver={(e) => e.preventDefault()}
        onDragLeave={(e) => {
          e.preventDefault();
          depth.current -= 1;
          if (depth.current <= 0) setDragging(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          depth.current = 0;
          setDragging(false);
          if (!inert) accept(e.dataTransfer.files);
        }}
        onClick={() => !inert && inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            if (!inert) inputRef.current?.click();
          }
        }}
        role="button"
        tabIndex={inert ? -1 : 0}
        aria-disabled={inert || undefined}
        aria-label="Add material — drop files here or press to browse"
        className={cx(
          "block w-full border border-dashed px-8 py-12 text-center transition-colors",
          inert
            ? "cursor-not-allowed border-line opacity-60"
            : "cursor-pointer border-line-strong hover:border-text-mute",
          // The one moment this panel is allowed to go red: the drop is armed.
          dragging && !inert && "border-signal bg-signal/5",
        )}
      >
        <p className="meta uppercase tracking-[0.14em] text-text-hi">
          {busy ? "Uploading…" : dragging ? "Drop to add" : "Drag files here"}
        </p>
        <p className="meta mt-3 text-text-mute">
          {busy ? " " : "or click to browse · PDF, DOCX, TXT, MD · up to 25MB"}
        </p>
      </div>

      <input
        ref={inputRef}
        type="file"
        multiple
        className="hidden"
        accept={ACCEPT_ATTR}
        onChange={(e) => {
          accept(e.target.files);
          // Let the same file be chosen again after a remove.
          e.target.value = "";
        }}
      />

      {rejected.length ? (
        <ul role="alert" className="mt-4">
          {rejected.map((reason) => (
            <li key={reason} className="meta border-l-2 border-signal pl-3 text-signal-ink">
              {reason}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

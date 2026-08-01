"use client";

/**
 * Company intelligence.
 *
 * The research agent does not exist yet; this is the shell it fills. Documents
 * are uploaded and their text extracted with no AI involved, and every field
 * carries provenance so a consultant can correct the AI without destroying
 * what it originally said.
 */

import Link from "next/link";
import { use, useCallback, useEffect, useRef, useState } from "react";
import { AccentRule, Button, ErrorNote, Kicker, cx } from "@/components/ui";
import {
  ApiError,
  type ResearchField,
  type WorkshopDocument,
  api,
  uploadDocument,
} from "@/lib/api";

export default function IntelligencePage({
  params,
}: {
  params: Promise<{ workspaceId: string }>;
}) {
  const { workspaceId } = use(params);
  const base = `/api/v1/workspaces/${workspaceId}`;

  const [documents, setDocuments] = useState<WorkshopDocument[]>([]);
  const [fields, setFields] = useState<ResearchField[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    const [d, f] = await Promise.all([
      api.get<WorkshopDocument[]>(`${base}/documents`).catch(() => []),
      api.get<ResearchField[]>(`${base}/research`).catch(() => []),
    ]);
    setDocuments(d);
    setFields(f);
  }, [base]);

  useEffect(() => {
    refresh().catch((e: ApiError) => setError(e.message));
  }, [refresh]);

  async function onUpload(file: File) {
    setBusy(true);
    setError(null);
    try {
      await uploadDocument(workspaceId, file);
      await refresh();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Upload failed.");
    } finally {
      setBusy(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  return (
    <main>
      <section className="shell pt-[78px] md:pt-[116px]">
        <Link
          href={`/w/${workspaceId}`}
          className="meta uppercase text-text-mute-light hover:text-signal"
        >
          ← Workspace
        </Link>
        <h1 className="display-1 mt-8 text-text-hi-light">Company intelligence</h1>
        <AccentRule className="mt-8" />
        <p className="measure-lede mt-8">
          What we know about the customer, and where it came from. The research agent produces a
          first draft; a consultant corrects it. Both are recorded.
        </p>
      </section>

      <section className="shell pt-[78px]">
        <Kicker tone="light">Source documents</Kicker>
        <p className="measure-lede mt-4">
          PDF, Word, Markdown or plain text. Text is extracted on upload — no AI involved.
        </p>
        <div className="mt-8">
          <input
            ref={fileInput}
            type="file"
            accept=".pdf,.docx,.txt,.md,text/plain,text/markdown,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void onUpload(file);
            }}
          />
          <Button onClick={() => fileInput.current?.click()} disabled={busy}>
            {busy ? "Uploading…" : "Upload a document →"}
          </Button>
        </div>
        {error ? <ErrorNote>{error}</ErrorNote> : null}

        <ul className="mt-10 border-t border-paper-line">
          {documents.length === 0 ? (
            <li className="py-10">
              <p className="meta text-text-mute-light">
                Nothing uploaded yet. Anything the customer sends over goes here.
              </p>
            </li>
          ) : (
            documents.map((document) => (
              <li key={document.id} className="wipe border-b border-paper-line">
                <div className="py-6 pl-6">
                  <div className="flex flex-wrap items-baseline justify-between gap-4">
                    <p className="display-3 text-text-hi-light">{document.filename}</p>
                    <span className="meta uppercase text-text-mute-light">
                      {Math.max(1, Math.round(document.size_bytes / 1024))} KB ·{" "}
                      {document.extraction_status}
                    </span>
                  </div>
                  {document.extracted_text ? (
                    <p className="measure mt-3 text-[15px] text-text-lo-light">
                      {document.extracted_text.slice(0, 240)}
                      {document.extracted_text.length > 240 ? "…" : ""}
                    </p>
                  ) : null}
                </div>
              </li>
            ))
          )}
        </ul>
      </section>

      <section className="shell py-[116px]">
        <Kicker tone="light">Research</Kicker>
        {fields.length === 0 ? (
          <p className="measure-lede mt-6">
            No research yet. The research agent will populate this; every field it writes can then
            be corrected here, and reverted.
          </p>
        ) : (
          <ul className="mt-8 border-t border-paper-line">
            {fields.map((field) => (
              <ResearchRow key={field.path} base={base} field={field} onChanged={refresh} />
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}

function ResearchRow({
  base,
  field,
  onChanged,
}: {
  base: string;
  field: ResearchField;
  onChanged: () => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(field.value);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setError(null);
    try {
      await api.put(`${base}/research/${field.path}`, { value });
      setEditing(false);
      await onChanged();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not save that change.");
    }
  }

  return (
    <li className="border-b border-paper-line py-6">
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <p className="meta uppercase text-text-mute-light">{field.path.replace(/_/g, " ")}</p>
        <div className="flex items-center gap-4">
          <span
            className={cx(
              "meta uppercase",
              field.source === "human" ? "text-signal-deep" : "text-text-mute-light",
            )}
          >
            {field.source === "human" ? "edited" : "from AI"}
          </span>
          {field.source === "human" ? (
            <button
              onClick={async () => {
                await api.post(`${base}/research/${field.path}/revert`);
                await onChanged();
              }}
              className="meta uppercase text-text-mute-light hover:text-signal"
            >
              Revert
            </button>
          ) : null}
          <button
            onClick={() => setEditing((e) => !e)}
            className="meta uppercase text-text-mute-light hover:text-signal"
          >
            {editing ? "Cancel" : "Edit"}
          </button>
        </div>
      </div>

      {editing ? (
        <div className="mt-4">
          <textarea
            className="w-full border-b border-paper-line bg-transparent py-3 text-[16px] text-text-hi-light outline-none focus:border-signal"
            rows={4}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          <Button className="mt-4" onClick={save} disabled={!value.trim()}>
            Save →
          </Button>
          {error ? <ErrorNote>{error}</ErrorNote> : null}
        </div>
      ) : (
        <p className="measure mt-3 text-[16px] text-text-hi-light">{field.value}</p>
      )}
    </li>
  );
}

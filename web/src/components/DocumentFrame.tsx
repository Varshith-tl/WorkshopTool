"use client";

/**
 * The sandboxed frame that renders generated workshop documents.
 *
 * Technical PRD §3. Two things make this safe, and neither is "we trust the model":
 *
 *   1. `sandbox="allow-scripts"` WITHOUT `allow-same-origin` puts the document in
 *      an opaque origin — no cookies, no storage, no same-origin reads.
 *   2. The CSP sets `connect-src 'none'`, so generated JavaScript cannot make a
 *      network request at all.
 *
 * Interactivity therefore cannot come from the document calling our API. It comes
 * from the host SDK below, which only postMessages to this parent. The parent
 * validates every message and makes the authenticated call itself — so no token
 * or workspace id ever exists inside AI-authored code.
 *
 * The document is served from the CONTENT HOST when a `src` is supplied — a
 * different origin with no session auth, reached with a short-lived capability
 * token. `srcDoc` remains the fallback for previews of unsaved content, where
 * the opaque origin is still doing the real work.
 */

import { useCallback, useEffect, useRef } from "react";
import { useTheme } from "@/components/theme";

const CSP = [
  "default-src 'none'",
  "script-src 'unsafe-inline'",
  "style-src 'unsafe-inline'",
  "img-src data: https://storage.googleapis.com",
  "font-src 'self'",
  "connect-src 'none'",
  "frame-src 'none'",
  "form-action 'none'",
  "base-uri 'none'",
].join("; ");

/** Injected above the generated body. The only route out of the sandbox. */
const HOST_SDK = `
<script>
(function () {
  function send(type, payload) {
    parent.postMessage({ source: "workshop-sdk", type: type, payload: payload }, "*");
  }
  window.workshop = {
    submitPainPoint: function (text, category) { send("SUBMIT_PAIN_POINT", { text: text, category: category }); },
    vote: function (pollId, optionId) { send("VOTE", { pollId: pollId, optionId: optionId }); },
    askQuestion: function (text) { send("ASK_QUESTION", { text: text }); },
    ready: function () { send("READY", { sections: document.querySelectorAll("[data-section]").length }); },
  };
  window.addEventListener("message", function (event) {
    var msg = event.data;
    if (!msg || msg.source !== "workshop-host") return;
    // The host owns the theme; the document renders in whichever one it is told.
    if (msg.type === "SET_THEME") {
      document.documentElement.setAttribute("data-theme", msg.payload.theme);
    }
    if (msg.type === "GOTO_SECTION") {
      var target = document.querySelectorAll("[data-section]")[msg.payload.index];
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });
  window.addEventListener("load", function () { window.workshop.ready(); });
})();
</script>`;

export type HostMessage =
  | { type: "SUBMIT_PAIN_POINT"; payload: { text: string; category: string } }
  | { type: "VOTE"; payload: { pollId: string; optionId: string } }
  | { type: "ASK_QUESTION"; payload: { text: string } }
  | { type: "READY"; payload: { sections: number } };

function buildDocument(html: string) {
  const meta = `<meta http-equiv="Content-Security-Policy" content="${CSP}">`;
  // The SDK goes first so a document that never calls it still cannot reach out.
  if (html.includes("</head>")) return html.replace("</head>", `${meta}</head>`) + HOST_SDK;
  return `${meta}${HOST_SDK}${html}`;
}

export function DocumentFrame({
  html,
  src,
  title,
  className,
  style,
  onMessage,
  goToSection,
}: {
  /** Inline fallback. Ignored when `src` is set. */
  html?: string;
  /** Content-host URL, including its capability token. Preferred. */
  src?: string;
  title: string;
  className?: string;
  style?: React.CSSProperties;
  onMessage?: (message: HostMessage) => void;
  goToSection?: number;
}) {
  const ref = useRef<HTMLIFrameElement>(null);
  const { theme } = useTheme();

  // The document is on an opaque origin and cannot see our stylesheet, so the
  // theme is pushed to it. Changes mid-session are broadcast by the toggle
  // itself; this covers the first paint of a frame that has just loaded.
  const sendTheme = useCallback(() => {
    ref.current?.contentWindow?.postMessage(
      { source: "workshop-host", type: "SET_THEME", payload: { theme } },
      "*",
    );
  }, [theme]);

  useEffect(sendTheme, [sendTheme]);

  useEffect(() => {
    function handle(event: MessageEvent) {
      // Only trust messages from *this* frame, and only our closed protocol.
      if (!ref.current || event.source !== ref.current.contentWindow) return;
      const data = event.data as { source?: string; type?: string; payload?: unknown };
      if (data?.source !== "workshop-sdk" || typeof data.type !== "string") return;
      onMessage?.(data as HostMessage);
    }
    window.addEventListener("message", handle);
    return () => window.removeEventListener("message", handle);
  }, [onMessage]);

  useEffect(() => {
    if (goToSection === undefined) return;
    ref.current?.contentWindow?.postMessage(
      { source: "workshop-host", type: "GOTO_SECTION", payload: { index: goToSection } },
      "*",
    );
  }, [goToSection]);

  return (
    <iframe
      ref={ref}
      title={title}
      className={className}
      style={style}
      onLoad={sendTheme}
      sandbox="allow-scripts"
      {...(src
        ? { src }
        : { srcDoc: buildDocument(html ?? "") })}
    />
  );
}

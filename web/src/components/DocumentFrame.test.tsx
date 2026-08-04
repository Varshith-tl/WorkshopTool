/**
 * The sandbox bridge — the trust boundary in this application.
 *
 * Generated documents are AI-authored from partly customer-supplied input. The
 * only route from that document to anything privileged is the postMessage
 * protocol below, so these are the tests that matter most in the frontend:
 * if the parent can be made to accept a message it should not, every other
 * control in Technical PRD §3 is moot.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DocumentFrame } from "./DocumentFrame";

const HTML = "<h1>Acme</h1>";

function getFrame() {
  return screen.getByTitle("doc") as HTMLIFrameElement;
}

describe("sandboxing", () => {
  it("renders in an opaque origin: allow-scripts WITHOUT allow-same-origin", () => {
    render(<DocumentFrame html={HTML} title="doc" />);

    const sandbox = getFrame().getAttribute("sandbox");

    expect(sandbox).toBe("allow-scripts");
    // With allow-same-origin the document could read cookies and storage, and
    // every other guarantee in §3 collapses.
    expect(sandbox).not.toContain("allow-same-origin");
  });

  it("forbids all network access from generated code", () => {
    render(<DocumentFrame html={HTML} title="doc" />);

    const doc = getFrame().getAttribute("srcdoc") ?? "";

    expect(doc).toContain("connect-src 'none'");
    expect(doc).toContain("default-src 'none'");
    expect(doc).toContain("form-action 'none'");
  });

  it("injects the host SDK so the document never needs credentials", () => {
    render(<DocumentFrame html={HTML} title="doc" />);

    const doc = getFrame().getAttribute("srcdoc") ?? "";

    expect(doc).toContain("window.workshop");
    expect(doc).toContain("submitPainPoint");
    expect(doc).toContain(HTML);
  });

  it("puts the CSP inside <head> when the document has one", () => {
    render(
      <DocumentFrame html="<html><head><title>x</title></head><body>hi</body></html>" title="doc" />,
    );

    const doc = getFrame().getAttribute("srcdoc") ?? "";

    expect(doc).toMatch(/<meta http-equiv="Content-Security-Policy"[\s\S]*<\/head>/);
  });
});

describe("the message protocol", () => {
  /** Deliver a message as if it came from somewhere other than the frame. */
  function postFromElsewhere(data: unknown) {
    window.dispatchEvent(new MessageEvent("message", { data, source: window }));
  }

  it("accepts a well-formed message from its own frame", () => {
    const onMessage = vi.fn();
    render(<DocumentFrame html={HTML} title="doc" onMessage={onMessage} />);
    const frame = getFrame();

    window.dispatchEvent(
      new MessageEvent("message", {
        data: { source: "workshop-sdk", type: "SUBMIT_PAIN_POINT", payload: { text: "x" } },
        source: frame.contentWindow,
      }),
    );

    expect(onMessage).toHaveBeenCalledTimes(1);
    expect(onMessage.mock.calls[0][0].type).toBe("SUBMIT_PAIN_POINT");
  });

  it("ignores a message from a different window", () => {
    const onMessage = vi.fn();
    render(<DocumentFrame html={HTML} title="doc" onMessage={onMessage} />);

    postFromElsewhere({ source: "workshop-sdk", type: "SUBMIT_PAIN_POINT", payload: {} });

    expect(onMessage).not.toHaveBeenCalled();
  });

  it("ignores a message without the protocol marker", () => {
    const onMessage = vi.fn();
    render(<DocumentFrame html={HTML} title="doc" onMessage={onMessage} />);
    const frame = getFrame();

    window.dispatchEvent(
      new MessageEvent("message", {
        data: { type: "SUBMIT_PAIN_POINT", payload: {} },
        source: frame.contentWindow,
      }),
    );

    expect(onMessage).not.toHaveBeenCalled();
  });

  it("ignores a message spoofing a different source name", () => {
    const onMessage = vi.fn();
    render(<DocumentFrame html={HTML} title="doc" onMessage={onMessage} />);
    const frame = getFrame();

    window.dispatchEvent(
      new MessageEvent("message", {
        data: { source: "workshop-host", type: "GOTO_SECTION", payload: { index: 3 } },
        source: frame.contentWindow,
      }),
    );

    expect(onMessage).not.toHaveBeenCalled();
  });

  it.each([null, undefined, "a string", 42, { source: "workshop-sdk" }])(
    "ignores malformed payload %s",
    (data) => {
      const onMessage = vi.fn();
      render(<DocumentFrame html={HTML} title="doc" onMessage={onMessage} />);
      const frame = getFrame();

      window.dispatchEvent(new MessageEvent("message", { data, source: frame.contentWindow }));

      expect(onMessage).not.toHaveBeenCalled();
    },
  );

  it("stops listening once unmounted", () => {
    const onMessage = vi.fn();
    const { unmount } = render(<DocumentFrame html={HTML} title="doc" onMessage={onMessage} />);
    const frame = getFrame();
    unmount();

    window.dispatchEvent(
      new MessageEvent("message", {
        data: { source: "workshop-sdk", type: "READY", payload: { sections: 1 } },
        source: frame.contentWindow,
      }),
    );

    expect(onMessage).not.toHaveBeenCalled();
  });
});

describe("the content host", () => {
  it("renders from src when a content URL is given, not srcDoc", () => {
    render(<DocumentFrame src="http://content.test/v/abc?token=t" title="doc" />);
    const frame = getFrame();

    expect(frame).toHaveAttribute("src", "http://content.test/v/abc?token=t");
    expect(frame).not.toHaveAttribute("srcdoc");
  });

  it("stays sandboxed when served from the content host", () => {
    // The separate origin is defence in depth; the opaque origin is the control.
    render(<DocumentFrame src="http://content.test/v/abc?token=t" title="doc" />);

    expect(getFrame().getAttribute("sandbox")).toBe("allow-scripts");
  });

  it("still enforces the protocol for content-host frames", () => {
    const onMessage = vi.fn();
    render(
      <DocumentFrame src="http://content.test/v/abc?token=t" title="doc" onMessage={onMessage} />,
    );

    window.dispatchEvent(
      new MessageEvent("message", {
        data: { source: "workshop-sdk", type: "READY", payload: { sections: 2 } },
        source: window,
      }),
    );

    expect(onMessage).not.toHaveBeenCalled();
  });
});

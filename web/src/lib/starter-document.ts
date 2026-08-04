/**
 * A placeholder Workshop Experience.
 *
 * The generator agent (built by the agent team) replaces this entirely. It exists
 * so the three modes have real content to frame before any agent is wired up —
 * and so the Tilicho tokens are visible inside the sandbox, where the app's
 * stylesheet cannot reach.
 */
export function starterDocument(title: string) {
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${escapeHtml(title)}</title>
<style>
  /* The host owns the theme and pushes it in as [data-theme] via the SDK. The
     media query only covers the instant before that message arrives. */
  :root { --signal:#E00917;
          --surface:#0A0E16; --line:rgba(255,255,255,.09);
          --hi:#EBEEF3; --lo:#8A96A6; --mute:#5E6A7A; }
  @media (prefers-color-scheme: light) {
    :root { --surface:#F2F3F1; --line:rgba(10,14,22,.10);
            --hi:#11161E; --lo:#525C69; --mute:#8A929C; }
  }
  [data-theme="dark"] { --surface:#0A0E16; --line:rgba(255,255,255,.09);
                        --hi:#EBEEF3; --lo:#8A96A6; --mute:#5E6A7A; }
  [data-theme="light"] { --surface:#F2F3F1; --line:rgba(10,14,22,.10);
                         --hi:#11161E; --lo:#525C69; --mute:#8A929C; }
  * { box-sizing:border-box; margin:0; }
  body { background:var(--surface); color:var(--hi);
         font-family:'IBM Plex Sans',ui-sans-serif,system-ui,sans-serif; line-height:1.65; }
  section { min-height:100vh; display:flex; flex-direction:column; justify-content:center;
            max-width:1180px; margin:0 auto; padding:78px 28px; position:relative; }
  section + section { border-top:1px solid var(--line); }
  .kicker { font-family:'IBM Plex Mono',ui-monospace,monospace; font-size:11px; font-weight:500;
            text-transform:uppercase; letter-spacing:.22em; color:var(--mute); }
  h1 { font-family:'Space Grotesk',ui-sans-serif,sans-serif; font-weight:600; letter-spacing:-.02em;
       font-size:clamp(38px,5.4vw,66px); line-height:1.02; margin-top:24px; }
  h2 { font-family:'Space Grotesk',ui-sans-serif,sans-serif; font-weight:600; letter-spacing:-.015em;
       font-size:clamp(26px,3.2vw,40px); line-height:1.1; max-width:20ch; margin-top:24px; }
  p { color:var(--lo); max-width:56ch; margin-top:24px; }
  .rule { width:64px; height:3px; background:var(--signal); margin-top:32px; }
  .ghost { position:absolute; right:28px; bottom:40px; font-family:'Space Grotesk',sans-serif;
           font-weight:600; font-size:clamp(120px,22vw,320px); line-height:.8; letter-spacing:-.04em;
           opacity:.04; user-select:none; pointer-events:none; }
  ul { margin-top:32px; padding:0; list-style:none; max-width:70ch; }
  li { border-top:1px solid var(--line); padding:18px 0; color:var(--lo); }
  li b { color:var(--hi); font-weight:500; }
</style></head>
<body>
<!-- workshop-sdk -->
<section data-section="0">
  <p class="kicker">Enterprise AI Workshop</p>
  <h1>${escapeHtml(title)}</h1>
  <div class="rule"></div>
  <p>Placeholder content. The workshop generator agent replaces this with a
     Workshop Experience built from the customer's company intelligence.</p>
  <div class="ghost" aria-hidden="true">01</div>
</section>

<section data-section="1">
  <p class="kicker">What we will cover</p>
  <h2>From AI awareness to an investment case, in one session</h2>
  <ul>
    <li><b>Where AI is already working</b> — in your industry, not in general</li>
    <li><b>Hands-on with Google AI</b> — you build, we do not demo at you</li>
    <li><b>Your opportunities</b> — captured from this room, clustered and ranked</li>
    <li><b>The economics</b> — effort, cost, payback, and a recommendation</li>
  </ul>
  <div class="ghost" aria-hidden="true">02</div>
</section>

<section data-section="2">
  <p class="kicker">Your turn</p>
  <h2>What takes too long, breaks too often, or eats the week?</h2>
  <p>Add what you see from where you sit. Everything contributed here becomes part
     of the opportunity backlog — and the proposal you leave with.</p>
  <div class="ghost" aria-hidden="true">03</div>
</section>
</body></html>`;
}

function escapeHtml(value: string) {
  return value.replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!,
  );
}

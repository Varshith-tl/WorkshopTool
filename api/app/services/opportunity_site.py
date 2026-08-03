"""The second website: what the room said, grouped, with a number on it.

The document is served from the content host under `connect-src 'none'` inside
a sandbox with no `allow-same-origin`. It therefore cannot fetch anything —
which is a feature, and the reason the themes and their assumptions are baked
into the page as JSON. Pressing a theme recalculates in the page from those
assumptions; there is no request to make and nothing to leak.

Recalculating in the browser rather than printing fixed figures is deliberate.
The room asks "what if it were three hours, not four" and the answer should
change in front of them — a slide cannot do that, and it is the whole argument
for the workshop being a website.

The formula here mirrors services/economics.py. That duplication is real and
worth naming: one copy runs on the server for the API and the proposal, one
runs in a sandbox that cannot call it. If the model changes, both move.
"""

from __future__ import annotations

import json
from dataclasses import asdict

from app.services.economics import Economics

_STYLE = """
  :root { --signal:#E00917;
          --surface:#0A0E16; --surface-2:#0F141E; --line:rgba(255,255,255,.09);
          --hi:#EBEEF3; --lo:#8A96A6; --mute:#5E6A7A; --good:#39B98A; }
  @media (prefers-color-scheme: light) {
    :root { --surface:#F2F3F1; --surface-2:#FBFBFA; --line:rgba(10,14,22,.10);
            --hi:#11161E; --lo:#525C69; --mute:#8A929C; }
  }
  [data-theme="dark"] { --surface:#0A0E16; --surface-2:#0F141E; --line:rgba(255,255,255,.09);
                        --hi:#EBEEF3; --lo:#8A96A6; --mute:#5E6A7A; }
  [data-theme="light"] { --surface:#F2F3F1; --surface-2:#FBFBFA; --line:rgba(10,14,22,.10);
                         --hi:#11161E; --lo:#525C69; --mute:#8A929C; }
  * { box-sizing:border-box; margin:0; }
  body { background:var(--surface); color:var(--lo);
         font-family:'IBM Plex Sans',ui-sans-serif,system-ui,sans-serif; line-height:1.65; }
  .shell { max-width:1180px; margin:0 auto; padding:78px 28px; }
  .kicker { font-family:'IBM Plex Mono',ui-monospace,monospace; font-size:11px; font-weight:500;
            text-transform:uppercase; letter-spacing:.22em; color:var(--mute); }
  .meta { font-family:'IBM Plex Mono',ui-monospace,monospace; font-size:11.5px;
          letter-spacing:.04em; color:var(--mute); }
  h1 { font-family:'Space Grotesk',ui-sans-serif,sans-serif; font-weight:600; letter-spacing:-.02em;
       font-size:clamp(38px,5.4vw,66px); line-height:1.02; margin-top:24px; color:var(--hi); }
  h2 { font-family:'Space Grotesk',ui-sans-serif,sans-serif; font-weight:600; letter-spacing:-.01em;
       font-size:19px; line-height:1.25; color:var(--hi); }
  p.lede { max-width:56ch; margin-top:24px; }
  .rule { width:64px; height:3px; background:var(--signal); margin-top:32px; }
  .split { display:grid; gap:40px; margin-top:56px; }
  @media (min-width:900px) { .split { grid-template-columns:minmax(0,1fr) 420px; } }
  .themes { border-top:1px solid var(--line); list-style:none; padding:0; }
  .theme { border-bottom:1px solid var(--line); }
  .theme button { width:100%; text-align:left; background:none; border:0; cursor:pointer;
                  padding:22px 0; color:inherit; font:inherit; display:flex;
                  justify-content:space-between; gap:24px; align-items:baseline; }
  .theme[aria-selected="true"] { border-left:2px solid var(--signal); padding-left:18px; }
  .theme[aria-selected="true"] h2 { color:var(--hi); }
  .voices { font-family:'IBM Plex Mono',monospace; font-size:11.5px; color:var(--mute);
            white-space:nowrap; }
  .panel { border:1px solid var(--line); background:var(--surface-2); padding:28px;
           align-self:start; position:sticky; top:28px; }
  .headline { font-family:'Space Grotesk',sans-serif; font-weight:600; letter-spacing:-.02em;
              font-size:40px; line-height:1; color:var(--hi); margin-top:8px; }
  .headline.good { color:var(--good); }
  .rows { list-style:none; padding:0; margin-top:28px; border-top:1px solid var(--line); }
  .rows li { display:flex; justify-content:space-between; gap:16px;
             border-bottom:1px solid var(--line); padding:12px 0; font-size:14px; }
  .rows li span:last-child { color:var(--hi); font-family:'IBM Plex Mono',monospace; }
  .assume { margin-top:28px; border-top:1px solid var(--line); padding-top:20px; }
  .assume label { display:flex; justify-content:space-between; gap:16px; align-items:center;
                  margin-top:12px; font-size:13px; }
  .assume input { width:110px; background:transparent; border:1px solid var(--line);
                  color:var(--hi); padding:7px 10px; font-family:'IBM Plex Mono',monospace;
                  font-size:13px; }
  .assume input:focus { outline:none; border-color:var(--signal); }
  .basis { margin-top:20px; font-size:12px; color:var(--mute); max-width:46ch; }
  .contribs { margin-top:20px; list-style:none; padding:0; }
  .contribs li { border-top:1px solid var(--line); padding:10px 0; font-size:14px; }
"""

_SCRIPT = """
(function () {
  var THEMES = window.__THEMES__;
  var selected = THEMES[0] && THEMES[0].id;
  var money = new Intl.NumberFormat(undefined, {
    style: "currency", currency: "GBP", maximumFractionDigits: 0,
  });

  // The same arithmetic as services/economics.py. It runs here because the
  // document cannot call the server — and because the room wants to change an
  // assumption and watch the answer move.
  function model(a) {
    var costToday = a.people_affected * a.hours_each_per_week * 52 * a.hourly_cost;
    var costAfter = costToday * (1 - a.automation_potential);
    var saving = costToday - costAfter;
    var run = a.build_cost * a.run_cost_ratio;
    var ongoing = saving - run;
    var monthly = ongoing / 12;
    return {
      costToday: costToday, costAfter: costAfter, annual_saving: saving,
      build: a.build_cost, run: run,
      yearOne: saving - a.build_cost - run, ongoing: ongoing,
      payback: monthly > 0 ? a.build_cost / monthly : null,
    };
  }

  function current() {
    return THEMES.filter(function (t) { return t.id === selected; })[0];
  }

  function render() {
    var theme = current();
    if (!theme) return;
    var m = model(theme.assumptions);

    document.querySelectorAll(".theme").forEach(function (el) {
      el.setAttribute("aria-selected", el.dataset.themeId === selected ? "true" : "false");
    });

    document.getElementById("panel-title").textContent = theme.title;
    var headline = document.getElementById("headline");
    headline.textContent = money.format(m.annual_saving) + " a year";
    headline.className = "headline" + (m.annual_saving > 0 ? " good" : "");

    var rows = [
      ["What it costs today", money.format(m.costToday)],
      ["What it would cost after", money.format(m.costAfter)],
      ["Saved every year", money.format(m.annual_saving)],
      ["Cost to build", money.format(m.build)],
      ["Cost to run, yearly", money.format(m.run)],
      ["Year one", money.format(m.yearOne)],
      ["Every year after", money.format(m.ongoing)],
      ["Pays for itself in", m.payback === null ? "never" : Math.ceil(m.payback) + " months"],
    ];
    document.getElementById("rows").innerHTML = rows.map(function (r) {
      return "<li><span>" + r[0] + "</span><span>" + r[1] + "</span></li>";
    }).join("");

    document.getElementById("contribs").innerHTML = theme.contributions.map(function (t) {
      return "<li>" + t + "</li>";
    }).join("");

    Object.keys(theme.assumptions).forEach(function (key) {
      var input = document.querySelector('[data-assumption="' + key + '"]');
      if (input && document.activeElement !== input) input.value = theme.assumptions[key];
    });
  }

  document.addEventListener("click", function (event) {
    var row = event.target.closest("[data-theme-id]");
    if (!row) return;
    selected = row.dataset.themeId;
    render();
  });

  document.addEventListener("input", function (event) {
    var input = event.target.closest("[data-assumption]");
    if (!input) return;
    var value = parseFloat(input.value);
    if (isNaN(value) || value < 0) return;
    current().assumptions[input.dataset.assumption] = value;
    render();
  });

  render();
})();
"""


def _escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def opportunity_site(title: str, themes: list[dict]) -> str:
    """Build the second website from grouped themes and their economics.

    `themes` is [{id, title, summary, voices, contributions: [str], economics: Economics}].
    """
    rows = "".join(
        f'<li class="theme" data-theme-id="{_escape(t["id"])}" aria-selected="false">'
        f'<button type="button" data-theme-id="{_escape(t["id"])}">'
        f'<h2>{_escape(t["title"])}</h2>'
        f'<span class="voices">{t["voices"]} '
        f'{"voice" if t["voices"] == 1 else "voices"}</span>'
        f"</button></li>"
        for t in themes
    )

    payload = json.dumps(
        [
            {
                "id": t["id"],
                "title": t["title"],
                "contributions": t["contributions"],
                "assumptions": asdict(t["economics"].assumptions)
                if isinstance(t["economics"], Economics)
                else t["economics"]["assumptions"],
            }
            for t in themes
        ]
    ).replace("</", "<\\/")  # never let a contribution close this script tag

    basis = themes[0]["economics"].basis if themes else ""

    assumption_fields = [
        ("people_affected", "People affected"),
        ("hours_each_per_week", "Hours each, per week"),
        ("hourly_cost", "Cost per hour"),
        ("automation_potential", "Share a tool could absorb"),
        ("build_cost", "Cost to build"),
        ("run_cost_ratio", "Running cost, share of build"),
    ]
    inputs = "".join(
        f'<label>{label}<input type="number" step="any" min="0" '
        f'data-assumption="{key}" aria-label="{label}"></label>'
        for key, label in assumption_fields
    )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_escape(title)} — the opportunities</title>
<style>{_STYLE}</style></head>
<body>
<!-- workshop-sdk -->
<section class="shell" data-section="0">
  <p class="kicker">What this room said</p>
  <h1>{_escape(title)}</h1>
  <div class="rule"></div>
  <p class="lede">Everything raised in this session, grouped. Press one to see what it
     costs today and what it would return. Change an assumption and the numbers move.</p>

  <div class="split">
    <ul class="themes">{rows}</ul>

    <aside class="panel">
      <p class="kicker">Worth, per year</p>
      <p id="headline" class="headline">—</p>
      <h2 id="panel-title" style="margin-top:20px"></h2>
      <ul id="rows" class="rows"></ul>

      <div class="assume">
        <p class="kicker">Argue with the assumptions</p>
        {inputs}
      </div>

      <p class="basis">{_escape(basis)}</p>

      <div class="assume">
        <p class="kicker">In the room's own words</p>
        <ul id="contribs" class="contribs"></ul>
      </div>
    </aside>
  </div>
</section>
<script>window.__THEMES__ = {payload};</script>
<script>{_SCRIPT}</script>
</body></html>"""

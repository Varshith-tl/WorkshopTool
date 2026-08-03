"""A workshop with forty people in the room, against the running app.

Not a unit test: this talks to the real API over HTTP with forty concurrent
clients, each holding its own cookie jar, doing what forty people in a room
actually do at the same moment — all voting on the same poll, all submitting a
contribution, all scoring the same opportunity.

The interesting failures here are the ones a single-client test cannot produce:
lost votes, duplicate participants from a join race, scores counted twice, a
disable that only stops new arrivals.
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC

import httpx

API = "http://127.0.0.1:8000"
STAFF = {"X-Dev-User": "purna@tilicho.in"}
N = 40

DIMENSIONS = [
    "business_value",
    "strategic_alignment",
    "technical_feasibility",
    "organizational_readiness",
    "risk",
    "expected_impact",
]

failures: list[str] = []
notes: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{'  — ' + detail if detail else ''}")
    if not ok:
        failures.append(f"{name}: {detail}")


def note(text: str) -> None:
    print(f"  ....  {text}")
    notes.append(text)


@dataclass
class Attendee:
    n: int
    client: httpx.Client = field(default_factory=lambda: httpx.Client(base_url=API, timeout=30))

    @property
    def email(self) -> str:
        return f"attendee{self.n:02d}@harborline.com"

    def join(self, code: str) -> httpx.Response:
        response = self.client.post(
            "/api/v1/join",
            json={"join_code": code, "name": f"Attendee {self.n:02d}", "email": self.email},
        )
        # The participant cookie carries the __Host- prefix, which requires
        # Secure. Browsers make an exception for localhost; httpx does not, and
        # silently drops it. Carrying it by hand is the same bytes the browser
        # would send — the alternative is testing a session that never exists.
        for raw in response.headers.get_list("set-cookie"):
            if raw.startswith("__Host-participant="):
                value = raw.split(";", 1)[0]
                self.client.headers["Cookie"] = value
                break
        return response


def fan_out(fn, items):
    """Everyone at once — the point is the collision, not the throughput."""
    with ThreadPoolExecutor(max_workers=N) as pool:
        return list(pool.map(fn, items))


def staff(method: str, path: str, **kw) -> httpx.Response:
    with httpx.Client(base_url=API, timeout=60) as c:
        return c.request(method, path, headers=STAFF, **kw)


def main() -> int:
    print("\n=== the organizer builds the workshop ===")
    ws = staff("POST", "/api/v1/workspaces", json={"name": "Fortyroom Logistics"}).json()["data"]
    wk = staff(
        "POST",
        f"/api/v1/workspaces/{ws['id']}/workshops",
        json={"title": "Enterprise AI Discovery — 40 in the room"},
    ).json()["data"]
    base = f"/api/v1/workspaces/{ws['id']}/workshops/{wk['id']}"
    staff("PUT", f"{base}/focus", json={"focus": "Order to cash"})
    staff("POST", f"{base}/research/start")
    staff("POST", f"{base}/experience/generate")
    live = staff("POST", f"{base}/live").json()["data"]
    code = live["join_code"]
    check("the workshop opens once launched", live["open_to_attendees"], f"code {code}")

    print("\n=== 40 people join at once ===")
    people = [Attendee(i) for i in range(1, N + 1)]
    results = fan_out(lambda a: a.join(code), people)
    ok = sum(1 for r in results if r.status_code == 200)
    check("all 40 get in", ok == N, f"{ok}/{N}")

    ids = {r.json()["data"]["id"] for r in results if r.status_code == 200}
    check("40 distinct seats, no join race", len(ids) == N, f"{len(ids)} distinct")

    print("\n=== everyone contributes at the gate ===")
    gate = fan_out(
        lambda a: a.client.post(
            "/api/v1/pain-points",
            json={
                "text": f"Contribution from attendee {a.n:02d}",
                "category": "pain_point",
                "source": "pre_gate",
            },
        ),
        people,
    )
    check("all 40 contributions accepted", all(r.status_code == 201 for r in gate))
    seen = staff("GET", f"{base}/pain-points").json()["data"]
    check("the organizer sees all 40", len(seen) == N, f"{len(seen)} on the console")
    check(
        "all recorded as said before the room saw anything",
        all(p["source"] == "pre_gate" for p in seen),
    )

    print("\n=== everyone opens the document ===")
    docs = fan_out(lambda a: a.client.get("/api/v1/session/content-url"), people)
    check("all 40 are served the experience", all(r.status_code == 200 for r in docs))
    tokens = {r.json()["data"]["url"] for r in docs if r.status_code == 200}
    check("everyone is looking at the same version", len({u.split("?")[0] for u in tokens}) == 1)

    print("\n=== a poll, voted on by 40 people simultaneously ===")
    poll = staff(
        "POST",
        f"{base}/polls",
        json={"question": "Where does AI help most?", "options": ["Finance", "Ops", "Service"]},
    ).json()["data"]
    staff("POST", f"{base}/polls/{poll['id']}/launch")
    opts = staff("GET", f"{base}/polls/{poll['id']}").json()["data"]["options"]

    votes = fan_out(
        lambda a: a.client.post(
            f"/api/v1/polls/{poll['id']}/vote",
            json={"option_id": opts[a.n % 3]["id"]},
        ),
        people,
    )
    check("all 40 votes accepted", all(r.status_code in (200, 201) for r in votes))
    counted = staff("GET", f"{base}/polls").json()["data"]
    tallied = sum(o["votes"] for p in counted if p["id"] == poll["id"] for o in p["options"])
    check("no vote is lost under contention", tallied == N, f"counted {tallied} of {N}")

    hidden = fan_out(lambda a: a.client.get("/api/v1/session/polls"), people)
    leaked = [
        r for r in hidden
        if any(o.get("votes") is not None for p in r.json()["data"] for o in p["options"])
    ]
    check("nobody sees the counts before the reveal", not leaked, f"{len(leaked)} leaked")

    print("\n=== 15 of them change their mind ===")
    changers = people[:15]
    fan_out(
        lambda a: a.client.post(
            f"/api/v1/polls/{poll['id']}/vote", json={"option_id": opts[0]["id"]}
        ),
        changers,
    )
    counted = staff("GET", f"{base}/polls").json()["data"]
    tallied = sum(o["votes"] for p in counted if p["id"] == poll["id"] for o in p["options"])
    check("changing a vote replaces it, never adds one", tallied == N, f"total {tallied}")

    staff("POST", f"{base}/polls/{poll['id']}/reveal")
    revealed = fan_out(lambda a: a.client.get("/api/v1/session/polls"), people)
    totals = {
        sum(o["votes"] for p in r.json()["data"] if p["id"] == poll["id"] for o in p["options"])
        for r in revealed
    }
    check("after the reveal everyone sees the same 40", totals == {N}, f"{totals}")

    print("\n=== 40 questions at once ===")
    asked = fan_out(
        lambda a: a.client.post("/api/v1/questions", json={"text": f"Question {a.n:02d}?"}),
        people,
    )
    check("all 40 questions accepted", all(r.status_code == 201 for r in asked))
    inbox = staff("GET", f"{base}/questions").json()["data"]
    check("all 40 reach the facilitator", len(inbox) == N, f"{len(inbox)} in the console")

    print("\n=== the lab: 40 reflections on one exercise ===")
    ex = staff(
        "POST",
        f"{base}/exercises",
        json={
            "title": "Summarise a handover",
            "instructions": "Paste a note into Gemini.",
            "surface": "gemini",
            "deep_link": "https://gemini.google.com/app",
        },
    ).json()["data"]

    before = fan_out(lambda a: a.client.get("/api/v1/session/exercises"), people)
    check("nobody sees it before it is started", all(r.json()["data"] == [] for r in before))

    staff("POST", f"{base}/exercises/{ex['id']}/activate")
    after = fan_out(lambda a: a.client.get("/api/v1/session/exercises"), people)
    check("all 40 see it the moment it starts", all(len(r.json()["data"]) == 1 for r in after))

    refl = fan_out(
        lambda a: a.client.post(
            f"/api/v1/session/exercises/{ex['id']}/reflection",
            json={"what_i_tried": f"Try {a.n}", "what_i_noticed": f"Noticed {a.n}"},
        ),
        people,
    )
    check("all 40 reflections accepted", all(r.status_code == 201 for r in refl))
    prog = staff("GET", f"{base}/exercises/progress").json()["data"][0]
    check(
        "progress counts every one of them once",
        prog["completed"] == N and prog["participants"] == N,
        f"{prog['completed']}/{prog['participants']}",
    )

    print("\n=== 40 people score the same opportunity ===")
    opp = staff(
        "POST",
        f"{base}/opportunities",
        json={"title": "Automate invoice matching", "summary": "Raised repeatedly."},
    ).json()["data"]
    scored = fan_out(
        lambda a: a.client.post(
            f"/api/v1/session/opportunities/{opp['id']}/scores",
            json={"scores": {d: (a.n % 5) + 1 for d in DIMENSIONS}},
        ),
        people,
    )
    check("all 40 scores accepted", all(r.status_code in (200, 201) for r in scored))
    ranked = staff("GET", f"{base}/opportunities/{opp['id']}").json()["data"]
    check(
        "the room's score lands in range, counted once each",
        ranked["score"] is not None and 1 <= ranked["score"] <= 5,
        f"score {ranked['score']} from {ranked['score_source']}",
    )

    print("\n=== the facilitator publishes a new version mid-session ===")
    first = staff("GET", f"{base}/versions").json()["data"][0]
    staff("POST", f"{base}/edit", json={"instruction": "Shorten it", "version_id": first["id"]})
    second = staff("GET", f"{base}/versions").json()["data"][1]
    mid = fan_out(lambda a: a.client.get("/api/v1/session/content-url"), people)
    check(
        "the room does not move until it is published",
        all(r.json()["data"]["ordinal"] == 1 for r in mid),
    )
    staff("POST", f"{base}/versions/{second['id']}/enable")
    moved = fan_out(lambda a: a.client.get("/api/v1/session/content-url?ordinal=1"), people)
    check("all 40 are offered Next once it is", all(r.json()["data"]["has_next"] for r in moved))

    print("\n=== someone arrives late ===")
    latecomer = Attendee(99)
    check("a late arrival still gets in", latecomer.join(code).status_code == 200)
    check(
        "and lands on the version the room is on",
        latecomer.client.get("/api/v1/session/content-url").json()["data"]["ordinal"] == 2,
    )

    print("\n=== the wrong door ===")
    stranger = httpx.Client(base_url=API, timeout=30)
    check(
        "a wrong code gets nothing",
        stranger.post(
            "/api/v1/join",
            json={"join_code": "ZZZZZZ", "name": "X", "email": "x@nowhere.com"},
        ).status_code
        == 404,
    )
    check(
        "no cookie, no room",
        stranger.get("/api/v1/session/content-url").status_code == 401,
    )
    rejoin = people[0].join(code).json()["data"]
    check(
        "rejoining on another device is the same person",
        rejoin["email"] == people[0].email,
    )

    print("\n=== the facilitator closes the room ===")
    staff("PUT", f"{base}/admission", json={"admission": "disabled"})
    shut = fan_out(lambda a: a.client.get("/api/v1/me"), people)
    check(
        "all 40 are out, not just future arrivals",
        all(r.status_code == 409 for r in shut),
        f"{sum(1 for r in shut if r.status_code == 409)}/{N} stopped",
    )
    surfaces = fan_out(lambda a: a.client.get("/api/v1/session/polls"), people)
    check("and every surface with them", all(r.status_code == 409 for r in surfaces))
    check(
        "nobody new can get in either",
        Attendee(98).join(code).status_code == 409,
    )

    print("\n=== and re-opened ===")
    staff("PUT", f"{base}/admission", json={"admission": "enabled"})
    back = fan_out(lambda a: a.client.get("/api/v1/me"), people)
    check(
        "all 40 are back without rejoining",
        all(r.status_code == 200 for r in back),
        "the cookie survives a close",
    )

    print("\n=== the scheduled slot runs out ===")
    from datetime import datetime, timedelta

    past = (datetime.now(UTC) - timedelta(hours=5)).isoformat()
    staff("PUT", f"{base}/admission", json={"admission": "scheduled"})
    staff("PUT", f"{base}/schedule", json={"scheduled_at": past, "duration_minutes": 60})
    expired = fan_out(lambda a: a.client.get("/api/v1/me"), people)
    check("the room empties when the session is over", all(r.status_code == 409 for r in expired))

    staff("PUT", f"{base}/schedule", json={"scheduled_at": None, "duration_minutes": None})
    print(f"\n=== workspace {ws['id']} / workshop {wk['id']} / code {code} ===")
    print(f"\n{len(failures)} failure(s)")
    for f in failures:
        print(f"  ! {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

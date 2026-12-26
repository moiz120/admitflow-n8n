"""Local single-user inquiry desk. Python 3.9+. Optional adviser-initiated Groq suggestions."""

import argparse
import getpass
import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import uuid
import webbrowser
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if __package__:
    from . import assistant
else:
    import assistant

ROOT = Path(__file__).resolve().parent
DB = Path(os.getenv("DESK_DB", str(ROOT / "inquiries.sqlite3")))
ZONE = timezone(timedelta(hours=5))
PORT = 8765
# Small illustrative training corpus. Replace with reviewed examples before real use.
TRAIN = {
    "Funding": [
        "can I get a scholarship for my masters",
        "how much are the tuition fees and living costs",
        "are there funded courses or grants",
        "my budget is limited can I get financial aid",
        "what scholarships are available",
        "I need affordable options with low fees",
        "scholarship eligibility and funding",
        "how much will it cost what is the price",
    ],
    "Documents": [
        "what documents should I submit",
        "do you need my transcript and degree",
        "which papers are required for my application",
        "can I apply without my final transcript",
        "do I need a recommendation letter",
        "what is the checklist for documents",
        "is IELTS required or can I use an English certificate",
        "do you need my language test results",
    ],
    "Deadlines": [
        "what is the deadline for fall intake",
        "when do applications close",
        "are admissions open for spring",
        "what are the application dates",
        "when can I apply for the next intake",
        "is there still time to submit",
        "when is the last date for submission",
        "which deadlines are coming up",
    ],
    "Appointment": [
        "please book a counselling session",
        "can we arrange a meeting",
        "when can I visit your office",
        "I would like an appointment tomorrow",
        "can we schedule a call",
        "please call me back",
        "can I speak with an advisor",
        "I want to meet a counsellor",
    ],
    "Programs": [
        "what universities offer data science",
        "which programs fit my profile",
        "can I get admission with a low GPA",
        "am I eligible with my CGPA",
        "find a course in computer science",
        "recommend a university for my degree",
        "which colleges accept my grades",
        "I want a shortlist of suitable programs",
    ],
}
STOP = {
    "the",
    "an",
    "is",
    "are",
    "what",
    "how",
    "do",
    "for",
    "get",
    "can",
    "need",
    "with",
    "you",
    "there",
    "when",
    "which",
    "my",
    "and",
    "want",
    "that",
    "this",
    "apply",
    "your",
    "have",
    "will",
    "please",
    "about",
}


def terms(s):
    return [w for w in re.findall("[a-z]{3,}", s.lower()) if w not in STOP]


COUNTS = {k: Counter(terms(" ".join(v))) for k, v in TRAIN.items()}
VOCAB = set().union(*COUNTS.values())


def classify(message):
    # An explicit timing question can be outweighed by subject words like
    # "scholarship". Keep ordinary funding questions on the normal path.
    if re.search(r"\b(?:when|what)(?:'s| is| are)"
                 r"(?:\s+\w+){0,4}\s+deadlines?\b", message, re.IGNORECASE):
        return "Deadlines"
    # Common Roman Urdu phrases that do not appear in the English training set.
    for pattern, topic in [
        (r"akhri tareekh|aakhri tareekh|kab tak|last date", "Deadlines"),
        (r"mulaqat|aap se mil|milne ka waqt|call kar", "Appointment"),
        (r"kitn[ai] (?:fees|kharcha)|wazifa|kharcha kitna", "Funding"),
        (r"kaun se documents|kaghazat", "Documents"),
    ]:
        if re.search(pattern, message, re.IGNORECASE):
            return topic
    # Multinomial naive Bayes with Laplace smoothing and an ambiguity fallback.
    words = [w for w in terms(message) if w in VOCAB]
    scores = sorted(
        (sum(math.log((c[w] + 1) / (sum(c.values()) + len(VOCAB))) for w in words), k)
        for k, c in COUNTS.items()
    )
    return (
        scores[-1][1] if words and scores[-1][0] - scores[-2][0] > 0.38 else "General"
    )


ASK = {
    "Funding": "What is your approximate annual budget, including tuition and living expenses? We can use that to check funding options.",
    "Documents": "Which program and intake are you considering? We can check the university’s document list with you.",
    "Deadlines": "Which university, program and intake do you have in mind? We can check the published dates for that application.",
    "Appointment": "Could you suggest two convenient times, including your time zone, for a counselling call? We’ll confirm availability separately.",
    "Programs": "Could you share your most recent qualification, field of study and preferred intake? That will help us narrow down the programs to review.",
    "General": "Could you tell us which program and intake you are interested in, and what you’d like help with?",
}


def clean(x, n, required=True):
    if not isinstance(x, str) or len(x) > n or (required and not x.strip()):
        raise ValueError(
            f"Use text between {int(required)} and {n} characters per field."
        )
    return " ".join(x.split())


def prepare(d):
    name = clean(d.get("name"), 80)
    email = clean(d.get("email"), 200).lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Check the email address.")
    destination = clean(d.get("destination") or "", 80, False)
    message = clean(d.get("message"), 2000)
    topic = classify(message)
    profile = assistant.extract(message)
    question = ASK[topic]
    if topic == "Funding" and profile.get("budget"):
        question = f"Does {profile['budget']} cover tuition alone or living expenses too? Is that for one year or the entire program?"
    elif topic == "Programs" and profile.get("qualification"):
        question = "Which program and universities would you like us to look into?"
    elif topic in ("Documents", "Deadlines") and profile.get("intake"):
        question = (
            f"Which university and program should we check for {profile['intake']}?"
        )
    about = " studying in " + destination if destination else " your study plans"
    draft = f"Hi {name.split()[0]},\n\nThanks for getting in touch about{about}. {question}\n\nBest wishes,\nAdmissions team"
    if re.search(
        r"\b(?:mera|meri|mujhe|hain|kya|hai|chahiye|kab|kitna|sakta|sakti|chahta|chahti)\b",
        message,
        re.IGNORECASE,
    ):
        body = {
            "Funding": "Aap ka saalana budget kitna hai, aur kis currency mein? Kya is mein rehne ka kharcha bhi shamil hai?",
            "Deadlines": "Aap kis university aur program ke liye apply karna chahte hain? Hum us ki official deadline check kar sakte hain.",
            "Documents": "Aap kis program aur intake mein apply karna chahte hain? Hum university ki document list check kar sakte hain.",
            "Programs": "Aap ne kis field mein degree ki hai aur aap kis program mein apply karna chahte hain?",
            "Appointment": "Aap counselling call ke liye do munasib waqt aur apna time zone bata sakte hain?",
            "General": "Aap kis program aur intake ke baare mein maloomat chahte hain?",
        }[topic]
        if topic == "Funding" and profile.get("budget"):
            body = f"Kya {profile['budget']} mein fees ke saath rehne ka kharcha bhi shamil hai? Yeh budget ek saal ke liye hai ya poore program ke liye?"
        draft = f"Salam {name.split()[0]},\n\nAap ke paigham ka shukriya. {body}\n\nAdmitFlow"
    return {
        "name": name,
        "email": email,
        "destination": destination,
        "message": message,
        "topic": topic,
        "draft": draft,
    }


def stamp(dt=None):
    return (dt or datetime.now(ZONE)).isoformat(timespec="seconds")


@contextmanager
def db():
    con = sqlite3.connect(DB, timeout=5)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS leads(
          id INTEGER PRIMARY KEY, fingerprint TEXT UNIQUE, name TEXT, email TEXT, destination TEXT,
          message TEXT, topic TEXT, draft TEXT, status TEXT, created TEXT, due TEXT, source TEXT);
        CREATE TABLE IF NOT EXISTS handoff(
          lead INTEGER PRIMARY KEY, ticket TEXT UNIQUE NOT NULL, phase TEXT NOT NULL,
          queued TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS digest(id INTEGER PRIMARY KEY, saved TEXT, summary TEXT, source TEXT);""")


def save(d, source="Desk", hours=24):
    x = prepare(d)
    fp = hashlib.sha256(
        json.dumps(
            [x[k].casefold() for k in ["name", "email", "destination", "message"]]
        ).encode()
    ).hexdigest()
    now = datetime.now(ZONE)
    with db() as c:
        cur = c.execute(
            "INSERT OR IGNORE INTO leads(fingerprint,name,email,destination,message,topic,draft,status,created,due,source) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                fp,
                x["name"],
                x["email"],
                x["destination"],
                x["message"],
                x["topic"],
                x["draft"],
                "New",
                stamp(now),
                stamp(now + timedelta(hours=hours)),
                source,
            ),
        )
        row = c.execute(
            "SELECT id,topic,status,due FROM leads WHERE fingerprint=?", (fp,)
        ).fetchone()
        return dict(row, created=bool(cur.rowcount))


def examples():
    for data, h in [
        (
            (
                "Hira Ali",
                "hira@example.com",
                "Germany",
                "Can I get a scholarship? What are the tuition fees?",
            ),
            -3,
        ),
        (
            (
                "Hamza Shah",
                "hamza@example.com",
                "Italy",
                "When is the deadline for fall intake?",
            ),
            -1,
        ),
        (
            (
                "Noor Ahmed",
                "noor@example.com",
                "Malaysia",
                "Can you book a counselling appointment?",
            ),
            24,
        ),
    ]:
        save(dict(zip(["name", "email", "destination", "message"], data)), "Sample", h)


def state():
    with db() as c:
        rows = [
            dict(r)
            for r in c.execute(
                "SELECT id,name,email,destination,message,topic,draft,status,created,due,source, (SELECT phase FROM handoff WHERE lead=leads.id) AS phase FROM leads ORDER BY status='Closed', due, id"
            )
        ]
        latest = c.execute("SELECT * FROM digest WHERE id=1").fetchone()
    now = stamp()
    for r in rows:
        r["profile"] = assistant.extract(r["message"])
        r["ready"] = r["status"] != "Closed" and r["due"] <= now
    return {
        "groq": assistant.configured(),
        "rows": rows,
        "latest": dict(latest) if latest else None,
        "now": now,
    }


def due():
    """Return only the fields the summary workflow needs."""
    with db() as c:
        return [
            dict(row)
            for row in c.execute(
                "SELECT id, topic, due FROM leads WHERE status != 'Closed' AND due <= ? ORDER BY due, id",
                (stamp(),),
            )
        ]


def log(summary, source):
    with db() as c:
        c.execute(
            "INSERT OR REPLACE INTO digest VALUES(1,?,?,?)",
            (stamp(), clean(summary, 3000), source),
        )
    return {"saved": True, "summary": summary}


def lookup(d):
    if type(d.get("id")) is not int:
        raise ValueError("Select an inquiry.")
    with db() as c:
        row = c.execute(
            "SELECT name,destination,message FROM leads WHERE id=?", (d["id"],)
        ).fetchone()
    if not row:
        raise ValueError("Inquiry no longer exists.")
    return row


def claim():
    """Claim one approved record. A retry cannot claim the same record again."""
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("""SELECT h.ticket,l.fingerprint,l.email,l.name,l.destination,l.topic,l.due,l.draft
          FROM handoff h JOIN leads l ON l.id=h.lead
          WHERE h.phase='Queued' AND l.status!='Closed' ORDER BY h.queued,l.id LIMIT 1""").fetchone()
        if not row:
            return {"available": False}
        c.execute(
            "UPDATE handoff SET phase='Processing' WHERE ticket=?", (row["ticket"],)
        )
        return {
            "available": True,
            "subject": "Your study inquiry - " + row["topic"],
            **dict(row),
        }


def complete(d):
    ticket = clean(d.get("ticket"), 40)
    clean(d.get("draftId"), 300)
    with db() as c:
        result = c.execute(
            "UPDATE handoff SET phase='Draft created' WHERE ticket=? AND phase IN ('Processing','Draft created')",
            (ticket,),
        )
        if result.rowcount != 1:
            raise ValueError("No matching export in progress.")
    return {"ok": True}


def update(d):
    i = d.get("id")
    if type(i) != int:
        raise ValueError("Select an inquiry.")
    action = d.get("action")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT l.*,h.phase FROM leads l LEFT JOIN handoff h ON h.lead=l.id WHERE l.id=?",
            (i,),
        ).fetchone()
        if not row:
            raise ValueError("This inquiry no longer exists.")
        if action == "reconcile":
            if row["phase"] != "Processing" or d.get("checked") is not True:
                raise ValueError("Verify the draft in Gmail first.")
            c.execute("UPDATE handoff SET phase='Draft created' WHERE lead=?", (i,))
            return {"ok": True}
        if action == "cancel":
            if row["phase"] not in ("Queued", "Processing"):
                raise ValueError("Refresh the desk before continuing.")
            if row["phase"] == "Processing" and d.get("checked") is not True:
                raise ValueError("Check Gmail and stop the workflow before resetting.")
            c.execute("DELETE FROM handoff WHERE lead=?", (i,))
            return {"ok": True}
        if row["phase"] == "Processing":
            raise ValueError("The export is in progress. Check n8n before editing.")
        if action == "approve":
            if row["status"] == "Closed" or row["phase"]:
                raise ValueError("This record is closed or already approved.")
            if (
                not row["draft"].strip()
                or row["draft"] != d.get("draft")
                or row["topic"] != d.get("topic")
                or row["email"] != d.get("email")
            ):
                raise ValueError("Save the current draft and refresh before approval.")
            if not re.fullmatch(
                r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", row["email"]
            ):
                raise ValueError("A single valid recipient is required.")
            c.execute(
                "INSERT INTO handoff VALUES(?,?,?,?)",
                (i, uuid.uuid4().hex, "Queued", stamp()),
            )
            return {"ok": True}
        if action == "delete" or row["phase"] == "Queued":
            c.execute("DELETE FROM handoff WHERE lead=?", (i,))
        if action == "draft":
            if (
                not isinstance(d.get("draft"), str)
                or not 1 <= len(d["draft"].strip()) <= 6000
            ):
                raise ValueError("Enter a draft up to 6000 characters.")
            if row["phase"] == "Draft created" and (
                row["draft"] != d["draft"].strip() or row["topic"] != d["topic"]
            ):
                c.execute("DELETE FROM handoff WHERE lead=?", (i,))
            c.execute(
                "UPDATE leads SET draft=?,topic=? WHERE id=?",
                (
                    d["draft"].strip()[:6000],
                    d["topic"] if d["topic"] in ASK else "General",
                    i,
                ),
            )
        elif action == "close":
            c.execute("UPDATE leads SET status='Closed' WHERE id=?", (i,))
        elif action in ["later", "now"]:
            c.execute(
                "UPDATE leads SET status=?,due=? WHERE id=?",
                (
                    "Waiting" if action == "later" else "New",
                    stamp(
                        datetime.now(ZONE)
                        + timedelta(hours=24 if action == "later" else 0)
                    ),
                    i,
                ),
            )
        elif action == "delete":
            c.execute("DELETE FROM leads WHERE id=?", (i,))
        else:
            raise ValueError("Unknown action.")
    return {"ok": True}


def route(path, d):
    if path == "/api/preview":
        return assistant.prompt_input(lookup(d))
    if path == "/api/suggest":
        row = lookup(d)
        if d.get("preview") != assistant.prompt_input(row):
            raise ValueError("Preview the question before requesting a suggestion.")
        return assistant.suggest(row, ASK)
    if path == "/api/claim":
        return claim()
    if path == "/api/complete":
        return complete(d)
    if path == "/api/sample":
        examples()
        return {"ok": True}
    if path == "/api/intake":
        return save(d)
    if path == "/api/analyze":
        return prepare(d)
    if path == "/api/record":
        hours = d.get("hours", 24)
        if type(hours) != int or not 1 <= hours <= 168:
            raise ValueError("Review interval must be between 1 and 168 hours.")
        return save(d, "n8n", hours)
    if path == "/api/update":
        return update(d)
    if path == "/api/digest":
        return log(d.get("summary"), "n8n")
    if path == "/api/refresh":
        rows = due()
        return log(
            f"{len(rows)} due • "
            + (
                ", ".join(
                    f"{k} {v}"
                    for k, v in sorted(Counter(r["topic"] for r in rows).items())
                )
                or "All caught up"
            ),
            "Desk",
        )
    raise ValueError("Unknown path.")


class Server(BaseHTTPRequestHandler):
    def reply(self, data, status=200):
        page = isinstance(data, bytes)
        out = data if page else json.dumps(data).encode()
        self.send_response(status)
        self.send_header(
            "Content-Type",
            ("text/html" if page else "application/json") + "; charset=utf-8",
        )
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def allowed(self):
        hosts = [f"{x}:{PORT}" for x in ("127.0.0.1", "localhost")]
        return self.headers.get("Host") in hosts and self.headers.get("Origin") in [
            None
        ] + ["http://" + x for x in hosts]

    def do_GET(self):
        if not self.allowed():
            return self.reply({}, 403)
        if self.path == "/":
            return self.reply((ROOT / "desk.html").read_bytes())
        if self.path == "/api/state":
            return self.reply(state())
        if self.path == "/api/due":
            return self.reply({"items": due(), "asOf": stamp()})
        self.reply({}, 404)

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.reply({}, 403)
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 0 < n <= 64000:
                raise ValueError("Incorrect request size.")
            body = json.loads(self.rfile.read(n))
            if type(body) != dict:
                raise ValueError("Use a JSON object.")
            self.reply(route(self.path, body))
        except assistant.SuggestionError as exc:
            self.reply({"error": str(exc)}, 502)
        except (TypeError, KeyError, ValueError, AttributeError) as e:
            self.reply({"error": str(e)}, 400)
        except sqlite3.Error:
            self.reply(
                {
                    "error": "Database busy or read-only. Extract to a writable folder and retry."
                },
                503,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AdmitFlow local desk")
    parser.add_argument(
        "--groq",
        action="store_true",
        help="Prompt for a Groq API key for this process only.",
    )
    if parser.parse_args().groq and not assistant.configured():
        os.environ["GROQ_API_KEY"] = getpass.getpass(
            "Groq API key (hidden, Enter for offline mode): "
        ).strip()
    init()
    url = f"http://127.0.0.1:{PORT}/"
    with ThreadingHTTPServer(("127.0.0.1", PORT), Server) as server:
        print("Inquiry desk running on", url, "  Press Ctrl+C to stop.", flush=True)
        if not os.getenv("NO_BROWSER"):
            threading.Timer(0.7, lambda: webbrowser.open(url)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

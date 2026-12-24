"""AccessPass prototype: grounded, multilingual answers to matchday accessibility questions.

How it works (retrieval-augmented generation, kept deliberately simple):
1. Understand: Claude reads the fan's question (any language) and returns the venue,
   the needs mentioned and an English search query. (Skipped in demo mode.)
2. Retrieve: a small BM25 keyword search finds the most relevant verified passages
   from data/sources.json (UEFA's own accessibility pages).
3. Answer: Claude answers in the fan's language using ONLY those passages, cites
   each one, and says so when the sources don't cover the question.

Demo mode (no API credentials): steps 1 and 3 are skipped, and the app shows the
retrieved passages themselves. Useful as a backup during a live demo.

The prototype never plans routes or confirms live conditions such as lift status.

Version 4 adds (all in this file, so they can be tested without the web page):
- venue detection, so a question about one stadium is never answered with another's guidance;
- accessibility preferences, used only to rank the search results (nothing is stored);
- a simple, rule-based suggestion of a barrier category for supporter reports.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data" / "sources.json"
MODEL = "claude-opus-5-5"

# --------------------------------------------------------------------------
# Data and retrieval
# --------------------------------------------------------------------------

STOPWORDS = set(
    "a an the and or of to in on at for from by with is are be can i my me we our you your "
    "it its do does how what where which who when there this that will would should get go "
    "if as not no any have has into about".split()
)


def _tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    words = re.findall(r"[a-z0-9]+", text)
    return [w for w in words if w not in STOPWORDS and len(w) > 1]


@dataclass
class Chunk:
    id: str
    venue: str
    topic: str
    text: str
    url: str


def load_sources(path: Path = DATA_FILE) -> tuple[dict, list[Chunk]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    chunks = [Chunk(**c) for c in data["chunks"]]
    return data, chunks


class BM25:
    """Small, dependency-free BM25 index over the source passages."""

    def __init__(self, chunks: list[Chunk], k1: float = 1.4, b: float = 0.75):
        self.chunks = chunks
        self.docs = [_tokens(f"{c.venue} {c.topic} {c.text}") for c in chunks]
        self.avg_len = sum(len(d) for d in self.docs) / len(self.docs)
        self.k1, self.b = k1, b
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 4, venue: str | None = None) -> list[tuple[Chunk, float]]:
        q = _tokens(query)
        scored = []
        for chunk, doc in zip(self.chunks, self.docs):
            if venue and venue != "Any" and chunk.venue not in (venue, "All venues"):
                continue
            tf = Counter(doc)
            score = 0.0
            for t in q:
                if t in tf:
                    num = tf[t] * (self.k1 + 1)
                    den = tf[t] + self.k1 * (1 - self.b + self.b * len(doc) / self.avg_len)
                    score += self.idf.get(t, 0) * num / den
            if score > 0:
                scored.append((chunk, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:k]


# --------------------------------------------------------------------------
# Claude calls (only used when credentials are available)
# --------------------------------------------------------------------------

UNDERSTAND_SCHEMA = {
    "type": "object",
    "properties": {
        "language": {"type": "string", "description": "Language of the question, e.g. English, Spanish"},
        "venue": {"type": "string", "description": "One of the venue names given, or Any"},
        "needs": {"type": "array", "items": {"type": "string"},
                  "description": "Access needs mentioned, in English, e.g. wheelchair user, blind, autistic child"},
        "search_query": {"type": "string", "description": "Short English keyword query for searching the guide"},
    },
    "required": ["language", "venue", "needs", "search_query"],
    "additionalProperties": False,
}

ANSWER_SYSTEM = """You are AccessPass, a prototype matchday accessibility assistant for football supporters.

Answer ONLY from the numbered source passages provided. They come from UEFA's official accessibility pages.
- Reply in the same language as the supporter's question.
- Be short and practical: at most 6 bullet points, plain words, no marketing language.
- After each fact, cite the passage ID in square brackets, e.g. [BASEL-ARRIVE].
- If the passages do not answer part of the question, say clearly that you don't have verified information on that part, and suggest contacting an accessibility volunteer or UEFA ticketing customer service.
- Never invent routes, times, lift status, phone numbers or services that are not in the passages.
- Never tell the supporter that something is working or available right now: these are planning facts, not live information.
- Do not ask for or comment on medical details beyond what the supporter chose to share."""


def _client():
    import anthropic  # imported lazily so demo mode works without the package
    return anthropic.Anthropic()


def _text_of(response) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


def understand(question: str, venues: list[str]) -> dict:
    response = _client().beta.messages.create(
        model=MODEL,
        max_tokens=2000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": UNDERSTAND_SCHEMA}},
        system="Extract what a football supporter is asking about. Venues: " + ", ".join(venues) + ", Any.",
        messages=[{"role": "user", "content": question}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("The request was declined.")
    return json.loads(_text_of(response))


def answer(question: str, passages: list[Chunk]) -> str:
    context = "\n\n".join(f"[{c.id}] ({c.venue} | {c.topic})\n{c.text}" for c in passages)
    response = _client().beta.messages.create(
        model=MODEL,
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium"},
        system=ANSWER_SYSTEM,
        messages=[{"role": "user", "content": f"Source passages:\n\n{context}\n\nSupporter's question:\n{question}"}],
    )
    if response.stop_reason == "refusal":
        return "Sorry, I can't help with that request. Please contact UEFA ticketing customer service."
    return _text_of(response)


# --------------------------------------------------------------------------
# Venue detection: never show one stadium's guidance for a question about another
# --------------------------------------------------------------------------

VENUE_ALIASES = {
    "Basel, St. Jakob-Park": ["basel", "bale", "basilea", "st jakob", "jakob park", "jakobpark", "joggeli"],
    "Bern, Stadion Wankdorf": ["bern", "berne", "berna", "wankdorf"],
    "Sion, Stade de Tourbillon": ["sion", "sitten", "tourbillon"],
}
# Women's EURO 2025 host cities that this prototype has no data for
OTHER_HOSTS = ["zurich", "geneva", "geneve", "genf", "st gallen", "lucerne", "luzern", "thun"]


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " " + re.sub(r"[^a-z0-9]+", " ", text) + " "


def detect_venues(question: str) -> tuple[list[str], list[str]]:
    """Return (venues in this prototype mentioned, other host cities mentioned)."""
    q = _norm(question)
    found = [v for v, names in VENUE_ALIASES.items() if any(f" {n} " in q for n in names)]
    others = [n for n in OTHER_HOSTS if f" {n} " in q]
    return found, others


@dataclass
class VenueCheck:
    status: str          # "ok", "conflict", "ambiguous", "unknown"
    venue: str           # venue to use when status is "ok" ("Any" if none)
    mentioned: list[str]
    message: str = ""


def resolve_venue(question: str, selected: str = "Any") -> VenueCheck:
    """Decide which venue to answer for, or explain why we need to ask first."""
    found, others = detect_venues(question)
    if others and not found:
        return VenueCheck("unknown", "Any", [], "This prototype only has information for Basel, Bern and Sion. "
                          "Please check that venue's own accessibility page or ask a person.")
    if len(found) > 1:
        return VenueCheck("ambiguous", "Any", found, "Your question mentions more than one stadium. Which one do you mean?")
    if found and selected not in ("Any", found[0]):
        return VenueCheck("conflict", "Any", found,
                          f"Your question mentions {found[0]}, but the venue selected is {selected}. Which one do you mean?")
    if found:
        return VenueCheck("ok", found[0], found)
    return VenueCheck("ok", selected, [])


# --------------------------------------------------------------------------
# Accessibility preferences (used only to rank search results; never stored)
# --------------------------------------------------------------------------

PREFERENCES = {
    "Wheelchair user": "wheelchair accessible step free lift ramp",
    "Limited walking distance": "walk distance minutes shuttle push service drop off",
    "Blind or partially sighted": "audio descriptive commentary blind guide dog",
    "Deaf or hard of hearing": "deaf hearing vibrating",
    "Autistic or sensory needs": "sensory autistic noise headphones quiet",
    "Travelling with an assistance dog": "assistance dog guide dog",
}


# --------------------------------------------------------------------------
# Barrier reports: rule-based category suggestion (the full version would use AI,
# with a person confirming every category)
# --------------------------------------------------------------------------

BARRIER_TYPES = {
    "Missing dropped kerb": ["kerb", "curb", "bordillo", "bordure", "bordstein"],
    "Uneven or broken pavement": ["uneven", "pavement", "pothole", "cobble", "acera", "pave", "gehweg", "holprig"],
    "Inaccessible crossing": ["crossing", "zebra", "traffic light", "paso", "passage pieton", "ampel"],
    "Broken or missing lift": ["lift", "elevator", "ascensor", "ascenseur", "aufzug"],
    "Long walking distance": ["far", "distance", "long walk", "lejos", "loin", "weit"],
    "Inaccessible stop or vehicle": ["bus stop", "tram stop", "platform", "step onto", "parada", "arret", "haltestelle", "high step"],
    "Missing or unclear signage": ["sign", "signage", "senal", "panneau", "schild", "lost"],
    "Temporary obstruction": ["blocked", "barrier", "fence", "scooter", "bloqueado", "bloque", "gesperrt", "construction", "works"],
}


def suggest_category(text: str) -> str | None:
    q = _norm(text)
    best, hits = None, 0
    for cat, words in BARRIER_TYPES.items():
        n = sum(1 for w in words if f" {w}" in q)
        if n > hits:
            best, hits = cat, n
    return best


# --------------------------------------------------------------------------
# One entry point used by the app and the tests
# --------------------------------------------------------------------------

@dataclass
class Result:
    mode: str              # "ai" or "demo"
    answer: str | None
    passages: list[Chunk]
    understood: dict | None


def ask(question: str, venue: str = "Any", use_ai: bool = True, k: int = 4,
        preferences: list[str] | None = None) -> Result:
    data, chunks = load_sources()
    index = BM25(chunks)
    venues = sorted({c.venue for c in chunks if c.venue != "All venues"})
    understood = None
    pref_words = " ".join(PREFERENCES[p] for p in (preferences or []) if p in PREFERENCES)
    query = question + " " + pref_words
    if use_ai:
        understood = understand(question, venues)
        query = understood["search_query"] + " " + " ".join(understood["needs"]) + " " + pref_words
        if venue == "Any" and understood["venue"] in venues:
            venue = understood["venue"]
    hits = [c for c, _ in index.search(query, k=k, venue=venue)]
    if not use_ai:
        return Result("demo", None, hits, None)
    if not hits:
        return Result("ai", "I don't have verified information on that. Please ask an accessibility volunteer or UEFA ticketing customer service.", [], understood)
    prefs_note = ""
    if preferences:
        prefs_note = "\n\n(The supporter chose these accessibility preferences: " + ", ".join(preferences) + ".)"
    return Result("ai", answer(question + prefs_note, hits), hits, understood)


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    use_ai = "--ai" in args
    q = " ".join(a for a in args if a != "--ai") or "I use a wheelchair. Can I take the shuttle train to St. Jakob-Park?"
    r = ask(q, use_ai=use_ai)
    print(f"Question: {q}\n")
    if r.answer:
        print(r.answer + "\n")
    for c in r.passages:
        print(f"[{c.id}] {c.topic}\n  {c.text}\n  Source: {c.url}\n")

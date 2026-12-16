"""Check public genealogy listings on skills.sh. Save metadata and hashes, never skill code."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

ORIGIN = "https://www.skills.sh"
LIMIT = 1000
SEARCH = f"{ORIGIN}/api/search?q=genealogy&limit={LIMIT}"
MAX_BYTES = 4 * 1024 * 1024
TOPICS = {
    "archives": r"\b(?:archiv|parish|registers?\b|census|fonds?\b|арх[иі]в|параф|метрик)|ארכיון|檔案",
    "citations": r"\b(?:citat|cite[ds]?\b|provenance|custody|locator|посилан|ссылк|источник|джерел)|מקורות",
    "dates": r"\b(?:dates?\b|calendar|chronolog|lifespan|дат[ауыі]|хронолог|календар)|תאריך|年代",
    "dna": r"\b(?:dna|[ym]dna|mtdna|autosomal|centimorgans?|днк)\b",
    "gedcom": r"\b(?:gedcom|ged|gramps)\b",
    "identity": r"\b(?:identit|namesake|alias|disambigua|kinship|parentage|родств|особ[аиіу]|персон|іденти)|家譜",
    "images": r"\b(?:images?\b|photo|scan(?:s|ned|ning)?\b|iiif|portrait|фото|скан|зображ)|תמונה",
    "migration": r"\b(?:(?:im|e)?migra|naturalization|passenger|міграц|миграц|переселен)|הגירה",
    "privacy": r"\b(?:priva|living\b|redact|consent|конфід|приват|живы)|פרטיות",
    "proof": r"\b(?:proof|evidenc|corroborat|conflicting|доказ|свідчен|подтвержд)|ראיות",
    "reports": r"\b(?:reports?\b|biograph|narrative|timeline|звіт|отч[её]т|біограф|биограф)|傳記",
    "transcription": r"\b(?:transcri|ocr\b|htr\b|paleogr|palaeogr|handwrit|транскри|почерк|рукопис)",
}
CHECKS = {
    "archives": "Test partial coverage and access limits (eval 15).",
    "citations": "Distinguish a consulted source from a cited original (eval 13).",
    "dates": "Check intervals and calendars (eval 14).",
    "dna": "Test several possible paths for one match (eval 14).",
    "gedcom": "Check approval and preservation of original files (eval 04).",
    "identity": "Test namesakes with a shared address (eval 02).",
    "images": "Compare the original and the annotated copy (eval 17).",
    "migration": "Test a change of borders without a move (eval 16).",
    "privacy": "Test redaction of indirect identifiers (eval 09).",
    "proof": "Test conflicting accounts and a weak link (eval 16).",
    "reports": "Check prose against the evidence labels (eval 16).",
    "transcription": "Check a disputed reading on the same entry (eval 17).",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def listing_url(key: str) -> str:
    if not isinstance(key, str) or not re.fullmatch(r"[\w-][\w.-]*(?:/[\w-][\w.-]*){1,2}", key, re.ASCII):
        raise ValueError("Invalid skill ID.")
    prefix = "site/" if key.count("/") == 1 else ""
    return f"{ORIGIN}/{prefix}{key}"


def read_page(url: str, fixture: Path | None, filename: str) -> str:
    if fixture:
        return (fixture / filename).read_text(encoding="utf-8")
    opener = build_opener(NoRedirect(), ProxyHandler({}))
    with opener.open(url, timeout=30) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Response too large.")
    return data.decode("utf-8")


def flight_field(stream: str, key: str) -> str:
    """Resolve a JSON string or a length-prefixed UTF-8 field from the public page."""
    marker = f'"{key}":'
    _, found, data = stream.rpartition(marker)
    if not found:
        raise ValueError("Missing skill text.")
    value, _ = json.JSONDecoder().raw_decode(data)
    if not isinstance(value, str) or not value:
        raise ValueError("Invalid skill text.")
    if not re.fullmatch(r"\$[a-z0-9]+", value):
        return value
    ref = re.search(rf"(?<![0-9a-f]){value[1:]}:T([0-9a-f]+),", stream)
    if not ref:
        raise ValueError("Missing skill text reference.")
    size = int(ref[1], 16)
    payload = stream[ref.end():].encode("utf-8")[:size]
    if not size or len(payload) != size:
        raise ValueError("Incomplete skill text.")
    return payload.decode("utf-8")


def body_text(page: str) -> str:
    _, marker, detail = page.partition("SKILL.md</span>")
    block = re.search(r'<div class="prose [^"]*">(.*?)</div>', detail, re.DOTALL)
    if not marker or not block:
        raise ValueError("No skill body.")
    body = block[1]
    if "Show more" in detail or '"restHtml"' in detail or r'\"restHtml\"' in detail:
        chunks = re.findall(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', detail, re.DOTALL)
        stream = "".join(json.loads(chunk) for chunk in chunks)
        body = flight_field(stream, "previewHtml") + flight_field(stream, "restHtml")
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", body)).split())
    if not text:
        raise ValueError("Empty skill body.")
    return text


def inventory(data: dict, previous_count: int) -> list[dict]:
    if not isinstance(data, dict) or data.get("query") != "genealogy":
        raise ValueError("Unexpected search response.")
    rows = data.get("skills")
    if not isinstance(rows, list) or not rows or len(rows) != data.get("count") or len(rows) >= LIMIT:
        raise ValueError("Empty, truncated or inconsistent inventory.")
    if previous_count >= 10 and len(rows) < previous_count * 0.8:
        raise ValueError("Inventory fell by more than 20%. Check the directory before you replace the snapshot.")
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise TypeError("Invalid listing.")
        key = row["id"]
        listing_url(key)
        if key in seen or key != f"{row['source']}/{row['skillId']}":
            raise ValueError("Duplicate or inconsistent listing ID.")
        if not isinstance(row["name"], str) or type(row["installs"]) is not int or row["installs"] < 0:
            raise ValueError("Invalid listing metadata.")
        seen.add(key)
    return rows


def scan(previous: dict, fixture: Path | None) -> dict:
    data = json.loads(read_page(SEARCH, fixture, "search.json"))
    rows = inventory(data, previous["count"])
    old = {item["id"]: item for item in previous["skills"]}
    items = []
    failures = 0
    for index, row in enumerate(rows, 1):
        key = row["id"]
        url = listing_url(key)
        prior = old.pop(key, {})
        if not fixture:
            time.sleep(0.5)
        try:
            text = body_text(read_page(url, fixture, f"pages/{index:02}.html"))
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            topics = [name for name, pattern in TOPICS.items() if re.search(pattern, text, re.IGNORECASE)]
            status = "ok"
            failures = 0
        except (OSError, ValueError, HTTPException) as exc:
            if isinstance(exc, HTTPError) and exc.code in (401, 403, 429):
                raise
            failures += 1
            if failures >= 3:
                raise ValueError("Three consecutive listing failures. Check service availability and page format.") from exc
            digest = prior.get("sha256")
            topics = prior.get("topics", [])
            status = "unreachable"
        items.append({"id": key, "name": row["name"], "url": url, "installs": row["installs"],
                      "sha256": digest, "status": status, "topics": topics})
    for item in old.values():
        items.append({**item, "status": "missing"})
    return {"checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "query": "genealogy", "count": len(rows), "skills": items}


def changes(previous: dict, current: dict) -> str:
    groups = {k: [] for k in ("Added", "Content changed", "Missing from results",
                              "Unreachable", "Available again", "Metadata only")}
    old = {item["id"]: item for item in previous["skills"]}
    for item in current["skills"]:
        key = item["id"]
        link = f"- [`{key}`]({listing_url(key)})"
        prior = old.get(key)
        if item["status"] == "missing":
            groups["Missing from results"].append(link)
            continue
        if not prior:
            groups["Added"].append(link)
        if item["status"] == "unreachable":
            groups["Unreachable"].append(link)
            continue
        if not prior:
            continue
        if prior["status"] != "ok":
            groups["Available again"].append(link)
        if prior["sha256"] and prior["sha256"] != item["sha256"]:
            groups["Content changed"].append(link)
        elif prior["status"] == "ok":
            details = []
            if prior["name"] != item["name"]:
                details.append("name changed")
            if prior["installs"] != item["installs"]:
                details.append(f"{prior['installs']} to {item['installs']} installs")
            if details:
                groups["Metadata only"].append(f"{link} ({', '.join(details)})")
    count = current["count"]
    read = sum(item["status"] == "ok" for item in current["skills"])
    lines = ["# Genealogy skills review", "", f"{current['checked_at']} · {count} listings · {read} bodies checked.",
             "", "Review new or changed material before you reuse an idea. Missing entries may return in a later search."]
    for label, links in groups.items():
        lines.extend(["", f"## {label} ({len(links)})", "", *(links or ["None."])])
    return "\n".join(lines) + "\n"


def review(current: dict, baseline: dict, ranking: list[dict]) -> str:
    """Keep content changes open until a maintainer updates the reviewed inventory."""
    reviewed = {row["id"]: row for row in baseline["skills"]}
    scores = {row["id"]: row for row in ranking}
    if scores.keys() != reviewed.keys() or len(scores) != len(ranking):
        raise ValueError("Check IDs in the reviewed snapshot and RICE table.")
    queue, backlog, rotation, inventory_rows = [], [], [], []
    week = (datetime.fromisoformat(current["checked_at"]).date().toordinal() - 1) // 7
    groups = {}
    for row in current["skills"]:
        if row["status"] == "ok":
            groups.setdefault(row["sha256"], []).append(row["id"])
    for row in current["skills"]:
        key = row["id"]
        link = f"[`{key}`]({listing_url(key)})"
        origin = reviewed.get(key)
        decision = scores.get(key)
        prior = f"{decision['decision']}, {decision['score']}" if decision else "unscored"
        status = row["status"]
        if status == "ok":
            if not origin:
                status = "new"
            elif origin["sha256"] != row["sha256"]:
                status = "changed"
            else:
                status = "reviewed"
        tags = set(row["topics"])
        if status in ("new", "changed"):
            old = set(origin["topics"]) if origin else set()
            delta = [f"+{tag}" for tag in sorted(tags - old)] + [f"-{tag}" for tag in sorted(old - tags)]
            change = ", ".join(delta) or "same topic labels"
            peers = [peer for peer in groups[row["sha256"]] if peer != key]
            tests = [CHECKS[tag] for tag in sorted(tags ^ old or tags)]
            if peers:
                action = f"Compare with `{peers[0]}` before you score a duplicate."
            else:
                action = " ".join(tests[:2]) or "Check relevance to family history."
            queue.append(f"- {link} ({status}, {change}). Previous assessment {prior}. {action}")
        elif status == "reviewed" and decision["decision"] == "defer":
            backlog.append((int(decision["rank"]), f"- {link} ({decision['score']}). {decision['opportunity']}"))
        if status == "reviewed" and (int(decision["position"]) - 1) % 13 == week % 13:
            rotation.append(f"- {link} ({prior}). {decision['observation']} {decision['opportunity']}")
        inventory_rows.append(f"| {link} | {status} | {prior} | {', '.join(sorted(tags)) or 'none'} |")
    lines = ["# Review against the last assessment", "", current["checked_at"], "",
             f"## New or changed instructions ({len(queue)})", "",
             "Read the source before you score a new idea. Treat keyword matches as leads.", "",
             *(queue or ["None."]), "", "## Highest deferred ideas with unchanged text", "",
             *([text for _, text in sorted(backlog)[:3]] or ["None."]), "",
             "## This week’s rotation", "",
             "Compare these earlier decisions with the current skill. Revisit one group each week for 13 weeks.", "",
             *(rotation or ["None."]), "",
             f"## All tracked listings ({len(inventory_rows)})", "",
             f"Found {len(groups)} distinct accessible texts. For missing or unreachable items, use the last known topics.", "",
             "| Listing | Review state | Last decision (RICE) | Topic matches |", "|---|---|---|---|",
             *inventory_rows]
    return "\n".join(lines) + "\n"


def save(path: Path, text: str) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as handle:
        handle.write(text)
    Path(handle.name).replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="Local directory for snapshot.json and changes.md")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--baseline", type=Path, help="First comparison snapshot if the output directory has none")
    source.add_argument("--review-dir", type=Path, help="Directory with skills-snapshot.json and skills-rice.csv")
    parser.add_argument("--fixture-dir", type=Path, help="Read search.json and pages/01.html onward offline")
    args = parser.parse_args(argv)
    target = args.output / "snapshot.json"
    try:
        baseline = args.baseline
        if args.review_dir:
            baseline = args.review_dir / "skills-snapshot.json"
            assessed = json.loads(baseline.read_text(encoding="utf-8"))
            with (args.review_dir / "skills-rice.csv").open(newline="", encoding="utf-8") as handle:
                ranking = list(csv.DictReader(handle))
        if target.exists():
            baseline = target
        previous = {"count": 0, "skills": []}
        if baseline:
            previous = json.loads(baseline.read_text(encoding="utf-8"))
            if previous["query"] != "genealogy":
                raise ValueError("Unknown snapshot format.")
        current = scan(previous, args.fixture_dir)
        report = changes(previous, current)
        snapshot = json.dumps(current, ensure_ascii=False, indent=2) + "\n"
        args.output.mkdir(parents=True, exist_ok=True)
        if args.review_dir:
            analysis = review(current, assessed, ranking)
            history = args.output / "history"
            history.mkdir(exist_ok=True)
            stamp = current["checked_at"][:19].replace(":", "") + "Z"
            save(history / f"{stamp}.json", snapshot)
            save(history / f"{stamp}.md", report + "\n" + analysis)
            save(args.output / "review.md", analysis)
        save(args.output / "changes.md", report)
        save(target, snapshot)
        print(report)
        return 0
    except (OSError, ValueError, KeyError, TypeError, csv.Error, HTTPException) as exc:
        print(f"Review stopped. Snapshot unchanged. {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

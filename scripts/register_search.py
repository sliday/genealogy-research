#!/usr/bin/env python3
"""Register structured search leads into an existing case's CSV registers.

Stdlib only. Supports JSON inputs with:
  - "source": "manual"       (any website, archive, book, or database search)
  - "source": "familysearch" (saved lawful FamilySearch fragment candidates)
  - "source": "gwar"         (saved GWAR WWI search hits)

Saves raw JSON snapshots with SHA-256 checksums under <case-dir>/sources/<source>/,
appends deduplicated rows to artifact-register.csv and search-log.csv atomically,
and strictly marks imported items as `lead-only` with blank `independence_group`
(never creating persons, claims, or relationships automatically).

Usage:
  python3 scripts/register_search.py --case-dir ~/family-cases/my-case --input search.json --research-goal "Check parish births 1875-1882"
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import urllib.parse
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
GWAR_CARD_PAGES = ("chelovek_donesenie", "chelovek_gospital", "chelovek_plen")
MANUAL_TEXT_FIELDS = (
    "source_url_or_path", "repository_or_archive", "archival_reference",
    "record_date", "place_as_written", "names_as_written", "language_script", "summary",
)
MANUAL_ITEM_KEYS = {"id", "source_title", "snapshot", *MANUAL_TEXT_FIELDS}


class RegisterError(ValueError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_outside_skill(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    try:
        resolved.relative_to(SKILL_ROOT)
        raise RegisterError(f"Refusing to write case data inside skill repository ({SKILL_ROOT}).")
    except ValueError:
        return resolved


def canonical_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fingerprint(obj) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()[:16]


@contextmanager
def case_lock(lock_path: Path):
    """Exclusive lockfile guard preventing concurrent read-modify-write races."""
    try:
        fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise RegisterError(
            f"Case register is currently locked ({lock_path}). Wait for the other process or remove a stale lock."
        ) from exc
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(f"pid={os.getpid()} started={utc_now()}\n")
        yield
    finally:
        lock_path.unlink(missing_ok=True)


def atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_name, target)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def read_register(path: Path, id_field: str) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        if not fields or id_field not in fields:
            raise RegisterError(f"Invalid CSV register: {path.name}")
        rows = list(reader)
    if any(None in r or any(v is None for v in r.values()) for r in rows):
        raise RegisterError(f"Malformed CSV row in {path.name}")
    ids = [r[id_field] for r in rows]
    if any(not v for v in ids) or len(set(ids)) != len(ids):
        raise RegisterError(f"Blank or duplicate {id_field} in {path.name}")
    return fields, rows


def save_register(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    atomic_write_bytes(path, buf.getvalue().encode("utf-8"))


def next_id(rows: list[dict[str, str]], field: str, prefix: str) -> str:
    nums = [
        int(m.group(1))
        for r in rows
        if (m := re.fullmatch(re.escape(prefix) + r"(\d+)", r[field]))
    ]
    return f"{prefix}{max(nums, default=0) + 1:04d}"


def strip_capture_ts(value):
    if isinstance(value, dict):
        return {k: strip_capture_ts(v) for k, v in value.items() if k != "captured_at"}
    if isinstance(value, list):
        return [strip_capture_ts(v) for v in value]
    return value


def snapshot_key(source: str, identity: str, snapshot) -> str:
    cleaned = strip_capture_ts(snapshot)
    if source == "gwar" and isinstance(cleaned, dict):
        cleaned = {k: v for k, v in cleaned.items() if k not in ("_score", "sort", "_explanation")}
    return fingerprint({"source": source, "id": identity, "snapshot": cleaned})


def manual_items(data: dict) -> list[dict]:
    domain, query = data.get("source_or_domain"), data.get("query")
    if not isinstance(domain, str) or not domain.strip():
        raise RegisterError("manual input requires non-empty string 'source_or_domain'")
    if not (isinstance(query, dict) and query) and not (isinstance(query, str) and query.strip()):
        raise RegisterError("manual input requires non-empty string or object 'query'")
    if "captured_at" in data and not isinstance(data["captured_at"], str):
        raise RegisterError("'captured_at' must be a string")
    if not isinstance(data.get("items"), list):
        raise RegisterError("manual input requires 'items' list (empty list if 0 hits)")
    out: list[dict] = []
    for idx, item in enumerate(data["items"], 1):
        if not isinstance(item, dict):
            raise RegisterError(f"manual item #{idx} must be a JSON object")
        unknown = sorted(set(item) - MANUAL_ITEM_KEYS)
        if unknown:
            raise RegisterError(f"manual item #{idx} has unknown fields: {', '.join(unknown)}")
        for req in ("id", "source_title"):
            if not isinstance(item.get(req), str) or not item[req].strip():
                raise RegisterError(f"manual item #{idx} requires non-empty string '{req}'")
        for tf in MANUAL_TEXT_FIELDS:
            if tf in item and not isinstance(item[tf], str):
                raise RegisterError(f"manual item #{idx} field '{tf}' must be a string")
        if "snapshot" in item and not isinstance(item["snapshot"], dict):
            raise RegisterError(f"manual item #{idx} field 'snapshot' must be an object")
        out.append({
            "id": item["id"],
            "snapshot": {"source_or_domain": domain.strip(), **item},
            "captured_at": data.get("captured_at", ""),
            "source_title": item["source_title"],
            **{f: item.get(f, "") for f in MANUAL_TEXT_FIELDS if f not in ("repository_or_archive", "summary")},
            "repository_or_archive": item.get("repository_or_archive") or "verify from source",
            "summary": item.get("summary") or "Search lead; verify original record and identity.",
        })
    return out


def fs_items(data: dict) -> list[dict]:
    candidates = data.get("candidates")
    if not isinstance(candidates, list):
        raise RegisterError("familysearch input requires a 'candidates' list")
    out: list[dict] = []
    for cand in candidates:
        record, rid = cand.get("record"), cand.get("rid")
        if not rid or not isinstance(record, dict) or not isinstance(record.get("persons"), dict) or not record["persons"]:
            raise RegisterError("malformed familysearch candidate")
        people = record["persons"]
        principal = next((pid for pid, p in people.items() if p.get("principal")), next(iter(people)))
        ark = people[principal].get("ark", "")
        if record.get("browser_url"):
            url = record["browser_url"]
        elif ark.startswith("https://www.familysearch.org/"):
            url = ark
        elif ark and not urllib.parse.urlsplit(ark).scheme:
            url = "https://www.familysearch.org/ark:/61903/1:1:" + urllib.parse.quote(ark, safe="")
        else:
            url = ""
        locations = cand.get("locations", [])
        ref = {
            "RID": rid if record.get("identifier_kind") != "local-browser-observation" else "",
            "local_observation_id": rid if record.get("identifier_kind") == "local-browser-observation" else "",
            "locations": locations,
        }
        names = list(dict.fromkeys(
            n for p in people.values() for n in (p.get("names") or [p.get("name", "")]) if n
        ))
        out.append({
            "id": str(rid),
            "snapshot": record,
            "locations": locations,
            "captured_at": record.get("captured_at", ""),
            "source_title": f"FamilySearch index entry {rid}",
            "source_url_or_path": url,
            "repository_or_archive": "FamilySearch; verify holding archive",
            "archival_reference": json.dumps(ref, ensure_ascii=False, sort_keys=True),
            "names_as_written": "; ".join(names),
            "summary": "FamilySearch index lead; verify scan image, identity, and kinship.",
        })
    return out


def gwar_items(data: dict) -> list[dict]:
    if not isinstance(data.get("hits"), list):
        raise RegisterError("gwar input requires a 'hits' list")
    out: list[dict] = []
    for hit in data["hits"]:
        if not isinstance(hit, dict) or not hit.get("_id") or not isinstance(hit.get("_source"), dict):
            raise RegisterError("malformed gwar hit")
        src = hit["_source"]
        ident = "|".join(str(hit.get(f, "")) for f in ("_index", "_type", "_id"))
        name = " ".join(str(src.get(f) or "") for f in ("last_name", "first_name", "middle_name")).strip()
        url = "https://gwar.mil.ru/heroes/"
        if hit.get("_type") in GWAR_CARD_PAGES and re.fullmatch(r"[0-9]+", str(hit["_id"])):
            url += f"{hit['_type']}{hit['_id']}/"
        place = ", ".join(
            str(src[f]) for f in ("birth_place", "birth_place_volost", "birth_place_uezd", "birth_place_gubernia")
            if src.get(f)
        )
        out.append({
            "id": ident,
            "snapshot": hit,
            "captured_at": data.get("captured_at", ""),
            "source_title": f"GWAR — {name or hit['_id']}",
            "source_url_or_path": url,
            "repository_or_archive": "GWAR (RGVIA); verify original card image",
            "archival_reference": json.dumps({
                "card": ident,
                "documents_pages": src.get("documents_pages", {}),
                "military_unit_name": src.get("military_unit_name", ""),
            }, ensure_ascii=False, sort_keys=True),
            "record_date": str(src.get("event_date_from") or ""),
            "place_as_written": place,
            "names_as_written": name,
            "summary": "WWI GWAR card lead; verify place meaning and identity on the scan.",
        })
    return out


def register(case_dir: Path, input_path: Path, research_goal: str) -> dict:
    case = ensure_outside_skill(case_dir)
    raw_bytes = input_path.expanduser().read_bytes()
    data = json.loads(raw_bytes.decode("utf-8-sig"))
    source = data.get("source") if isinstance(data, dict) else None
    if source not in ("manual", "familysearch", "gwar"):
        raise RegisterError("Input JSON must declare 'source' as 'manual', 'familysearch', or 'gwar'")

    items = {"manual": manual_items, "familysearch": fs_items, "gwar": gwar_items}[source](data)
    coverage = data.get("coverage")
    if source == "manual" and coverage is None:
        coverage = {"complete": False}
    if not isinstance(coverage, dict) or type(coverage.get("complete")) is not bool:
        raise RegisterError("Input JSON must include coverage object with boolean 'complete'")
    if source == "familysearch" and any(coverage.get(k) for k in ("unresolved_pages", "blocked_pages")):
        coverage = {**coverage, "complete": False}

    for req_file in ("person-register.csv", "artifact-register.csv", "claims-register.csv",
                     "relationship-register.csv", "search-log.csv"):
        if not (case / req_file).is_file():
            raise RegisterError(
                f"Missing {req_file} in {case}. Run `python3 scripts/evidence_audit.py --init --case-dir {case}` first."
            )

    with case_lock(case / ".register-search.lock"):
        artifact_path, log_path = case / "artifact-register.csv", case / "search-log.csv"
        artifact_fields, artifacts = read_register(artifact_path, "artifact_id")
        log_fields, logs = read_register(log_path, "search_id")

        seen_keys: dict[str, dict[str, str]] = {}
        artifact_ids: list[str] = []
        added = 0

        for item in items:
            key = snapshot_key(source, item["id"], item["snapshot"])
            marker = f"source_key={key}"
            prev = seen_keys.get(key) or next((r for r in artifacts if marker in r.get("access_notes", "")), None)
            if prev:
                artifact_ids.append(prev["artifact_id"])
                continue

            snap_path = ensure_outside_skill(case / "sources" / source / f"{key}.json")
            payload = {
                "source": source,
                "source_record_id": item["id"],
                "record": item["snapshot"],
                "locations": item.get("locations", []),
                "registered_at": utc_now(),
            }
            snap_bytes = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            if snap_path.exists():
                snap_bytes = snap_path.read_bytes()
                existing_snap = json.loads(snap_bytes.decode("utf-8"))
                if (
                    existing_snap.get("source_record_id") != item["id"]
                    or strip_capture_ts(existing_snap.get("record")) != strip_capture_ts(item["snapshot"])
                ):
                    raise RegisterError(f"Existing snapshot {snap_path.name} does not match incoming record {item['id']}")
            else:
                atomic_write_bytes(snap_path, snap_bytes)

            aid = next_id(artifacts, "artifact_id", "A-")
            row = {f: "" for f in artifact_fields}
            row.update({k: v for k, v in item.items() if k in row})
            row.update({
                "artifact_id": aid,
                "captured_at": item["captured_at"] or utc_now(),
                "source_url_or_path": item["source_url_or_path"] or str(snap_path),
                "source_type": "unknown" if source == "manual" else "index",
                "originality": "unknown" if source == "manual" else "index",
                "directness": "lead-only",
                "status": "lead-only",
                "provenance_level": (
                    "manual-lead; original unverified" if source == "manual" else "index-located; original unverified"
                ),
                "access_notes": f"{marker}; snapshot={snap_path.relative_to(case)}",
                "sha256": hashlib.sha256(snap_bytes).hexdigest(),
                "reliability_notes": "Unverified lead; inspect original record and assign independence_group.",
            })
            artifacts.append(row)
            seen_keys[key] = row
            artifact_ids.append(aid)
            added += 1

        artifact_ids = list(dict.fromkeys(artifact_ids))
        complete = coverage["complete"] and not data.get("blocked")
        if complete:
            result_status = "found" if artifact_ids else "not-found"
        else:
            result_status = "blocked" if data.get("blocked") else "partial"

        log_key = fingerprint({
            "source": source, "query": data.get("query"), "coverage": coverage,
            "artifacts": artifact_ids, "goal": research_goal, "input": fingerprint(data),
        })
        log_marker = f"search_key={log_key}"
        new_log = not any(log_marker in r.get("filters", "") for r in logs)
        if new_log:
            lrow = {f: "" for f in log_fields}
            lrow.update({
                "search_id": next_id(logs, "search_id", "S-"),
                "timestamp": utc_now(),
                "research_goal": research_goal,
                "query": json.dumps(data.get("query"), ensure_ascii=False, sort_keys=True),
                "source_or_domain": {"familysearch": "familysearch.org", "gwar": "gwar.mil.ru"}.get(source)
                or data["source_or_domain"],
                "filters": json.dumps({
                    "key": log_marker,
                    "coverage": coverage,
                    "input": str(input_path.expanduser().resolve()),
                    "sha256": hashlib.sha256(raw_bytes).hexdigest(),
                }, ensure_ascii=False, sort_keys=True),
                "result_status": result_status,
                "artifact_ids": ";".join(artifact_ids),
                "blocker": json.dumps(data["blocked"], ensure_ascii=False) if data.get("blocked") else "",
                "next_step": "Verify originals, disambiguate candidates, and assign independence_group.",
            })
            logs.append(lrow)

        save_register(artifact_path, artifact_fields, artifacts)
        save_register(log_path, log_fields, logs)
        return {
            "added_artifacts": added,
            "artifact_ids": artifact_ids,
            "added_search_log": new_log,
            "result_status": result_status,
            "claims_created": 0,
            "persons_created": 0,
            "relationships_created": 0,
        }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--case-dir", required=True, type=Path, help="Existing initialized case directory")
    ap.add_argument("--input", required=True, type=Path, help="Search JSON (source: manual | familysearch | gwar)")
    ap.add_argument("--research-goal", required=True, help="Research question addressed by this search")
    args = ap.parse_args(argv)
    try:
        out = register(args.case_dir, args.input, args.research_goal)
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0
    except (RegisterError, OSError, ValueError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

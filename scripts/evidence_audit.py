#!/usr/bin/env python3
"""Audit genealogy case CSV registers for integrity and corroboration discipline.

Stdlib only. Validates referential integrity, malformed CSV rows, duplicate IDs,
independence_group backing, GPS conclusion status discipline, stored hashes of
local case files, birth and death dates, and search-log linkage without declaring
historical truth. Compares the grades and kinship headings in final-report.md with
the registers and says when it found no such report. Compares grades beside claim
and relationship IDs in report.html too. Lists the people a report names by ID whom
the person register does not mark deceased, and those marked living whom it names in
full. Counts uncited leads without a source
group and says when a case has no search log.

Also supports scaffolding a new case folder with --init (refuses to write inside
this skill repository to keep private family data out of git checkouts).

Usage:
  python3 scripts/evidence_audit.py --case-dir ~/family-cases/my-case
  python3 scripts/evidence_audit.py --case-dir ~/family-cases/my-case --json --strict
  python3 scripts/evidence_audit.py --init --case-dir ~/family-cases/my-case
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import unicodedata
import urllib.parse
from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Iterable

REGISTER_SCHEMAS: dict[str, list[str]] = {
    "person-register.csv": [
        "person_id", "preferred_label", "living_status", "names_as_written",
        "normalized_name_variants", "birth_estimate", "death_estimate", "places",
        "historical_jurisdictions", "relatives_as_reported", "occupation_or_status",
        "confession_or_community_as_recorded", "source_artifact_ids",
        "candidate_status", "merge_or_split_rationale", "notes",
    ],
    "artifact-register.csv": [
        "artifact_id", "captured_at", "source_title", "source_url_or_path",
        "source_type", "repository_or_archive", "archival_reference", "record_date",
        "place_as_written", "language_script", "person_ids", "names_as_written",
        "summary", "provenance_level", "directness", "originality",
        "independence_group", "legibility", "access_notes", "sha256",
        "related_claim_ids", "reliability_notes", "status",
    ],
    "claims-register.csv": [
        "claim_id", "claim_text", "subject_person_ids", "claim_type",
        "artifact_ids", "supporting_independence_groups",
        "contradicting_artifact_ids", "status", "confidence", "rationale",
        "next_action",
    ],
    "relationship-register.csv": [
        "relationship_id", "person_a_id", "relationship_type", "person_b_id",
        "biological_legal_household", "claim_ids", "supporting_artifact_ids",
        "contradicting_artifact_ids", "independence_groups", "status",
        "confidence", "rationale",
    ],
    "search-log.csv": [
        "search_id", "timestamp", "target_person_ids", "research_goal", "query",
        "language_locale", "source_or_domain", "filters", "result_status",
        "artifact_ids", "blocker", "next_step",
    ],
    "artifact-region.csv": [
        "region_id", "artifact_id", "claim_ids", "image_path", "locator", "box",
        "rotation", "label", "reading", "translation", "reader", "notes",
    ],
    "event-register.csv": [
        "event_id", "person_ids", "event_type", "date_as_written", "calendar",
        "date_sorted", "place_id", "claim_ids", "artifact_ids", "status", "notes",
    ],
    "place-register.csv": [
        "place_id", "name_as_written", "period_jurisdiction", "modern_name",
        "latitude", "longitude", "precision", "source", "notes",
    ],
}

REQUIRED_COLUMNS: dict[str, set[str]] = {
    "person-register.csv": {"person_id"},
    "artifact-register.csv": {
        "artifact_id", "independence_group", "directness", "originality",
        "related_claim_ids", "status",
    },
    "claims-register.csv": {
        "claim_id", "artifact_ids", "supporting_independence_groups",
        "contradicting_artifact_ids", "status", "rationale",
    },
    "relationship-register.csv": {
        "relationship_id", "person_a_id", "person_b_id", "claim_ids",
        "supporting_artifact_ids", "contradicting_artifact_ids",
        "independence_groups", "status", "rationale",
    },
}

# Older cases lack these files. Audit them only when present.
OPTIONAL_COLUMNS: dict[str, set[str]] = {
    "artifact-region.csv": {"region_id", "artifact_id", "image_path", "box"},
    "event-register.csv": {"event_id", "person_ids", "event_type", "status"},
    "place-register.csv": {"place_id", "name_as_written"},
}

# Supports both the canonical 5 GPS statuses and ex-USSR corroboration aliases.
GPS_STATUSES = {"proven", "probable", "possible", "unresolved", "disproven"}
COMPAT_STATUSES = {
    "hypothesis", "single-source", "corroborated", "strongly-corroborated",
    "contradicted",
}
VALID_STATUSES = {""} | GPS_STATUSES | COMPAT_STATUSES
CORROBORATED_STATUSES = {"proven", "corroborated", "strongly-corroborated"}
DIRECT_REQUIRED_STATUSES = {"proven", "strongly-corroborated"}
SINGLE_CHAIN_STATUSES = {"probable", "single-source"}
GRADE_RANK = {"possible": 1, "hypothesis": 1, "probable": 2, "single-source": 2} | dict.fromkeys(CORROBORATED_STATUSES, 3)
VALID_CONFIDENCE = {"", "low", "moderate", "high"}
DIRECT_ORIGINALS = {"original", "image-of-original", "official-extract"}
PLACEHOLDERS = {"", "?", "-", "unknown", "unverified", "n/a", "none", "null", "tbd", "–", "—", "...", "…",
                "n.a.", "tbc", "not known", "неизвестно", "невідомо", "нет", "nieznane", "brak", "unbekannt", "keine"}
DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"
DASH_FOLD = str.maketrans(dict.fromkeys(DASHES, "-"))
# Cyrillic letters that look like Latin ones, after casefold.
LOOKALIKE_FOLD = str.maketrans("авекмнорстухіјѕ", "abekmhopctyxijs")
# Words that name a level of a reference. Any other word can name the archive.
LEVEL_WORDS = set(
    "fond fonds fonda op opis inventory delo unit file folio fol leaf list ob act akt aktu page pp volume vol no nr "
    "series ser item box roll film image frame entry record book sygn poz str "
    "fols folios ff leaves sheet sheets acts pages vols volumes nos numbers items boxes rolls films images frames "
    "entries records books files units "
    "bd band bestand bl blatt seite akte karta strona teczka zespół liasse registre feuille acte vue busta foglio atto "
    "legajo libro foja byla lapas "
    "фонд фонда опись описи оп дело дела дд ед хр лист листа листы листов лл об акт акта акты стр страница страницы "
    "том тома кн книга книги запись записи спр справа справи арк аркуш аркуші".split()
)
SHA256_RE = re.compile(r"[0-9a-f]{64}")
ROTATIONS = {"", "0", "90", "-90", "180"}
PLACE_PRECISIONS = {"building", "settlement", "parish", "district", "region"}
SORTED_DATE_RE = re.compile(r"\d{4}(?:-\d{2}(?:-\d{2})?)?")
MAX_FIELD_CHARS = 2**31 - 1  # A long transcription passes the csv default. Windows accepts no higher limit.
UNVERIFIED_MARK = "original unverified"  # register_search.py writes it for each lead.
TREE_NOUNS = set("tree trees drzewo drzewa древо древа дерево stammbaum stammbäume arbre arbres".split())
# A label made only of these words names a user tree. "Register image found through a user tree" does not.
TREE_WORDS = TREE_NOUNS | set(
    "a an the of on by from and my online web website internet site page user users member members public private shared "
    "family genealogy genealogical genealogic contributed submitted uploaded collaborative compiled derivative unsourced "
    "ancestry com org myheritage heritage geni wikitree familysearch geneanet findmypast gedmatch gedcom copy "
    "genealogiczne rodzinne internetowe użytkownika семейное родословное генеалогическое онлайн пользователя интернет "
    "пользовательское родинне сімейне генеалогічне родовідне користувача familien généalogique famille en ligne".split())
SNAPSHOT_RE = re.compile(r"(?:^|;)\s*snapshot=([^;]+)")
MULTIPAGE_RE = re.compile(r"\.(?:pdf|djvu?|tiff?|zip|cbz)(?!\w)", re.I)
EXPORTED_RE = re.compile("export|eksport|экспорт|експорт", re.I)
JULIAN_RE = re.compile(
    r"\W*(?:(?:@#d)?julian|juliań|julien|юлиан|юліан|old style\b|o\. ?s\.|stary styl\b|старый стиль\b|старий стиль\b|alter stil\b)")
LIFE_EVENTS = {
    "marriage", "wedding", "divorce", "census", "residence", "occupation", "immigration", "emigration", "naturalization", "naturalisation"}
MIN_PARENT_AGE = 14  # references/dating-estimation-and-kin-terms.md


def split_ids(value: str) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.replace(",", ";").split(";") if part.strip()]


class Row(dict):
    """CSV row that remembers its position in the file, counting the header as 1."""
    number = 0


def read_csv(path: Path, required: set[str]) -> tuple[list[dict[str, str]], list[str]]:
    errors: list[str] = []
    csv.field_size_limit(MAX_FIELD_CHARS)
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, strict=True)
            if not reader.fieldnames:
                return [], [f"{path.name}: missing header row"]
            headers = [field.strip() for field in reader.fieldnames]
            if "" in headers or len(headers) != len(set(headers)):
                return [], [f"{path.name}: blank or duplicate CSV column"]
            primary_key = REGISTER_SCHEMAS[path.name][0] if path.name in REGISTER_SCHEMAS else None
            missing = sorted(required - set(reader.fieldnames))
            if missing:
                errors.append(f"{path.name}: missing required columns: {', '.join(missing)}")
            rows: list[dict[str, str]] = []
            for number, row in enumerate(reader, start=2):
                # Spreadsheets leave rows of bare commas after the data.
                if not any(any(v) if isinstance(v, list) else v for v in row.values()):
                    continue
                if None in row:
                    errors.append(
                        f"{path.name}: line {reader.line_num} has more fields than header (unquoted comma?)"
                    )
                    row.pop(None)
                if any(value is None for value in row.values()):
                    present = sum(value is not None for value in row.values())
                    errors.append(
                        f"{path.name}: line {reader.line_num} has fewer fields than header "
                        f"({present} of {len(reader.fieldnames)}); columns may be shifted"
                    )
                if primary_key and re.search("[,;]", row.get(primary_key) or ""):
                    errors.append(f"{path.name}: line {reader.line_num} has a list separator in {primary_key}")
                    continue
                rows.append(Row({k: (v or "").strip() for k, v in row.items()}))
                rows[-1].number = number
            return rows, errors
    except (OSError, UnicodeError, csv.Error) as exc:
        return [], [f"{path.name}: read error: {exc}"]


def parse_region_box(value: str) -> tuple[float, float, float, float]:
    """Parse fractions of the upright image, measured from the upper left."""
    try:
        x0, y0, x1, y1 = (float(part) for part in value.split(","))
    except ValueError:
        raise ValueError("box needs four numbers: x0,y0,x1,y1") from None
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError("box must stay inside the image: 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1")
    return x0, y0, x1, y1


def duplicate_ids(rows: Iterable[dict[str, str]], field: str) -> list[str]:
    ids = [row.get(field, "") for row in rows if row.get(field, "")]
    return sorted(key for key, count in Counter(ids).items() if count > 1)


def group_key(label: str) -> str:
    return unicodedata.normalize("NFC", label.strip()).casefold()


def chain_key(label: str) -> str:
    """Fold dash and spacing variants. Keep R1, R-1 and R 1 apart."""
    return group_key(" ".join(label.translate(DASH_FOLD).split()))


@lru_cache(maxsize=256)
def label_key(value: str) -> str:
    return re.sub(r"[\s_-]+", "-", value.strip()).casefold()


@lru_cache(maxsize=4096)
def source_group_key(label: str) -> str:
    """Fold lookalike letters too. References keep theirs, because LEVEL_WORDS has Cyrillic words."""
    return chain_key(label).translate(LOOKALIKE_FOLD)


@lru_cache(maxsize=4096)
def names_no_group(label: str) -> bool:
    return chain_key(label) in PLACEHOLDERS or not re.search(r"[^\W_]|[;,]", label)


def artifact_group(artifact: dict[str, str]) -> str:
    label = artifact.get("independence_group", "")
    return "" if names_no_group(label) or ";" in label or "," in label else source_group_key(label)


def artifact_groups(
    artifact_ids: Iterable[str], artifact_by_id: dict[str, dict[str, str]]
) -> set[str]:
    groups: set[str] = set()
    for artifact_id in artifact_ids:
        group = artifact_group(artifact_by_id.get(artifact_id, {}))
        if group:
            groups.add(group)
    return groups


def is_lead(artifact: dict[str, str]) -> bool:
    return any(label_key(artifact.get(field, "")) == "lead-only" for field in ("status", "directness"))


def is_user_tree(artifact: dict[str, str]) -> bool:
    """Say whether the source type or provenance names only a family tree. A scan attached to a tree is a record."""
    if label_key(artifact.get("originality", "")) in DIRECT_ORIGINALS - {"original"}:
        return False
    kind, provenance = (set(re.findall(r"[^\W\d_]+", group_key(artifact.get(field, ""))))
                        for field in ("source_type", "provenance_level"))
    if kind and not kind <= TREE_WORDS and group_key(artifact.get("source_type", "")) not in PLACEHOLDERS:
        return False
    return any(words <= TREE_WORDS and words & TREE_NOUNS for words in (kind, provenance))


def address_key(url: str) -> str:
    """Reduce a web address to host, path and query. Keep the case of the path.

    A FamilySearch ark alone names its record or image. Its language and browsing parts do not.
    """
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return url
    if parts.scheme not in {"http", "https"}:
        return url
    if ark := re.search(r"/ark:/?(61903/\d+:\d+:[\w-]+)", parts.path):
        parts = parts._replace(path=f"/ark:/{ark[1]}", query="", fragment="")
    return parts._replace(
        scheme="", netloc=parts.netloc.lower().removeprefix("www."), path=parts.path.removesuffix("/")).geturl()


def shared_locators(supporting: Iterable[str], artifact_by_id: dict[str, dict[str, str]]) -> dict[tuple[str, ...], str]:
    """Map artifacts from different groups to the reference or address they share."""
    by_ref: dict[tuple[str, str], dict[str, str]] = {}
    by_url: dict[str, dict[str, str]] = {}
    refs: dict[str, str] = {}
    for aid in dict.fromkeys(supporting):
        artifact = artifact_by_id.get(aid, {})
        group = artifact_group(artifact)
        if not group:
            continue
        ref, url = chain_key(artifact.get("archival_reference", "")), artifact.get("source_url_or_path", "").strip()
        refs[aid] = "" if ref in PLACEHOLDERS else ref
        # "Act 12" recurs in every archive. A fuller signature can match across portals.
        numbers = len(re.findall(r"\d+", ref))
        if numbers:
            named = any(word not in LEVEL_WORDS for word in re.findall(r"[^\W\d_]{2,}", ref))
            holder = "" if named and numbers >= 3 else chain_key(artifact.get("repository_or_archive", ""))
            by_ref.setdefault((ref, holder), {})[aid] = group
        if group_key(url) not in PLACEHOLDERS:
            by_url.setdefault(address_key(url), {})[aid] = group
    found: dict[tuple[str, ...], str] = {}
    for matches in by_ref.values():
        if len(set(matches.values())) > 1:
            found[tuple(sorted(matches))] = "archival_reference"
    for url, matches in by_url.items():
        if len(set(matches.values())) < 2 or len({refs[aid] for aid in matches} - {""}) > 1:
            continue
        try:
            parts = urllib.parse.urlsplit(url)
        except ValueError:
            continue
        if parts.netloc and not (parts.path.strip("/") or parts.query or parts.fragment):
            continue  # A site's home page locates no record.
        found.setdefault(tuple(sorted(matches)), "source_url_or_path")
    return found


def support_warnings(
    owner: str, status: str, supporting: list[str], contradicting: Iterable[str],
    artifact_by_id: dict[str, dict[str, str]], rationale: str = "",
) -> list[str]:
    warnings = []
    contrary = set(contradicting)
    if contrary and supporting:
        support = set(supporting)
        overlap = sorted(support & contrary)
        if overlap:
            warnings.append(f"{owner}: review artifacts listed as both supporting and contradicting: {', '.join(overlap)}")
        by_group: dict[str, set[str]] = {}
        for aid in sorted(support | contrary):
            group = artifact_group(artifact_by_id.get(aid, {}))
            if group:
                by_group.setdefault(group, set()).add(aid)
        for ids in by_group.values():
            if len(ids) > 1 and not ids.isdisjoint(support) and not ids.isdisjoint(contrary):
                warnings.append(
                    f"{owner}: review opposite readings within a source chain. "
                    f"Support: {', '.join(sorted(ids & support))}. Contrary: {', '.join(sorted(ids & contrary))}."
                )
    if contrary and status in SINGLE_CHAIN_STATUSES and group_key(rationale) in PLACEHOLDERS:
        warnings.append(f"{owner}: explain contrary evidence in the rationale")
    if not contrary and status in {"disproven", "contradicted"} and group_key(rationale) in PLACEHOLDERS:
        warnings.append(f"{owner}: cite contrary evidence or explain the rejection in the rationale")

    if supporting and (status in CORROBORATED_STATUSES or status in SINGLE_CHAIN_STATUSES):
        records = [aid for aid in supporting if not is_lead(artifact_by_id.get(aid, {}))]
        if not records:
            named = [f"{aid} ({', '.join(f for f in ('status', 'directness') if label_key(artifact_by_id[aid].get(f, '')) == 'lead-only')})"
                     for aid in dict.fromkeys(supporting)]
            warnings.append(
                f"{owner}: all supporting artifacts are lead-only. Verify the original records. Then update status and directness. "
                f"Fields that still say lead-only: {', '.join(named[:5])}" + (f" and {len(named) - 5} more" if len(named) > 5 else "") + "."
            )
        elif (status in CORROBORATED_STATUSES and len(records) < len(supporting)
              and len(artifact_groups(records, artifact_by_id)) < 2 <= len(artifact_groups(supporting, artifact_by_id))):
            warnings.append(f"{owner}: fewer than 2 independent chains without lead-only artifacts. Verify the originals.")
        if records and all(is_user_tree(artifact_by_id.get(aid, {})) for aid in records):
            warnings.append(
                f"{owner}: rests only on {', '.join(dict.fromkeys(records))}, which the register describes as a family tree. "
                "Find the record that the tree copies, or review the grade."
            )
    if status not in CORROBORATED_STATUSES:
        return warnings

    by_hash: dict[str, dict[str, str]] = {}
    for aid in supporting:
        artifact = artifact_by_id.get(aid, {})
        digest = artifact.get("sha256", "").lower()
        group = artifact_group(artifact)
        if group and SHA256_RE.fullmatch(digest):
            by_hash.setdefault(digest, {})[aid] = group
    for matches in by_hash.values():
        if len(set(matches.values())) > 1:
            warnings.append(
                f"{owner}: {', '.join(sorted(matches))} share a SHA-256 across independence groups. "
                "Check for copies or distinct records in a composite scan."
            )
    same_scan = {tuple(sorted(matches)) for matches in by_hash.values()}
    for ids, field in shared_locators(supporting, artifact_by_id).items():
        if ids not in same_scan:
            warnings.append(
                f"{owner}: {', '.join(ids)} cite the same {field} in different independence groups. "
                "Review whether they show one entry or distinct entries."
            )
    return warnings


OPEN_CONFLICT_RE = re.compile(
    r"\bunresolved|\bnot (?:yet )?(?:resolved|explained)|\bnierozstrzyg|\bnierozwiązan|\bungeklärt|\bungelöst|\bnon résolu"
    r"|\bне (?:разреш|реш|объясн|вирішен|поясн)|\bнеразреш|\bнерозв", re.I)


def unnamed_contrary(rationale: str, contrary: Iterable[str]) -> list[str]:
    """Return the contrary artifacts that the rationale leaves out. Bare IDs explain nothing."""
    contrary = list(dict.fromkeys(contrary))
    if OPEN_CONFLICT_RE.search(rationale):
        return contrary
    if not re.search(r"[^\W\d_]{3,}", re.sub(r"[\w-]*\d[\w-]*", " ", rationale)):
        return contrary
    folded = _id_key(rationale)
    return [aid for aid in contrary if not re.search(rf"(?<![\w-]){re.escape(_id_key(aid))}(?!\w|-\w)", folded)]


def unbacked_declared_groups(
    declared: str,
    valid_groups: set[str],
    artifact_ids: Iterable[str],
    malformed: dict[str, set[str]],
) -> list[str]:
    if names_no_group(declared):
        return []  # A lone mark names no group. In a list it poses as one more.
    already_reported = {
        g for aid in artifact_ids for g in malformed.get(aid, ())
    }
    labels = {source_group_key(g): g for g in split_ids(declared)}
    return sorted(g for key, g in labels.items() if key not in valid_groups and key not in already_reported)


def is_unverified(artifact: dict[str, str]) -> bool:
    return UNVERIFIED_MARK in chain_key(artifact.get("provenance_level", ""))


def is_unreadable(artifact: dict[str, str]) -> bool:
    return label_key(artifact.get("legibility", "")) in {"unreadable", "illegible"}


def unverified_note(artifact_ids: Iterable[str], artifact_by_id: dict[str, dict[str, str]]) -> str:
    ids = list(dict.fromkeys(artifact_ids))
    stale = [aid for aid in ids if is_unverified(artifact_by_id.get(aid, {}))]
    unread = [aid for aid in ids if is_unreadable(artifact_by_id.get(aid, {}))]
    note = ""
    if stale:
        note = (f". {', '.join(stale)}: provenance_level still says {UNVERIFIED_MARK!r}. "
                "Update it if you inspected the original.")
    if unread:
        note = (f"{note or '.'} {', '.join(unread)}: legibility says that nobody can read the record. "
                "Find a readable copy or review the grade.")
    return note


def has_direct_provenanced_record(
    artifact_ids: Iterable[str], artifact_by_id: dict[str, dict[str, str]]
) -> bool:
    for artifact_id in artifact_ids:
        row = artifact_by_id.get(artifact_id, {})
        provenance = row.get("provenance_level", "").strip().casefold()
        if (
            row.get("directness", "").casefold() == "direct"
            and not is_lead(row)
            and label_key(row.get("originality", "")) in DIRECT_ORIGINALS
            and not is_unreadable(row)
            and provenance not in PLACEHOLDERS
            and not is_unverified(row)
            and (
                row.get("source_url_or_path", "").strip().casefold() not in PLACEHOLDERS
                or row.get("archival_reference", "").strip().casefold() not in PLACEHOLDERS
            )
        ):
            return True
    return False


def relationship_warnings(rows: list[dict[str, str]], people: set[str]) -> list[str]:
    warnings = []
    seen: dict[tuple[str, str, str, str, bool], str] = {}
    first: dict[tuple[str, str, str, str], tuple[str, int]] = {}
    parents: dict[str, dict[str, str]] = {}
    for row in rows:
        rid = row.get("relationship_id", "")
        a, b = row.get("person_a_id", ""), row.get("person_b_id", "")
        if not rid or a == b or a not in people or b not in people:
            continue
        kind = label_key(row.get("relationship_type", ""))
        status = row.get("status", "").casefold()
        established = status in CORROBORATED_STATUSES or status in SINGLE_CHAIN_STATUSES
        rank = GRADE_RANK.get(status, {"unresolved": 0, "disproven": -1, "contradicted": -1}.get(status))
        if rank is None:
            continue
        stored_role = group_key(row.get("biological_legal_household", ""))
        if kind in {"spouse-of", "spouse"}:
            kind = "spouse-of"
            a, b = sorted((a, b))
            role = ""
        elif kind == "parent-of":
            role = stored_role
            if established and role == "biological":
                parents.setdefault(b, {}).setdefault(a, rid)
            if established and (other := seen.get((kind, b, a, role, True))):
                warnings.append(f"{rid} and {other}: each person is the other's parent. Check the direction.")
        else:
            continue
        other = seen.get((kind, a, b, role, not established)) if established or rank < 0 else None
        earlier, grade = first.setdefault((kind, a, b, stored_role), (rid, rank))
        if other or grade != rank:
            other = other or earlier
            warnings.append(f"{rid} and {other}: conflicting grades for the same {kind} relationship. Review both rows.")
        if established or rank < 0:
            seen.setdefault((kind, a, b, role, established), rid)
    for child, by_parent in parents.items():
        if len(by_parent) > 2:
            warnings.append(f"{', '.join(by_parent.values())}: {child} has {len(by_parent)} established biological parents "
                            f"({', '.join(by_parent)}). Review the identities, the roles and the grades.")
    return warnings


def case_path(base: Path, text: str) -> Path:
    """Locate a register path in the case folder, also one written on Windows."""
    path = base / text
    if "\\" in text and not path.exists():
        path = base / text.replace("\\", "/")
    return path


def file_warnings(artifact_by_id: dict[str, dict[str, str]], case_dir: Path) -> list[str]:
    """Compare stored hashes with files inside the case. Ignore addresses and outside paths."""
    warnings = []
    base = case_dir.resolve()
    digests: dict[Path, str] = {}

    def problem(source: str, expected: str) -> str | None:
        """Return "" for a matching file and None when the text names no case file."""
        if "://" in source or group_key(source) in PLACEHOLDERS:
            return None
        try:
            path = case_path(base, source).resolve()
            if not path.is_file() and "#" in source:
                path = case_path(base, source.partition("#")[0]).resolve()
            if not path.is_relative_to(base) or path.is_dir():
                return None
            if not path.is_file():
                # Free text such as "album, box 2" is no path. Report only names under a real case folder.
                if ";" not in source and path.parent != base and (base / path.relative_to(base).parts[0]).is_dir():
                    return f"{source} not found in the case folder. Check the path or restore the file."
                return None
            if path not in digests:
                digest = hashlib.sha256()
                with path.open("rb") as handle:
                    while chunk := handle.read(1 << 20):
                        digest.update(chunk)
                digests[path] = digest.hexdigest()
        except PermissionError:
            return f"cannot read {source}. Check file access."
        except (OSError, ValueError, RuntimeError):
            return None
        if digests[path] != expected:
            return f"{source} differs from its stored SHA-256. Check whether the file changed or the hash belongs to another copy."
        return ""

    for aid, row in artifact_by_id.items():
        expected = row.get("sha256", "").lower()
        if not SHA256_RE.fullmatch(expected):
            continue
        sources = [row.get("source_url_or_path", "")]
        # An import hashes its snapshot. The user can replace that hash with the hash of a scan.
        if snapshot := SNAPSHOT_RE.search(row.get("access_notes", "")):
            sources.insert(0 if is_lead(row) else 1, snapshot[1].strip())
        found = []
        for source in sources:
            result = problem(source, expected)
            if result == "":
                break
            found.append(result)
        else:
            if text := next(filter(None, found), None):
                warnings.append(f"{aid}: {text}")
    return warnings


def names_other_file(artifact: dict[str, str], region: dict[str, str], scan_hash: str, case_dir: Path) -> bool:
    """Say whether the artifact's sha256 rules out the cropped scan. Pages of a larger file have their own hash."""
    recorded = artifact.get("sha256", "").lower()
    if not SHA256_RE.fullmatch(recorded) or recorded == scan_hash or MULTIPAGE_RE.search(artifact.get("source_url_or_path", "")):
        return False
    notes = " ".join((region.get("notes", ""), artifact.get("access_notes", ""), artifact.get("reliability_notes", "")))
    if EXPORTED_RE.search(notes) or re.split(r"[/\\]", region.get("image_path", ""))[-1] in notes:
        return False
    snapshot = SNAPSHOT_RE.search(artifact.get("access_notes", ""))
    try:
        return not snapshot or hashlib.sha256(case_path(case_dir, snapshot[1].strip()).read_bytes()).hexdigest() != recorded
    except (OSError, ValueError):
        return True


def audit_regions(
    rows: list[dict[str, str]], case_dir: Path,
    artifact_by_id: dict[str, dict[str, str]], claim_by_id: dict[str, dict[str, str]],
) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    for row in rows:
        rid = row.get("region_id") or "<no ID>"
        aid = row.get("artifact_id", "")
        if aid not in artifact_by_id:
            errors.append(f"{rid}: unknown artifact_id {aid or '(blank)'}")
        for cid in split_ids(row.get("claim_ids", "")):
            claim = claim_by_id.get(cid)
            if claim is None:
                errors.append(f"{rid}: unknown claim_id {cid}")
            elif aid not in split_ids(claim.get("artifact_ids", "")) + split_ids(claim.get("contradicting_artifact_ids", "")):
                warnings.append(f"{rid}: {cid} does not cite {aid or 'an artifact'}. Check the link.")
        box = None
        try:
            box = parse_region_box(row.get("box", ""))
        except ValueError as exc:
            errors.append(f"{rid}: {exc}")
        rotation = row.get("rotation", "")
        if rotation not in ROTATIONS:
            errors.append(f"{rid}: rotation must be 0, 90, -90 or 180")
        image = row.get("image_path", "")
        scan = case_path(case_dir, image)
        if not image:
            warnings.append(f"{rid}: image_path is blank. Enter the path of the scan from the case folder")
        elif not scan.is_file():
            warnings.append(f"{rid}: image_path does not point to a local scan: {image}. Folder searched: {scan.parent}")
        if group_key(row.get("locator", "")) in PLACEHOLDERS:
            warnings.append(f"{rid}: missing locator (page, folio or entry)")
        if (row.get("reading") or row.get("translation")) and group_key(row.get("reader", "")) in PLACEHOLDERS:
            warnings.append(f"{rid}: name the reader")
        if row.get("translation") and not row.get("reading"):
            warnings.append(f"{rid}: translation without a reading in the original language")
        sidecar = case_dir / "crops" / f"{rid}.json"
        if box and sidecar.is_file():
            try:
                saved = json.loads(sidecar.read_text(encoding="utf-8"))
                current = (saved["artifact_id"], saved["image_path"], saved["box"], saved["rotation"], saved["locator"])
                scan_hash = saved["image_sha256"]
            except (OSError, ValueError, KeyError, TypeError):
                warnings.append(f"{rid}: cannot read crops/{rid}.json")
            else:
                if current != (aid, image, list(box), int(rotation or 0) if rotation in ROTATIONS else None, row.get("locator", "")):
                    warnings.append(f"{rid}: the saved crop differs from the register. Make a new crop.")
                elif scan.is_file() and hashlib.sha256(scan.read_bytes()).hexdigest() != scan_hash:
                    warnings.append(f"{rid}: the scan changed after you made the crop. Check it and make a new crop.")
                elif names_other_file(artifact_by_id.get(aid, {}), row, scan_hash, case_dir):
                    warnings.append(f"{rid}: the cropped scan does not match the sha256 of {aid}. Check that image_path is that artifact. "
                                    "If someone exported the page from it, say so in notes.")
    return errors, warnings


def audit_places(rows: list[dict[str, str]]) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    for row in rows:
        pid = row.get("place_id") or "<no ID>"
        precision = group_key(row.get("precision", ""))
        if precision not in PLACEHOLDERS | PLACE_PRECISIONS:
            warnings.append(f"{pid}: precision must be one of {', '.join(sorted(PLACE_PRECISIONS))}")
        latitude, longitude = row.get("latitude", ""), row.get("longitude", "")
        if not latitude and not longitude:
            continue
        try:
            valid = abs(float(latitude)) <= 90 and abs(float(longitude)) <= 180
        except ValueError:
            valid = False
        if not valid:
            errors.append(f"{pid}: give both latitude (-90 to 90) and longitude (-180 to 180) in decimal degrees")
        if precision in PLACEHOLDERS:
            warnings.append(f"{pid}: coordinates without precision")
        if group_key(row.get("source", "")) in PLACEHOLDERS:
            warnings.append(f"{pid}: coordinates without a source")
    return errors, warnings


def julian_day_repeated(calendar: str, written: str, date_sorted: str) -> str:
    """Return the Gregorian date if date_sorted repeats the day of a Julian date, or an empty text."""
    calendar = group_key(calendar)
    if len(date_sorted) != 10 or not JULIAN_RE.match(calendar) or re.search("greg|григ|new style", calendar):
        return ""
    year, month, day = map(int, date_sorted.split("-"))
    numbers = sorted(int(n) for n in re.findall(r"\d{1,4}", written))
    # The shift never keeps the day of the month, so the month can be a word in any language.
    if not 1000 <= year < 9999 or numbers not in (sorted((year, day)), sorted((year, month, day))):
        return ""
    century = (year - (month <= 2)) // 100
    return (datetime(year, month, day) + timedelta(days=century - century // 4 - 2)).strftime("%Y-%m-%d")


def audit_events(
    rows: list[dict[str, str]], person_ids: set[str], place_ids: set[str],
    artifact_by_id: dict[str, dict[str, str]], claim_by_id: dict[str, dict[str, str]],
    relationships: Iterable[dict[str, str]] = (),
) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    vital: dict[str, dict[str, list[tuple[str, str]]]] = {}
    established: dict[tuple[str, str], list[tuple[str, str]]] = {}
    in_life: dict[tuple[str, str], str] = {}
    for row in rows:
        eid = row.get("event_id") or "<no ID>"
        people = split_ids(row.get("person_ids", ""))
        if not people:
            warnings.append(f"{eid}: no person_ids")
        errors.extend(f"{eid}: unknown person_id {pid}" for pid in people if pid not in person_ids)
        place = row.get("place_id", "")
        if place and place not in place_ids:
            errors.append(f"{eid}: unknown place_id {place}")
        date_sorted = row.get("date_sorted", "")
        if date_sorted:
            try:
                if not SORTED_DATE_RE.fullmatch(date_sorted):
                    raise ValueError
                datetime.strptime((date_sorted + "-01-01")[:10], "%Y-%m-%d")
            except ValueError:
                errors.append(f"{eid}: date_sorted must be a real date as YYYY, YYYY-MM or YYYY-MM-DD")
            else:
                if converted := julian_day_repeated(row.get("calendar", ""), row.get("date_as_written", ""), date_sorted):
                    warnings.append(f"{eid}: calendar is Julian, but date_sorted {date_sorted} repeats the day in date_as_written. "
                                    f"Put the Gregorian date in date_sorted, here {converted}.")
                kind = group_key(row.get("event_type", ""))
                # With several people, the row does not say who was born or died.
                if kind in {"birth", "death"} and len(set(people)) == 1 and (
                    row.get("status", "").casefold() not in {"disproven", "contradicted"}
                ):
                    vital.setdefault(people[0], {"birth": [], "death": []})[kind].append((date_sorted, eid))
                    if row.get("status", "").casefold() in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES:
                        established.setdefault((people[0], kind), []).append((date_sorted, eid))
                elif kind in LIFE_EVENTS and row.get("status", "").casefold() not in {"disproven", "contradicted"}:
                    in_life.update(((pid, eid), date_sorted) for pid in people)
            if not row.get("date_as_written"):
                warnings.append(f"{eid}: date_sorted without date_as_written")

        status_raw = row.get("status", "")
        status = status_raw.casefold()
        if not status:
            warnings.append(f"{eid}: blank status")
        elif status not in VALID_STATUSES:
            warnings.append(f"{eid}: unrecognized status {status_raw!r}")
        backing = split_ids(row.get("artifact_ids", ""))
        own_support = bool(backing)
        contrary: list[str] = []
        claim_grades: list[tuple[int, str]] = []
        errors.extend(f"{eid}: unknown artifact_id {aid}" for aid in backing if aid not in artifact_by_id)
        for cid in split_ids(row.get("claim_ids", "")):
            claim = claim_by_id.get(cid)
            if claim is None:
                errors.append(f"{eid}: unknown claim_id {cid}")
                continue
            backing.extend(split_ids(claim.get("artifact_ids", "")))
            contrary.extend(split_ids(claim.get("contradicting_artifact_ids", "")))
            claim_status = claim.get("status", "").casefold()
            if claim_status not in {"disproven", "contradicted"} and not any(name.startswith(f"{cid} (") for _, name in claim_grades):
                claim_grades.append((GRADE_RANK.get(claim_status, 0), f"{cid} ({claim.get('status') or 'blank status'})"))
            if status in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES and (
                claim.get("status", "").casefold() in {"disproven", "contradicted"}
            ):
                warnings.append(f"{eid}: review {cid} (disproven or contradicted)")
        if status in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES:
            if not backing:
                warnings.append(f"{eid}: status {status_raw!r} has no supporting artifacts")
            else:
                warnings.extend(support_warnings(eid, status, backing, contrary, artifact_by_id, row.get("notes", "")))
        ranks = [rank for rank, _ in claim_grades]
        weak = ""
        # Two Probable claims can prove an event together.
        if not own_support and ranks and max(ranks) < GRADE_RANK.get(status, 0) and ranks.count(2) < 2:
            weak = (f"rests only on {', '.join(name for _, name in claim_grades)}. "
                    "Review the grades or cite the event's own artifacts in artifact_ids.")
        if status in CORROBORATED_STATUSES and contrary:
            warnings.append(f"{eid}: status {status_raw!r} rests on a claim with contradicting artifacts; verify conflict resolution"
                            + (f". It {weak}" if weak else ""))
        elif weak:
            warnings.append(f"{eid}: status {status_raw!r} {weak}")
        if status in CORROBORATED_STATUSES and backing and len(artifact_groups(backing, artifact_by_id)) < 2:
            warnings.append(f"{eid}: status {status_raw!r} has fewer than 2 independent chains")
        if status in DIRECT_REQUIRED_STATUSES and backing and not has_direct_provenanced_record(backing, artifact_by_id):
            warnings.append(
                f"{eid}: status {status_raw!r} has no direct original record with provenance & locator"
                + unverified_note(backing, artifact_by_id)
            )
    for pid, dates in vital.items():
        for size in (4, 7, 10):  # Compare year, month or day only where both dates give it.
            birth = max((d for d in dates["birth"] if len(d[0]) >= size), key=lambda d: d[0][:size], default=None)
            death = min((d for d in dates["death"] if len(d[0]) >= size), key=lambda d: d[0][:size], default=None)
            if birth and death and death[0][:size] < birth[0][:size]:
                warnings.append(
                    f"{pid}: death event {death[1]} ({death[0]}) comes before birth event {birth[1]} ({birth[0]}). "
                    "Review the dates and whether both rows describe one person."
                )
                break
    for (pid, kind), dates in established.items():
        fullest = max(dates, key=lambda d: len(d[0]))
        # 1879 agrees with 1879-03.
        others = [d for d in dates if not fullest[0].startswith(d[0])]
        if others:
            named = ", ".join(f"{eid} ({date})" for date, eid in dates if (date, eid) == fullest or (date, eid) in others)
            warnings.append(f"{pid}: established {kind} events give different dates: {named}. "
                            "Review the dates, the calendar and whether the rows describe one person.")

    def recorded(pid: str, kind: str) -> list[tuple[str, str]]:
        return established.get((pid, kind)) or vital.get(pid, {}).get(kind, [])

    def births(pid: str) -> list[tuple[str, str]]:
        return recorded(pid, "birth")

    for (pid, eid), day in in_life.items():
        # Each recorded date must exclude the event, at the precision that both dates share.
        for kind, order, outside in (("birth", "before", lambda a, b: a < b), ("death", "after", lambda a, b: a > b)):
            dates = recorded(pid, kind)
            if dates and all(outside(day[:len(d)], d[:len(day)]) for d, _ in dates):
                warnings.append(f"{pid}: event {eid} ({day}) comes {order} {kind} event {dates[0][1]} ({dates[0][0]}). "
                                "Review the dates and whether one row describes a namesake.")
    compared: set[tuple[str, str]] = set()
    for row in relationships:
        parent, child = row.get("person_a_id", ""), row.get("person_b_id", "")
        if (label_key(row.get("relationship_type", "")) != "parent-of" or parent == child or (parent, child) in compared
                or group_key(row.get("biological_legal_household", "")) != "biological"
                or row.get("status", "").casefold() not in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES
                or not births(parent) or not births(child)):
            continue
        compared.add((parent, child))
        # Take the greatest age that the dates allow.
        first, last = min(births(parent)), max(births(child), key=lambda d: d[0] + "-12-31"[len(d[0]) - 4:])
        earliest, latest = first[0] + "-01-01"[len(first[0]) - 4:], last[0] + "-12-31"[len(last[0]) - 4:]
        if latest < f"{int(earliest[:4]) + MIN_PARENT_AGE:04d}{earliest[4:]}":
            fault = "was born after the child" if latest < earliest else f"was under {MIN_PARENT_AGE}"
            warnings.append(f"{row.get('relationship_id') or '<no ID>'}: birth events give {parent} as born {first[0]} ({first[1]}) and "
                            f"{child} as born {last[0]} ({last[1]}), so the parent {fault}. "
                            "Review the dates, the link and whether the parent is a namesake.")
    return errors, warnings


def _yaml_quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def init_case(
    case_dir: Path,
    research_question: str = "",
    subject_label: str = "",
) -> int:
    skill_root = Path(__file__).resolve().parent.parent
    resolved = case_dir.expanduser().resolve()
    try:
        resolved.relative_to(skill_root)
        print(
            f"Error: refusing to create a private case inside the skill repository ({skill_root}). "
            "Choose a folder outside the skill checkout.",
            file=sys.stderr,
        )
        return 2
    except ValueError:
        pass

    resolved.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    for filename, headers in REGISTER_SCHEMAS.items():
        target = resolved / filename
        if not target.exists():
            with target.open("w", encoding="utf-8", newline="") as handle:
                csv.writer(handle).writerow(headers)
            created.append(filename)
    for subdir in ("sources", "photos", "requests"):
        (resolved / subdir).mkdir(exist_ok=True)
    state_file = resolved / "research-state.md"
    if not state_file.exists():
        state_file.write_text(
            "# Research State\n\n"
            "## Verification Queue\n- [ ]\n\n"
            "## Known losses and gaps\n"
            "<!-- Place / office / denomination | record type and copy | dates | survival | online / index | "
            "pages read | source and locator / date checked | next route -->\n-\n\n"
            "## Blocked Routes\n-\n\n"
            "## Excluded Candidates\n-\n\n"
            "## Open Questions\n-\n\n"
            "## Resume Point\n<!-- Date and time zone | image log and unit | actual coverage | gaps | exact next step -->\n-\n",
            encoding="utf-8",
        )
        created.append("research-state.md")
    intake_file = resolved / "case-intake.yaml"
    if not intake_file.exists():
        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        intake_file.write_text(
            f"case_id: {_yaml_quote(resolved.name)}\n"
            f"created_at: {_yaml_quote(created_at)}\n"
            f"research_question: {_yaml_quote(research_question)}\n"
            f"subject_label: {_yaml_quote(subject_label)}\n"
            'requested_output_language: "auto"\n'
            "scope:\n"
            '  target_relationship: ""\n'
            '  time_range: ""\n'
            "  geographic_scope: []\n"
            "  prohibited_sources: []\n"
            "  paid_sources_allowed: false\n"
            "  third_party_upload_allowed: false\n"
            "  contact_with_people_or_archives_allowed: false\n"
            "privacy:\n"
            "  redact_living_people_in_shared_report: true\n"
            "  exclude_current_contacts_and_addresses: true\n"
            "  sensitive_topics: []\n"
            "known_constraints: []\n",
            encoding="utf-8",
        )
        created.append("case-intake.yaml")
    ignored = []
    if "case-intake.yaml" not in created:
        kept = intake_file.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        ignored = [field for field, value in (("research_question", research_question), ("subject_label", subject_label))
                   if value.strip() and not {f"{field}: {_yaml_quote(value)}", f"{field}: {value}", f"{field}: '{value}'"} & set(kept)]
    print(f"Initialized case directory: {resolved}")
    if created:
        print("Created: " + ", ".join(created))
    else:
        print("All register files already existed; nothing overwritten.")
    if ignored:
        print(f"case-intake.yaml was kept, so the {' and the '.join(f.replace('_', ' ') for f in ignored)} "
              f"{'were' if len(ignored) > 1 else 'was'} not saved. Edit {' and '.join(ignored)} in {intake_file}.")
    return 0


REPORT_MARKERS = ("[illegible]", "[tentative", "[неразборчиво]", "[предположительно")
HEADING_RE = re.compile(r"^#{2,6}\s")
ID_LIST = rf"[\w{DASHES}-]+(?:\s*[,;]\s*[\w{DASHES}-]+)*"
INLINE_STATUS_RE = re.compile(rf"\[\s*({ID_LIST})\s*:([^\[\]]*)\]")
MARKS = "[*_`]{0,3}"
MARKED_ID = rf"{MARKS}[\w{DASHES}-]+{MARKS}"
# (C-0001: Proven), [C-0001, Proven], [C-0001 — Proven], [**C-0001**: Proven] and [C-0001 Proven].
BRACKET_STATUS_RE = re.compile(
    rf"[\[(]\s*({MARKED_ID}(?:\s*[,;]\s*{MARKED_ID})*)(?:\s*([:,;{DASHES}-])\s*|\s+)({MARKS}[A-Za-z-]{{3,24}}{MARKS})\s*[\])]"
)
GPS_GRADE = rf"{MARKS}({'|'.join(sorted(GPS_STATUSES))}){MARKS}"
# C-0001 (Proven), also with a linked ID. An arrow, "to" or "now" shows a change of grade.
ID_GRADE_RE = re.compile(
    rf"(?<![\w{DASHES}-])([\w{DASHES}-]+)[*`]{{0,3}}(?:\]{{1,2}}(?:\([^()\s]{{0,300}}\))?{MARKS})?\s{{0,3}}"
    rf"\(\s*{GPS_GRADE}\s*\)(?!\s*(?:\?|→|->|,?\s?(?:to|now|obecnie|teraz|теперь|сейчас|ныне|тепер|зараз|jetzt|nun|maintenant|désormais)\b))", re.I
)
EARLIER_GRADE_RE = re.compile(
    r"\b(?:old|previous(?:ly)?|formerly|earlier|poprzedni\w*|wcześniej\w*|dawn(?:iej|y)|прежн\w*|раньше|ранее|попередн\w*|раніше"
    r"|früher\w*|vorher\w*|bisher\w*|ancien(?:ne)?(?:ment)?|précéd\w*)\b[^.;|]{0,20}$", re.I)
# The open end of a tag that an editor wrapped, after its bracket.
OPEN_TAG_RE = re.compile(rf"\s*{MARKED_ID}(?:\s*[,;]\s*{MARKED_ID})*\s*[:,;]?")
ID_WORD_RE = re.compile(rf"[\w{DASHES}-]+")
# "Event and status" in the template. These other columns hold no grade of a claim.
OTHER_STATUS_RE = re.compile(
    r"\b(?:living|life|marital|family|civil|legal|social|search|result|request|access|privacy|scan|image|index|review|research|before|until)\b")
# A grade that stands apart in such a cell: "born, Proven (C-0001)". "A possible address" is no grade.
EVENT_GRADE_RE = re.compile(
    rf"(?:^|[,;:.(\[{DASHES}]|\s-|<br\s*/?>|(?<=\s)(?=[*_`]{{0,3}}(?-i:[A-Z])))\s*{GPS_GRADE}\s*"
    rf"(?=$|[,;.()\[\]{DASHES}]|<br|[*_`]{{0,3}}[^\W\d_]{{1,4}}-\d)", re.I)
GPS_WORD_RE = re.compile(rf"(?<![\w-])(?:{'|'.join(sorted(GPS_STATUSES))})(?![\w-])", re.I)
DENIED_RE = re.compile(r"\b(?:not|never|no longer|nie|не|nicht)(?:\s+[^\W\d_]+){0,2}[\s*_`]*$", re.I)
HEADING_GRADE_RE = re.compile(
    rf"(?:(?:(?<=\s)-|[{DASHES}]|(?<=\d){MARKS}:)\s*{GPS_GRADE}|[\[(]\s*{GPS_GRADE}\s*[\])])$", re.I
)
OLD_GRADE_RE = re.compile(r"\b(?:old|previous|prior|former|earlier|initial|candidate)\s+(?:status|grade)\b", re.I)
STATUS_LABEL = r"(?:(?:current|new|final|evidence|gps|claim|relationship|proof)[ _]+)?(?:status|grade)"
SECTION_STATUS_RE = re.compile(rf"{MARKS}({STATUS_LABEL}){MARKS}\s*:{MARKS}\s*(.*)", re.I)
LIST_MARK_RE = re.compile(r"(?:[-*+]\s+|>\s*)+")
# An archive can number a fond like a register ID: "fond R-9401, op. 1" or "R-9401/1/57".
FOND_BEFORE_RE = re.compile(
    r"\b(?:fonds?|fonda|fondu|bestand|zesp[oó][lł]\w{0,2}|фонд\w{0,3})[\s*_`.:№]*(?:n[or]\.?\s*)?$", re.I)
FOND_AFTER_RE = re.compile(
    r"[*_`]{0,3}\s{0,3}(?:[,;.]?\s{0,3}(?:(?:op|inv|оп)\.|opis|опись|опис)\s{0,3}\d|/\s?\d{1,5}\s?/\s?\d)", re.I)
# Films and shelfmarks can look like a search ID: "microfilm S-1234".
CALL_NUMBER_BEFORE_RE = re.compile(
    r"(?:\b(?:reels?|rolls?|films?|microfilms?|shelfmark|call n(?:o|umber)|signatur\w{0,3}|sygn\w{0,6}|rolk\w{1,3}|mikrofilm\w{0,3}|cote)"
    r"|микрофильм\w{0,3}|мікрофільм\w{0,3}|пл[её]нк\w{1,3}|плівк\w{1,3}|шифр\w{0,3}|сигнатур\w{0,3})[\s*_`.:№]*(?:n[or]\.?\s*)?$", re.I)
WEB_ADDRESS_RE = re.compile(r"https?://(?:\([^\s()<>]*\)|[^\s()<>\[\]|\"`])+", re.I)
GRADE_RE = re.compile(r"(\*{1,3}|_{1,3}|`?)([\w-]+)\1")
# A grade at the start of a table cell. A doubt or a second choice leaves it open.
CELL_GRADE_RE = re.compile(r"([\w-]+)(?![\w-])(?![\w`*-]*\s*(?:\(?\?|/|→|->|(?:or|to)\b))")
ID_SEPARATOR_RE = re.compile(r"\s*(?:[,;/&\s]|<br\s*/?>|\band\b)\s*", re.I)
KINSHIP_RE = re.compile(r"(?<![\w-])(parent|child|spouse)[\s_-]+of(?![\w-])", re.I)
REPORT_PROMPT_RE = re.compile(
    r"\[(?:Subject / Research Question|parent-of / spouse-of|Artifact ID or short citation, if available|"
    r"(?:Answer the family’s question|Say what you could verify|Explain any doubts|Name the next record|"
    r"Describe jurisdictions by event year|List each `independence_group`|List the relationship IDs|"
    r"Compare the accounts and plausible causes|Rank checks by value|Describe privacy cuts)"
    r"[^\[\]]*\.)\](?![\[(])"
)
STATUS_PROMPT_RE = re.compile(r"(?:^\*\*Status:\*\*\s*`?|^\*\*.+\*\*\s+)\[Status\]`?$")


def _id_prefix(value: str) -> str:
    return value.rstrip("0123456789")


def _id_key(value: str) -> str:
    return value.translate(DASH_FOLD).casefold().translate(LOOKALIKE_FOLD)


def _cell_ids(cell: str, statuses: dict[str, str], resolve: Callable[[str], str]) -> list[str]:
    """Return the graded IDs of a table cell that holds only IDs, plain or linked. `resolve` reads odd spellings."""
    if cell in statuses:
        return [cell]

    def wikilink(match: re.Match[str]) -> str:
        target, _, alias = match[1].replace("\\|", "|").partition("|")
        target = re.split("[#/]", target)[-1].strip()
        return target if target in statuses else alias

    cell = re.sub(r"\[\[([^\[\]]*)\]\]", wikilink, cell)
    cell = re.sub(r"\[([^\[\]]*)\]\([^()]*\)", r"\1", cell)
    items = [item.strip("`*_") for item in ID_SEPARATOR_RE.split(re.sub(r"\s\([^()]*\)$", "", cell))]
    if not all(re.fullmatch(rf"[\w{DASHES}-]*\d", item) for item in items if item):
        return []
    return list(dict.fromkeys(filter(None, map(resolve, items))))


def _kinship(a: str, kind: str, b: str) -> tuple[str, str, str] | None:
    """Order both people so that two spellings of one relationship compare equal."""
    kind = label_key(kind)
    if kind == "child-of":
        return b, "parent-of", a
    if kind in {"spouse-of", "spouse"}:
        return min(a, b), "spouse-of", max(a, b)
    return (a, kind, b) if kind == "parent-of" else None


def _heading_mismatch(heading: str, relationships: dict[str, dict[str, str]], people: set[str]) -> str:
    """Compare a heading such as "R-0001: P-0001 parent-of P-0002" with its register row."""
    words = {m[0]: m for m in reversed(list(re.finditer(r"[\w-]+", heading)))}  # Keep the first of each.
    rids = [word for word in words if word in relationships]
    pair = sorted((m for word, m in words.items() if word in people), key=lambda m: m.start())
    if len(rids) != 1 or len(pair) != 2:
        return ""
    rid, a, b = rids[0], pair[0][0], pair[1][0]
    kinds = list(KINSHIP_RE.finditer(heading, pair[0].end(), pair[1].start()))
    denied = re.search(r"\b(?:not|never)\b|n['’]t\b", heading[pair[0].end():pair[1].start()], re.I)
    if len(kinds) != 1 or denied or heading.rstrip("#*_ ").endswith("?"):
        return ""
    row = relationships[rid]
    stored = row.get("person_a_id", ""), row.get("relationship_type", ""), row.get("person_b_id", "")
    expected, kind = _kinship(*stored), f"{kinds[0][1]}-of".lower()
    if not expected or not stored[0] or not stored[2] or _kinship(a, kind, b) == expected:
        return ""
    return f"{rid} is {f'{a} {kind} {b}'!r} in report, but {' '.join(stored)!r} in register"


def audit_markdown_report(
    text: str,
    known_ids: dict[str, set[str]],
    statuses: dict[str, str],
    warnings: list[str] | None = None,
    relationships: dict[str, dict[str, str]] | None = None,
    people: set[str] | None = None,
    locate_missing: bool = False,
    search_prefix: str = "",
) -> tuple[list[str], dict[str, int]]:
    """Find unfinished template prompts and verify IDs and statuses against registers.

    Append odd ID spellings to `warnings` when the caller supplies a list.
    Compare kinship headings when the caller supplies `relationships` and `people`.
    Give the first line of each unknown ID when `locate_missing` is set.
    Skip film numbers and shelfmarks that begin like `search_prefix`.
    """
    report_errors: list[str] = []
    prefixes = sorted(filter(None, known_ids))  # Bare numbers can also be years or page numbers.
    if prefixes:
        alternatives = "|".join(map(re.escape, prefixes))
        missing: dict[str, dict[str, int]] = {}
        plain, counted, line_no = WEB_ADDRESS_RE.sub(" ", text), 0, 1
        for match in re.finditer(rf"(?<![\w-])({alternatives})\d+(?!\w)", plain):
            if match[0] in known_ids[match[1]] or match[0] in missing.get(match[1], ()):
                continue
            if FOND_BEFORE_RE.search(plain[max(0, match.start() - 40):match.start()]) or FOND_AFTER_RE.match(plain, match.end()):
                continue
            if match[1] == search_prefix and (CALL_NUMBER_BEFORE_RE.search(plain[max(0, match.start() - 40):match.start()])
                                              or re.match(r"[-/.]\d", plain[match.end():match.end() + 2])):
                continue
            line_no += plain.count("\n", counted, match.start())
            counted = match.start()
            missing.setdefault(match[1], {})[match[0]] = line_no
        for prefix in sorted(missing):
            for cited in sorted(missing[prefix]):
                place = f"final-report.md:{missing[prefix][cited]}" if locate_missing else "final-report.md"
                report_errors.append(f"{place}: cites {cited}, which does not exist in registers")

    valid_lower = VALID_STATUSES - {""}
    by_key: dict[str, list[str]] = {}
    odd_ids: set[str] = set()
    section_id = ""
    section_checked = False
    other_item = False
    table_columns = None
    old_columns: set[int] = set()
    in_table = False
    event_column: int | None = None

    def register_id(item: str) -> str:
        """Return the graded register ID that the report means, or an empty text."""
        if item in statuses:
            return item
        if not by_key:
            for known in statuses:
                by_key.setdefault(_id_key(known), []).append(known)
        candidates = by_key.get(_id_key(item), [])
        if len(candidates) != 1:
            return ""
        if warnings is not None and item not in odd_ids:
            warnings.append(
                f"final-report.md:{line_no}: {item} looks like {candidates[0]} with another dash, "
                "letter or case. Copy the register ID."
            )
        odd_ids.add(item)
        return candidates[0]

    def spelled_id(item: str) -> str:
        """Resolve a word outside a tag. Without a digit it can be an ordinary word."""
        return item if item in statuses else register_id(item) if re.search(r"\d", item) else ""

    def ids_in(part: str) -> list[str]:
        """Return the graded IDs in running text, also those with a typographic dash."""
        found: list[str] = []
        for match in ID_WORD_RE.finditer(part):
            fond = match[0] not in statuses and FOND_BEFORE_RE.search(part[max(0, match.start() - 40):match.start()])
            if item := "" if fond else spelled_id(match[0]):
                found.append(item)
            else:
                found.extend(word for word in re.findall(r"[\w-]+", match[0]) if word in statuses)
        return found

    def compare(item: str, shown: str) -> None:
        if shown.casefold() != statuses[item].casefold():
            message = (
                f"final-report.md:{line_no}: {item} is {shown or '(blank)'!r} in report, "
                f"but {statuses[item] or '(blank)'!r} in register"
            )
            if message not in report_errors[line_start:]:  # Two patterns can read one grade.
                report_errors.append(message)

    lines = text.splitlines()
    for line_no, line in enumerate(lines, start=1):
        stripped = line.strip()
        line_start = len(report_errors)
        if "|" not in stripped or HEADING_RE.match(stripped):
            table_columns = event_column = None
            old_columns = set()
            in_table = False
        for prompt in REPORT_PROMPT_RE.findall(stripped):
            report_errors.append(f"final-report.md:{line_no}: unfilled template prompt {prompt}")
        if STATUS_PROMPT_RE.match(stripped):
            report_errors.append(f"final-report.md:{line_no}: unfilled template prompt [Status]")
        if stripped.startswith("<!-- Remove unused sections. Mark unknowns."):
            report_errors.append(f"final-report.md:{line_no}: remove the template instructions")
        wrapped = ""
        opening = max(stripped.rfind("["), stripped.rfind("("))
        if opening >= 0 and line_no < len(lines) and "|" not in stripped and not HEADING_RE.match(stripped) and (
                OPEN_TAG_RE.fullmatch(stripped, opening + 1)):
            following = re.sub(r"^(?:>\s*)+", "", lines[line_no].strip())
            if following and not following.startswith("|") and not HEADING_RE.match(following):
                wrapped = f"{stripped[opening:]} {following}"
        for marker in filter(None, (*INLINE_STATUS_RE.finditer(stripped), INLINE_STATUS_RE.match(wrapped))):
            items, raw = re.split(r"\s*[,;]\s*", marker[1]), marker[2]
            grade = GRADE_RE.fullmatch(raw.strip())
            status = grade.group(2) if grade else ""
            if status.casefold() not in valid_lower:
                # Several IDs before a colon can also introduce a remark.
                if len(items) > 1 or not (item := register_id(items[0])):
                    continue
                if marker.string.startswith("(", marker.end()) and len(raw.split()) > 1:
                    continue
                report_errors.append(f"final-report.md:{line_no}: {item} has an unrecognized inline status")
                continue
            for item in dict.fromkeys(filter(None, map(register_id, items))):
                compare(item, status)
        for marker in filter(None, (*BRACKET_STATUS_RE.finditer(stripped), BRACKET_STATUS_RE.match(wrapped))):
            status = marker[3].strip("*_`")
            # After a comma or dash, "corroborated" can describe the evidence.
            if status.casefold() in (valid_lower if marker[2] == ":" else GPS_STATUSES):
                items = [item.strip("*_`") for item in re.split(r"\s*[,;]\s*", marker[1])]
                for item in dict.fromkeys(filter(None, map(register_id, items))):
                    compare(item, status)
        for marker in ID_GRADE_RE.finditer(stripped):
            if (item := register_id(marker[1].strip("_"))) and not EARLIER_GRADE_RE.search(stripped[max(0, marker.start() - 40):marker.start()]):
                compare(item, marker[2])
        if HEADING_RE.match(stripped):
            heading_ids = ids_in(stripped)
            section_id = heading_ids[0] if heading_ids else ""
            section_checked = other_item = False
            grade = HEADING_GRADE_RE.search(stripped.rstrip("#*_` "))
            if grade and len(set(heading_ids)) == 1 and not OLD_GRADE_RE.search(stripped):
                compare(section_id, grade[1] or grade[2])
            if relationships and people and (mismatch := _heading_mismatch(stripped, relationships, people)):
                report_errors.append(f"final-report.md:{line_no}: {mismatch}")
            continue
        if "|" in stripped:
            cells = [c.strip().strip("`*_ ") for c in re.split(r"(?<!\\)\|", stripped.removeprefix("|").removesuffix("|"))]
            labels = [c.casefold().replace("_", " ") for c in cells]
            ids = [i for i, label in enumerate(labels) if label in {"id", "claim id", "relationship id"}]
            if len(ids) == 1:
                graded = sorted((label not in {"status", "current status"}, i) for i, label in enumerate(labels)
                                if re.fullmatch(STATUS_LABEL, label))
                old = {i for i, label in enumerate(labels) if OLD_GRADE_RE.fullmatch(label)}
                if "status" in labels:
                    table_columns = ids[0], labels.index("status"), True
                elif graded:
                    table_columns = ids[0], graded[0][1], False
                if graded or old:
                    old_columns = old
                    continue
            if not in_table and not table_columns:
                event_column = next((i for i, label in enumerate(labels) if re.search(r"\bstatus\b|\bстатус\b", label) and not (
                    re.fullmatch(STATUS_LABEL, label) or OLD_GRADE_RE.search(label) or OTHER_STATUS_RE.search(label))), None)
            in_table = True
            if table_columns:
                id_col, status_col, exact = table_columns
                actual = cells[status_col] if status_col < len(cells) else ""
                row_ids = _cell_ids(cells[id_col], statuses, spelled_id) if id_col < len(cells) else []
                grade = CELL_GRADE_RE.match(actual)
                shown = grade[1].strip("_-") if grade else ""
            # A looser header can stand over other words. Compare only its grades.
            if table_columns and (exact or shown.casefold() in valid_lower):
                # A list such as "Probable, Unresolved" gives each claim a grade. A remark such as "was Probable" does not.
                words = {w.casefold() for w in re.findall(r"[\w-]+", re.sub(r"\([^()]*\)|<br\s*/?>", " ", actual, flags=re.I)) if w not in statuses}
                listed = words if len(row_ids) > 1 and words <= {*valid_lower, "both", "all", "each", "and"} else set()
                for row_id in row_ids:
                    expected = statuses[row_id].casefold()
                    if actual.casefold() == expected or (expected and expected in listed):
                        continue
                    if not actual or shown.casefold() in valid_lower:
                        compare(row_id, shown)
                    else:
                        report_errors.append(
                            f"final-report.md:{line_no}: {row_id} has an unrecognized table status, "
                            f"but {statuses[row_id] or '(blank)'!r} in register"
                        )
                continue
            if event_column is not None and event_column < len(cells):
                cell = cells[event_column]
                grade = EVENT_GRADE_RE.search(cell)
                if grade and len(GPS_WORD_RE.findall(cell)) == 1 and len(row_ids := set(ids_in(stripped))) == 1:
                    before = cell[:grade.start(1)]
                    remark = grade[1].islower() and re.match(r"[*_`]*\s*[,;.]", cell[grade.end(1):])  # "possible, see C-0001"
                    if not remark and not DENIED_RE.search(before) and not EARLIER_GRADE_RE.search(before[-40:]):
                        compare(row_ids.pop(), grade[1])
            if stripped.startswith("|"):
                row_statuses = [c for i, c in enumerate(cells) if i and i not in old_columns and c.casefold() in valid_lower]
                row_ids = _cell_ids(cells[0], statuses, spelled_id) if row_statuses else []
                if row_ids and row_ids != [spelled_id(cells[0])] and any(c in statuses for c in cells[1:]):
                    continue  # The grade can belong to the item in the other cell.
                for row_id in row_ids:
                    if statuses[row_id].casefold() not in {s.casefold() for s in row_statuses}:
                        compare(row_id, row_statuses[0])
                continue
        if not section_id:
            continue
        m = re.match(r"^(?:\*\*([^*]+):\*\*|((?:current )?status):)\s*(.*)$", stripped, re.I)
        if m:
            label = (m[1] or m[2]).strip().casefold()
            current = label in {"status", "current status"}
            if re.match(r"^(old|previous|prior|former|initial|original)\b", label):
                continue
            if section_checked and not current:
                continue
            if INLINE_STATUS_RE.match(m[3]) or STATUS_PROMPT_RE.match(stripped):
                continue
            grade = re.match(r"[`*_]*([\w-]+)[`*_]*\s*(\??)", m[3])
            value = grade[1].strip("_") if grade else ""
            if not grade or grade[2] or value.casefold() not in valid_lower:
                if current:
                    report_errors.append(f"final-report.md:{line_no}: {section_id} has an unrecognized section status")
                continue
            section_checked = True
            expected = statuses[section_id]
            if value.casefold() != expected.casefold():
                report_errors.append(
                    f"final-report.md:{line_no}: {section_id} is {value!r} in report, "
                    f"but {expected or '(blank)'!r} in register"
                )
            continue
        mark = LIST_MARK_RE.match(stripped)
        entry = stripped[mark.end():] if mark else stripped
        if mark:
            if line[:1].isspace():
                continue  # A nested line can grade the item above it.
            first = re.match(r"[*_`\[(]*([\w-]+)", entry)
            if first and (named := first[1].strip("_")) in statuses:
                other_item = named != section_id
        if (m := SECTION_STATUS_RE.match(entry)) and not (mark and other_item):
            current = m[1].casefold() in {"status", "current status"}
            grade = CELL_GRADE_RE.match(m[2].lstrip("*_` "))
            value = grade[1].strip("_-") if grade else ""
            if value.casefold() in valid_lower and (current or not section_checked):
                section_checked = True
                compare(section_id, value)

    markers = {m.strip("[]"): text.count(m) for m in REPORT_MARKERS if text.count(m)}
    return report_errors, markers


class ReportText(HTMLParser):
    """Rewrite an HTML report as Markdown lines for audit_markdown_report, with their source lines."""
    HIDDEN = {"script", "style", "title", "template"}
    HEADINGS = {f"h{n}" for n in range(2, 7)}
    BLOCKS = HEADINGS | set(
        "address article aside blockquote body caption dd details div dl dt figcaption figure footer form h1 header hr "
        "li main nav ol p pre section summary table tbody tfoot thead ul".split())
    GRADE_CLASSES = {"tag", "person-status"}  # assets/report.template.html marks each grade with one of them.

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []
        self.numbers: list[int] = []
        self.parts: list[str] = []
        self.number = 0
        self.prefix = ""
        self.hidden = 0
        self.grade_tag = ""
        self.nested = 0
        self.row: list[str] | None = None
        self.in_cell = False
        self.span = 1, 1
        self.carried: dict[int, tuple[int, str]] = {}  # Column: rows left and text of a cell with rowspan.

    def take(self) -> str:
        text = " ".join("".join(self.parts).split())
        self.parts = []
        # A grade right after an ID reads as "C-0001 (Proven)". Elsewhere it stays a plain word.
        text = re.sub(r"([\[(][^\[\]()\x01]*)\x01([^\x01\x02]*)\x02", r"\1\2", text)
        text = re.sub(r"(?<=\w)\s?[:\u2013\u2014-]?\s?\x01([^\x01\x02]*)\x02", r" (\1)", text)
        return re.sub("[\x01\x02]", "", text).strip()

    def add(self, text: str) -> None:
        self.lines.append(text)
        self.numbers.append(self.number or self.getpos()[0])
        self.number = 0

    def flush(self) -> None:
        if text := self.take():
            self.add(self.prefix + text)
        self.prefix = ""

    def carry(self) -> None:
        while self.row is not None and (cell := self.carried.pop(len(self.row), None)):
            left, text = cell
            if left > 1:
                self.carried[len(self.row)] = left - 1, text
            self.row.append(text)

    def end_cell(self) -> None:
        if not self.in_cell:
            return
        self.in_cell = False
        text, (columns, rows) = self.take().replace("|", "\\|"), self.span
        # Leave tags out of a copy, so that the check reads each of them once.
        copy = re.sub(r"\([^()]*\)|\[[^\[\]]*\]", "", text).strip()
        for offset in range(columns):
            if rows > 1:
                self.carried[len(self.row)] = rows - 1, copy
            self.row.append(copy if offset else text)

    def end_row(self) -> None:
        self.end_cell()
        if self.row is not None:
            self.carry()
            self.add(f"| {' | '.join(self.row)} |")
            self.row = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag in self.HIDDEN:
            self.hidden += 1
        elif tag == "table":
            self.end_row()
            self.flush()
            self.carried = {}
            self.add("")
        elif tag == "tr":
            self.end_row()
            self.flush()
            self.row = []
        elif tag in {"td", "th"}:
            self.end_cell()
            if self.row is None:
                self.flush()
                self.row = []
            self.carry()
            self.in_cell = True
            self.span = tuple(
                min(int(value), 1000) if re.fullmatch("0{0,9}[1-9][0-9]{0,6}", value := (values.get(name) or "").strip()) else 1
                for name in ("colspan", "rowspan"))
        elif tag == "br" and self.in_cell:
            self.parts.append(" <br> ")
        elif tag == "br" or tag in self.BLOCKS:
            self.break_line()
            self.prefix = "## " if tag in self.HEADINGS else ""
        elif tag == self.grade_tag:
            self.nested += 1
        elif not self.grade_tag and self.GRADE_CLASSES & set((values.get("class") or "").split()):
            self.grade_tag = tag
            self.parts.append("\x01")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in self.HIDDEN:
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag in self.HIDDEN:
            self.hidden = max(0, self.hidden - 1)
        elif tag in {"td", "th"}:
            self.end_cell()
        elif tag in {"tr", "table"}:
            self.end_row()
            if tag == "table":
                self.carried = {}
                self.add("")
        elif tag in self.BLOCKS:
            self.break_line()
        elif tag == self.grade_tag and self.nested:
            self.nested -= 1
        elif tag == self.grade_tag:
            self.grade_tag = ""
            self.parts.append("\x02")
        elif tag == "a" and self.parts and self.parts[-1].rstrip().endswith("]"):
            self.parts.append("(#)")  # As in Markdown, linked words in brackets can be a remark.

    def break_line(self) -> None:
        if self.in_cell:
            self.parts.append(" ")
        else:
            self.flush()

    def handle_data(self, data: str) -> None:
        if self.hidden or (self.row is not None and not self.in_cell):
            return
        if not self.number and data.strip():
            self.number = self.getpos()[0] + data[:len(data) - len(data.lstrip())].count("\n")
        self.parts.append(re.sub("[\x01\x02]", "", data))

    def finish(self) -> None:
        self.close()
        self.end_row()
        self.flush()


def named_ids(text: str, ids: Iterable[str]) -> set[str]:
    """Return the IDs that a report names, also with another dash, letter or case."""
    keys = {item: _id_key(item) for item in ids}
    folded = _id_key(WEB_ADDRESS_RE.sub(" ", text))
    prefixes = "|".join(map(re.escape, {_id_prefix(key) for key in keys.values() if _id_prefix(key) != key} - {""}))
    named = {word.strip("_") for word in re.findall(r"[\w-]+", folded)}
    if prefixes:
        named.update(re.findall(rf"(?<![^\W_])(?:{prefixes})\d+", folded))  # Also both ends of C-1–C-3.
    return {item for item, key in keys.items() if key in named}


# A label such as "Living Mill" already hides the name.
HIDDEN_NAME_WORDS = set(
    "living private redacted withheld anonymous unnamed unknown żyjąca żyjący живой живая живущий живущая живий жива "
    "lebend lebende lebender".split())


def _name_words(text: str) -> list[str]:
    """Split text into words and marks. A blank line or an address stands between two names."""
    text = re.sub(r"\n\s*\n|[\u2014\u2015]", " | ", WEB_ADDRESS_RE.sub(" | ", text))
    text = re.sub(r"[*`]|(?<!\w)_+|_+(?!\w)", "", text).translate(DASH_FOLD)
    return re.findall(r"[\w-]+|[^\w\s]", unicodedata.normalize("NFC", unicodedata.normalize("NFC", text).casefold()))


def named_labels(text: str, people: Iterable[dict[str, str]]) -> set[str]:
    """Return the IDs of the people whose full preferred_label, of two words or more, stands in the text."""
    labels: dict[str, dict[int, dict[tuple[str, ...], list[str]]]] = {}
    for person in people:
        words = tuple(_name_words(re.sub(r"\([^()]*\)\s*$", "", person.get("preferred_label", ""))))
        if (len(words) <= 40 and sum(any(c.isalpha() for c in word) for word in words) > 1
                and not HIDDEN_NAME_WORDS & set(words)):
            labels.setdefault(words[0], {}).setdefault(len(words), {}).setdefault(words, []).append(person["person_id"])
    found: set[str] = set()
    if labels:
        report = _name_words(text)
        for start, word in enumerate(report):
            for size, names in labels.get(word, {}).items():
                found.update(names.get(tuple(report[start:start + size]), ()))
    return found


def possibly_living(person: dict[str, str]) -> str:
    """Return the living status to review, or an empty text for the dead and for births over 110 years ago."""
    status = group_key(person.get("living_status", ""))
    if status == "deceased":
        return ""
    if status.startswith("living"):
        return "living"
    # "after 1801" sets no latest year.
    born = re.fullmatch(r"\W*(?:(?:c|ca|circa|about|abt|est|ok|około|ок|около|близько|um)\W+)?(\d{4}(?:\W+\d{1,4}){0,2})\W*",
                        person.get("birth_estimate", ""), re.I)
    years = list(map(int, re.findall(r"\d{4}", born[1]))) if born else []
    if born and (short := re.fullmatch(r"\d{4}\W+(\d{2})", born[1])):  # 1900-99 can be a range.
        years.append(years[0] // 100 * 100 + int(short[1]))
    if years and max(years) < datetime.now(timezone.utc).year - 110:
        return ""
    return "unknown" if status else "not recorded"


def audit_case(case_dir: Path) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    data: dict[str, list[dict[str, str]]] = {}

    for filename, required in REQUIRED_COLUMNS.items():
        path = case_dir / filename
        if not path.is_file():
            errors.append(f"Missing required register: {filename}")
            data[filename] = []
            continue
        rows, file_errors = read_csv(path, required)
        errors.extend(file_errors)
        data[filename] = rows

    persons = data["person-register.csv"]
    artifacts = data["artifact-register.csv"]
    claims = data["claims-register.csv"]
    relationships = data["relationship-register.csv"]

    for rows, field, label in [
        (persons, "person_id", "person"),
        (artifacts, "artifact_id", "artifact"),
        (claims, "claim_id", "claim"),
        (relationships, "relationship_id", "relationship"),
    ]:
        dups = duplicate_ids(rows, field)
        if dups:
            errors.append(f"Duplicate {label} IDs: {', '.join(dups)}")
        for row in rows:
            if not row.get(field, ""):
                warnings.append(f"{field}: blank ID at CSV line {row.number}")

    person_ids = {r["person_id"] for r in persons if r.get("person_id")}
    artifact_by_id = {r["artifact_id"]: r for r in artifacts if r.get("artifact_id")}
    claim_by_id = {r["claim_id"]: r for r in claims if r.get("claim_id")}
    ambiguous = {r["relationship_id"] for r in relationships if r.get("relationship_id") in claim_by_id}
    for shared_id in sorted(ambiguous):
        errors.append(f"{shared_id}: claim_id and relationship_id must be distinct")

    for row in persons:
        for aid in split_ids(row.get("source_artifact_ids", "")):
            if aid not in artifact_by_id:
                errors.append(f"{row.get('person_id') or '<no ID>'}: unknown source_artifact_ids entry {aid}")

    malformed_groups: dict[str, set[str]] = {}
    waiting: list[str] = []
    cited: dict[str, set[str]] = {}
    for aid, row in artifact_by_id.items():
        digest = row.get("sha256", "")
        if digest and not SHA256_RE.fullmatch(digest.lower()):
            warnings.append(f"{aid}: invalid SHA-256. Supply 64 hexadecimal digits or leave the field blank.")
        group = row.get("independence_group", "")
        if names_no_group(group):
            warnings.append(f"{aid}: missing independence_group")
            if is_lead(row) and label_key(row.get("status", "")) in {"", "lead-only"}:
                waiting.append(aid)
        elif ";" in group or "," in group:
            malformed_groups[aid] = {source_group_key(p) for p in split_ids(group)}
            errors.append(
                f"{aid}: independence_group must hold a single token; split composite sources into separate artifacts"
            )
        for pid in split_ids(row.get("person_ids", "")):
            if pid not in person_ids:
                errors.append(f"{aid}: unknown person_id {pid}")
        for cid in split_ids(row.get("related_claim_ids", "")):
            if cid not in claim_by_id:
                errors.append(f"{aid}: unknown related_claim_id {cid}")
        # A lead can wait for a check before a claim cites it.
        for cid in () if is_lead(row) else dict.fromkeys(split_ids(row.get("related_claim_ids", ""))):
            if claim := claim_by_id.get(cid):
                if cid not in cited:
                    cited[cid] = {a for f in ("artifact_ids", "contradicting_artifact_ids") for a in split_ids(claim.get(f, ""))}
                if aid not in cited[cid]:
                    warnings.append(
                        f"{aid}: related_claim_ids names {cid}, but {cid} does not cite {aid}. "
                        "List it as supporting or contradicting, or remove the link."
                    )
    warnings.extend(file_warnings(artifact_by_id, case_dir))

    for cid, row in claim_by_id.items():
        status_raw = row.get("status", "")
        status = status_raw.casefold()
        if not status:
            warnings.append(f"{cid}: blank status")
        elif status not in VALID_STATUSES:
            warnings.append(f"{cid}: unrecognized status {status_raw!r}")
        conf = row.get("confidence", "").casefold()
        if conf not in VALID_CONFIDENCE:
            warnings.append(f"{cid}: confidence {row.get('confidence')!r} outside low/moderate/high")
        for pid in split_ids(row.get("subject_person_ids", "")):
            if pid not in person_ids:
                errors.append(f"{cid}: unknown subject_person_id {pid}")
        referenced = split_ids(row.get("artifact_ids", ""))
        contradictory = split_ids(row.get("contradicting_artifact_ids", ""))
        for aid in referenced + contradictory:
            if aid not in artifact_by_id:
                errors.append(f"{cid}: unknown artifact_id {aid}")

        groups = artifact_groups(referenced, artifact_by_id)
        warnings.extend(support_warnings(cid, status, referenced, contradictory, artifact_by_id, row.get("rationale", "")))
        for g in unbacked_declared_groups(
            row.get("supporting_independence_groups", ""), groups, referenced, malformed_groups
        ):
            errors.append(
                f"{cid}: declared independence_group {g!r} is not backed by any cited artifact_ids"
            )

        if status in CORROBORATED_STATUSES:
            if len(groups) < 2:
                warnings.append(
                    f"{cid}: status {status_raw!r} has fewer than 2 independent chains (found {len(groups)})"
                )
            if group_key(row.get("rationale", "")) in PLACEHOLDERS:
                warnings.append(f"{cid}: status {status_raw!r} missing rationale")
            if unnamed := unnamed_contrary(row.get("rationale", ""), contradictory):
                warnings.append(
                    f"{cid}: status {status_raw!r} lists contradicting_artifact_ids; verify conflict resolution in rationale. "
                    f"Name {', '.join(unnamed)} there and say why the claim still holds."
                )
        if status in SINGLE_CHAIN_STATUSES and not referenced:
            warnings.append(f"{cid}: status {status_raw!r} has no supporting artifact_ids")
        if (status in SINGLE_CHAIN_STATUSES and len(groups) > 1 and not contradictory
                and group_key(row.get("rationale", "")) in PLACEHOLDERS):
            warnings.append(
                f"{cid}: multiple independence_groups present under {status_raw!r}; explain why in rationale"
            )
        if status in DIRECT_REQUIRED_STATUSES and not has_direct_provenanced_record(referenced, artifact_by_id):
            warnings.append(
                f"{cid}: status {status_raw!r} has no direct original/image/official-extract record with provenance & locator"
                + unverified_note(referenced, artifact_by_id)
            )

    warnings.extend(relationship_warnings(relationships, person_ids))
    for row in relationships:
        rid = row.get("relationship_id") or "<no ID>"
        status_raw = row.get("status", "")
        status = status_raw.casefold()
        if not status:
            warnings.append(f"{rid}: blank status")
        elif status not in VALID_STATUSES:
            warnings.append(f"{rid}: unrecognized status {status_raw!r}")
        conf = row.get("confidence", "").casefold()
        if conf not in VALID_CONFIDENCE:
            warnings.append(f"{rid}: confidence {row.get('confidence')!r} outside low/moderate/high")
        for pfield in ("person_a_id", "person_b_id"):
            pid = row.get(pfield, "")
            if not pid:
                warnings.append(f"{rid}: missing {pfield}")
            elif pid not in person_ids:
                errors.append(f"{rid}: unknown {pfield} {pid}")
        if row.get("person_a_id") and row["person_a_id"] == row.get("person_b_id"):
            errors.append(f"{rid}: person_a_id and person_b_id both refer to {row['person_a_id']}")
        direct_support = split_ids(row.get("supporting_artifact_ids", ""))
        direct_contra = split_ids(row.get("contradicting_artifact_ids", ""))
        for aid in direct_support + direct_contra:
            if aid not in artifact_by_id:
                errors.append(f"{rid}: unknown artifact_id {aid}")

        backing_ids = list(direct_support)
        contra_ids = set(direct_contra)
        weak_claims: list[str] = []
        rests_on_weak = status in CORROBORATED_STATUSES and not direct_support
        for cid in dict.fromkeys(split_ids(row.get("claim_ids", ""))):
            claim = claim_by_id.get(cid)
            if claim is None:
                errors.append(f"{rid}: unknown claim_id {cid}")
                continue
            if (status in CORROBORATED_STATUSES or status in SINGLE_CHAIN_STATUSES) and (
                claim.get("status", "").casefold() in {"disproven", "contradicted"}
            ):
                warnings.append(f"{rid}: review whether {cid} (disproven or contradicted) supports or refutes this link")
            claim_status = claim.get("status", "").casefold()
            if claim_status in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES:
                rests_on_weak = False
            elif claim_status not in {"disproven", "contradicted"}:
                weak_claims.append(f"{cid} ({claim.get('status') or 'blank status'})")
            backing_ids.extend(split_ids(claim.get("artifact_ids", "")))
            contra_ids.update(split_ids(claim.get("contradicting_artifact_ids", "")))
        if rests_on_weak and weak_claims:
            warnings.append(
                f"{rid}: status {status_raw!r} rests only on {', '.join(weak_claims)}. "
                "Review the grades or cite direct artifacts in supporting_artifact_ids."
            )
        groups = artifact_groups(backing_ids, artifact_by_id)
        warnings.extend(support_warnings(rid, status, backing_ids, contra_ids, artifact_by_id, row.get("rationale", "")))
        if status in SINGLE_CHAIN_STATUSES and not backing_ids:
            warnings.append(f"{rid}: no supporting_artifact_ids or supporting artifacts from linked claims")
        if (status in SINGLE_CHAIN_STATUSES and len(groups) > 1 and not contra_ids
                and group_key(row.get("rationale", "")) in PLACEHOLDERS):
            warnings.append(
                f"{rid}: multiple independence_groups present under {status_raw!r}; explain why in rationale"
            )
        for g in unbacked_declared_groups(
            row.get("independence_groups", ""), groups, backing_ids, malformed_groups
        ):
            errors.append(
                f"{rid}: declared independence_group {g!r} is not backed by any supporting artifact"
            )
        if status in CORROBORATED_STATUSES:
            if len(groups) < 2:
                warnings.append(
                    f"{rid}: status {status_raw!r} has fewer than 2 independent chains (found {len(groups)})"
                )
            if group_key(row.get("rationale", "")) in PLACEHOLDERS:
                warnings.append(f"{rid}: status {status_raw!r} missing rationale")
            if contra_ids:
                warnings.append(
                    f"{rid}: status {status_raw!r} lists contradicting artifacts; verify conflict resolution"
                )
        if status in DIRECT_REQUIRED_STATUSES and not has_direct_provenanced_record(backing_ids, artifact_by_id):
            warnings.append(
                f"{rid}: status {status_raw!r} has no direct original/image/official-extract record with provenance & locator"
                + unverified_note(backing_ids, artifact_by_id)
            )

    optional: dict[str, list[dict[str, str]]] = {}
    for filename, required in OPTIONAL_COLUMNS.items():
        optional[filename] = []
        if (case_dir / filename).is_file():
            rows, file_errors = read_csv(case_dir / filename, required)
            errors.extend(file_errors)
            optional[filename] = rows
            field = REGISTER_SCHEMAS[filename][0]
            duplicates = duplicate_ids(rows, field)
            if duplicates:
                errors.append(f"Duplicate {field.removesuffix('_id')} IDs: {', '.join(duplicates)}")
            if any(not row.get(field) for row in rows):
                errors.append(f"{filename}: blank {field}")
    regions = optional["artifact-region.csv"]
    events = optional["event-register.csv"]
    places = optional["place-register.csv"]
    if waiting:
        used = {aid for rows, fields in (
            (persons, ("source_artifact_ids",)), (claims, ("artifact_ids", "contradicting_artifact_ids")),
            (relationships, ("supporting_artifact_ids", "contradicting_artifact_ids")),
            (events, ("artifact_ids",)), (regions, ("artifact_id",)),
        ) for r in rows for field in fields for aid in split_ids(r.get(field, ""))}
        waiting = [aid for aid in waiting if aid not in used]
        condensed = {f"{aid}: missing independence_group" for aid in waiting}
        warnings = [w for w in warnings if w not in condensed]
    place_ids = {r["place_id"] for r in places if r.get("place_id")}
    for found_errors, found_warnings in (
        audit_regions(regions, case_dir, artifact_by_id, claim_by_id),
        audit_places(places),
        audit_events(events, person_ids, place_ids, artifact_by_id, claim_by_id, relationships),
    ):
        errors.extend(found_errors)
        warnings.extend(found_warnings)

    # Cross-check final-report.md against registers if present
    report_markers: dict[str, int] = {}
    report_checked: str | None = None
    html_checked: str | None = None
    open_items: list[str] = []
    named_people: set[str] = set()
    living = [r for r in persons if r.get("person_id") and possibly_living(r) == "living"]
    search_rows: list[dict[str, str]] = []
    search_errors: list[str] = []
    search_log = case_dir / "search-log.csv"
    if search_log.is_file():
        search_rows, search_errors = read_csv(search_log, {"search_id", "result_status", "artifact_ids"})
    status_map = {cid: r.get("status", "") for cid, r in claim_by_id.items() if cid not in ambiguous}
    for r in relationships:
        if r.get("relationship_id") and r["relationship_id"] not in ambiguous:
            status_map[r["relationship_id"]] = r.get("status", "")
    report_path = case_dir / "final-report.md"
    if report_path.is_file():
        known_ids: dict[str, set[str]] = {p: set() for p in ("P-", "A-", "C-", "R-")}
        for rows_list, field in [
            (persons, "person_id"),
            (artifacts, "artifact_id"),
            (claims, "claim_id"),
            (relationships, "relationship_id"),
        ]:
            for r in rows_list:
                val = r.get(field, "")
                if val and _id_prefix(val) != val:
                    known_ids.setdefault(_id_prefix(val), set()).add(val)
        # Another numbering in the log leaves "S-" to other things. A damaged log can lack rows.
        search_ids = {r.get("search_id", "") for r in search_rows} - {""}
        check_searches = search_log.is_file() and not search_errors and (not search_ids or any(s.startswith("S-") for s in search_ids))
        search_prefix = "S-" if check_searches and "S-" not in known_ids else ""
        if check_searches:
            known_ids.setdefault("S-", set()).update(search_ids)
        try:
            report_text = report_path.read_text(encoding="utf-8-sig")
        except UnicodeError:
            errors.append("final-report.md: invalid UTF-8. Check the encoding before auditing the report.")
        except OSError:
            errors.append("final-report.md: cannot read the report. Check file access.")
        else:
            rep_errors, report_markers = audit_markdown_report(
                report_text, known_ids, status_map, warnings,
                {r["relationship_id"]: r for r in relationships if r.get("relationship_id") in status_map}, person_ids,
                locate_missing=True, search_prefix=search_prefix,
            )
            errors.extend(rep_errors)
            report_checked = report_path.name
            named = named_ids(report_text, [*status_map, *person_ids])
            open_items = [
                f"{item} ({status})" for item, status in status_map.items()
                if status.casefold() in {"unresolved", "disproven", "contradicted"} and item not in named
            ]
            named_people = named & person_ids | named_labels(report_text, living)

    html_path = case_dir / "report.html"
    if html_path.is_file():
        page = ReportText()
        try:
            page.feed(html_path.read_text(encoding="utf-8-sig"))
        except UnicodeError:
            warnings.append("report.html: not in UTF-8, so the audit did not check its grades. Save it as UTF-8.")
        except OSError:
            warnings.append("report.html: cannot read the report, so the audit did not check its grades. Check file access.")
        else:
            page.finish()
            page_text = "\n".join(page.lines)
            named = named_ids(page_text, [*status_map, *person_ids])
            named_people |= named & person_ids | named_labels("\n\n".join(page.lines), living)
            if named & status_map.keys():
                html_checked = html_path.name
                html_warnings: list[str] = []
                found, _ = audit_markdown_report(
                    page_text, {}, status_map, html_warnings,
                    {r["relationship_id"]: r for r in relationships if r.get("relationship_id") in status_map}, person_ids,
                )

                def in_page(message: str) -> str:
                    return re.sub(r"^final-report\.md:(\d+)", lambda m: f"report.html:{page.numbers[int(m[1]) - 1]}", message)

                # An HTML report can give grades in the user's language. Report only a different grade.
                errors.extend(in_page(e) for e in found if " in report, but " in e)
                warnings.extend(map(in_page, html_warnings))

    unlinked_artifacts: list[str] | None = None
    if search_log.is_file():
        errors.extend(search_errors)
        duplicates = duplicate_ids(search_rows, "search_id")
        if duplicates:
            errors.append(f"Duplicate search IDs: {', '.join(duplicates)}")
        searched_aids: set[str] = set()
        for row in search_rows:
            sid = row.get("search_id")
            if not sid:
                errors.append(f"search-log.csv: blank search_id at row {row.number}")
            for pid in split_ids(row.get("target_person_ids", "")):
                if pid not in person_ids:
                    errors.append(f"{sid or '<no ID>'}: unknown target_person_ids entry {pid}")
            aids = split_ids(row.get("artifact_ids", ""))
            searched_aids.update(aids)
            for aid in aids:
                if aid not in artifact_by_id:
                    warnings.append(
                        f"{row.get('search_id') or '<no ID>'}: unknown artifact_id {aid} in search-log.csv"
                    )
            outcome = label_key(row.get("result_status", ""))
            absent = outcome in {"not-found", "negative"}
            if outcome == "found" and not aids:
                warnings.append(
                    f"{row.get('search_id') or '<no ID>'}: result_status=found with empty artifact_ids"
                )
            elif absent and aids:
                warnings.append(f"{sid or '<no ID>'}: result_status={outcome} with artifact_ids. Review coverage.")
            if absent and group_key(row.get("blocker", "")) not in PLACEHOLDERS:
                warnings.append(f"{sid or '<no ID>'}: result_status={outcome} with a blocker. Review coverage.")
            if outcome == "blocked" and group_key(row.get("blocker", "")) in PLACEHOLDERS:
                warnings.append(f"{sid or '<no ID>'}: result_status=blocked without a blocker. "
                                "Name what stopped the search, such as a login, a fee or a fault.")
        if not search_errors:
            unlinked_artifacts = sorted(artifact_by_id.keys() - searched_aids)

    summary: dict = {
        "claims_by_status": dict(Counter(r.get("status", "") or "(blank)" for r in claims)),
        "relationships_by_status": dict(Counter(r.get("status", "") or "(blank)" for r in relationships)),
        "report_markers": report_markers,
        "report_checked": report_checked,
        "open_items_not_in_report": open_items,
        "html_report_checked": html_checked,
        "people_to_review_in_report": [
            f"{r['person_id']} ({living})" for r in persons
            if r.get("person_id") in named_people and (living := possibly_living(r))
        ],
        "uncited_leads_without_group": waiting,
        "search_log_checked": search_log.name if search_log.is_file() else None,
    }
    if unlinked_artifacts is not None:
        summary["artifacts_without_search_rows"] = unlinked_artifacts

    return {
        "case_dir": str(case_dir),
        "counts": {
            "persons": len(persons),
            "artifacts": len(artifacts),
            "claims": len(claims),
            "relationships": len(relationships),
            "searches": len(search_rows),
            "regions": len(regions),
            "events": len(events),
            "places": len(places),
        },
        "summary": summary,
        "errors": errors,
        "warnings": warnings,
    }


def case_folder(value: str) -> Path:
    # Path("") is the current folder, so an unset $CASE would work there.
    if not value.strip():
        raise argparse.ArgumentTypeError("The case folder is blank. Set the path, such as ~/family-cases/my-case. "
                                         "Use . for the current folder.")
    return Path(value)


def main(argv: list[str] | None = None) -> int:
    # Escape letters that a legacy console cannot print.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        sys.stdout.reconfigure(errors="backslashreplace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--case-dir", required=True, type=case_folder, help="Path to the case directory")
    ap.add_argument("--init", action="store_true", help="Scaffold empty CSV registers, case-intake.yaml, and research-state.md")
    ap.add_argument("--research-question", default="", help="Initial research question (used with --init; an existing case-intake.yaml stays as it is)")
    ap.add_argument("--subject-label", default="", help="Primary subject label (used with --init; an existing case-intake.yaml stays as it is)")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    ap.add_argument("--strict", action="store_true", help="Exit 1 on warnings as well as errors")
    args = ap.parse_args(argv)

    if args.init:
        return init_case(args.case_dir, args.research_question, args.subject_label)

    case_dir = args.case_dir.expanduser().resolve()
    if not case_dir.is_dir():
        print(f"Error: case directory not found: {case_dir}", file=sys.stderr)
        return 2

    result = audit_case(case_dir)
    if args.json:
        out = json.dumps(result, indent=2, ensure_ascii=False)
        try:
            out.encode(getattr(sys.stdout, "encoding", None) or "utf-8")
        except UnicodeEncodeError:
            out = json.dumps(result, indent=2)  # backslashreplace can write \xe9, which JSON forbids.
        print(out)
    else:
        c = result["counts"]
        print(f"Case: {result['case_dir']}")
        print(
            f"Counts: persons={c['persons']}, artifacts={c['artifacts']}, "
            f"claims={c['claims']}, relationships={c['relationships']}, searches={c['searches']}, "
            f"regions={c['regions']}, events={c['events']}, places={c['places']}"
        )
        print("Claims by status: " + (", ".join(f"{k}={v}" for k, v in sorted(result["summary"]["claims_by_status"].items())) or "none"))
        print("Relationships by status: " + (", ".join(f"{k}={v}" for k, v in sorted(result["summary"]["relationships_by_status"].items())) or "none"))
        if result["summary"]["report_checked"]:
            print(f"Report checked: {result['summary']['report_checked']}")
        elif (case_dir / "final-report.md").is_file():
            print("Report check: no report was checked. The audit could not read final-report.md. See Errors.")
        elif not result["summary"]["html_report_checked"]:
            others = sorted(p.name for p in case_dir.glob("*.md") if "report" in p.name.casefold() and p.is_file())
            print("Report check: no report was checked. The audit reads final-report.md in the case folder, "
                  "and report.html if it names claim or relationship IDs."
                  + (f" Found {', '.join(others)}. Give the current one that name." if others else ""))
        if result["summary"]["html_report_checked"]:
            print("Report checked: report.html (only the grades beside register IDs)")
        if people := result["summary"]["people_to_review_in_report"]:
            print("People whom the report names and the register does not mark deceased: " + ", ".join(people)
                  + ". Review their privacy before you share the report.")
        if open_items := result["summary"]["open_items_not_in_report"]:
            print("Unresolved or disproven items that the report does not name: " + ", ".join(open_items)
                  + ". Add them, or say in the report what you left out.")
        markers = result["summary"].get("report_markers")
        if markers:
            print("Report uncertainty markers: " + ", ".join(f"[{k}]={v}" for k, v in sorted(markers.items())))
        unlinked = result["summary"].get("artifacts_without_search_rows")
        if unlinked:
            print("Artifacts without search-log link (may include user-supplied items): " + ", ".join(unlinked))
        if waiting := result["summary"]["uncited_leads_without_group"]:
            print(f"Uncited leads without independence_group: {len(waiting)} ({', '.join(waiting[:5])}"
                  + (f" and {len(waiting) - 5} more" if len(waiting) > 5 else "")
                  + "). Assign the group when you check the original.")
        if not result["summary"]["search_log_checked"]:
            print("Search log: no search-log.csv in the case folder, so the search checks did not run. "
                  "Run this script with --init to add an empty log. It keeps your other files.")
        if result["errors"]:
            print(f"\nErrors ({len(result['errors'])}):")
            for item in result["errors"]:
                print(f"  - {item}")
        if result["warnings"]:
            print(f"\nWarnings ({len(result['warnings'])}):")
            for item in result["warnings"]:
                print(f"  - {item}")
        if not result["errors"] and not result["warnings"]:
            print("No errors or warnings found.")

    if result["errors"] or (args.strict and result["warnings"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

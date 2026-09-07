"""
Download the Federal Board's own SSC model question papers.

FBISE publishes an assessment framework plus a model question paper for every
subject and year, free of charge, at curriculum_model_paper.php. Those documents
are the source of truth for what a real paper looks like, so the question bank is
built from them rather than from questions we invent.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

LISTING_URL = "https://fbise.edu.pk/curriculum_model_paper.php"
BASE_URL = "https://fbise.edu.pk/"
PAPER_DIR = Path(__file__).resolve().parent.parent / "backend" / "data" / "model_papers"

SUBJECT_WORDS = {
    "physics": "physics",
    "chemistry": "chemistry",
    "chemitry": "chemistry",
    "biology": "biology",
    "mathematics": "mathematics",
    "maths": "mathematics",
}

# The board writes class 9 as SSC-I and class 10 as SSC-II.
GRADE_WORDS = {"ssc-i": 9, "ssc_i": 9, "ssc-ii": 10, "ssc_ii": 10}

USER_AGENT = "Mozilla/5.0 (compatible; PakTutor/1.0; +local study tool)"


# What it does: Fetches a URL and returns its bytes, following redirects.
# Parameters: url (str) - absolute address to read; timeout (int) - seconds to wait.
# Returns: bytes - the response body.
def fetch(url: str, timeout: int = 120) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


# What it does: Reads the board's listing page and returns every PDF link on it.
# Parameters: html (str) - the listing page source.
# Returns: List[str] - site-relative PDF paths, in page order, de-duplicated.
def pdf_links(html: str) -> List[str]:
    found = re.findall(r'href="([^"]+\.pdf)"', html, flags=re.IGNORECASE)
    seen: Dict[str, None] = {}
    for link in found:
        seen.setdefault(link.strip(), None)
    return list(seen)


# What it does: Works out which subject, grade and year a listed PDF belongs to.
# Parameters: link (str) - a site-relative PDF path from the listing.
# Returns: Optional[Dict] - subject, grade, year and paper kind, or None to skip it.
def classify(link: str) -> Optional[Dict[str, object]]:
    lowered = link.lower()

    # Higher secondary, practical lists and the reduced-syllabus papers are out of scope.
    if "hssc" in lowered:
        return None
    if "list of practicals" in lowered or "practical based assessment" in lowered:
        return None
    if "50_percent" in lowered:
        return None
    if "modelpaper" not in lowered:
        return None

    # "ssc-ii" contains "ssc-i", so the longer label has to be tested first.
    grade = next(
        (value for word, value in sorted(GRADE_WORDS.items(), key=lambda kv: -len(kv[0])) if word in lowered),
        None,
    )
    if grade is None:
        return None

    subject = None
    for word, canonical in SUBJECT_WORDS.items():
        if re.search(rf"\b{word}\b", lowered) or word in lowered.replace("_", " "):
            subject = canonical
            break
    if subject is None:
        return None

    year_match = re.search(r"/(20\d\d)", lowered)
    year = year_match.group(1) if year_match else "2024"

    # A framework document carries the SLO alignment table as well as the paper.
    kind = "framework" if "assessment_framework" in lowered or "assessment framework" in lowered else "paper"
    return {"subject": subject, "grade": grade, "year": year, "kind": kind}


# What it does: Builds the local filename a downloaded paper is stored under.
# Parameters: meta (Dict) - the classification for one listing link; index (int) - tie-breaker.
# Returns: str - a stable, readable filename.
def local_name(meta: Dict[str, object], index: int) -> str:
    suffix = "" if index == 0 else f"-{index + 1}"
    return f"{meta['subject']}_{meta['grade']}_{meta['year']}_{meta['kind']}{suffix}.pdf"


# What it does: Downloads every in-scope SSC model paper and records what was saved.
# Parameters: none - reads the live listing page.
# Returns: int - process exit code, 0 when at least one paper is available locally.
def main() -> int:
    PAPER_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Reading {LISTING_URL}")
    try:
        html = fetch(LISTING_URL).decode("utf-8", errors="ignore")
    except Exception as exc:
        print(f"Could not read the listing page: {exc}")
        return 1

    links = pdf_links(html)
    print(f"{len(links)} PDF links on the page")

    manifest: List[Dict[str, object]] = []
    counts: Dict[str, int] = {}

    for link in links:
        meta = classify(link)
        if meta is None:
            continue
        key = f"{meta['subject']}_{meta['grade']}_{meta['year']}_{meta['kind']}"
        index = counts.get(key, 0)
        counts[key] = index + 1
        name = local_name(meta, index)
        target = PAPER_DIR / name

        url = urllib.parse.urljoin(BASE_URL, urllib.parse.quote(link.replace("//", "/")))
        if target.exists() and target.stat().st_size > 20_000:
            print(f"  have  {name}")
        else:
            try:
                data = fetch(url)
            except Exception as exc:
                print(f"  fail  {name}: {exc}")
                continue
            if not data.startswith(b"%PDF"):
                print(f"  skip  {name}: not a PDF")
                continue
            target.write_bytes(data)
            print(f"  saved {name}  ({len(data) // 1024} KB)")

        manifest.append({**meta, "file": name, "source_url": url})

    (PAPER_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"\n{len(manifest)} papers in {PAPER_DIR}")
    for grade in (9, 10):
        subjects = sorted({str(m["subject"]) for m in manifest if m["grade"] == grade})
        print(f"  class {grade}: {', '.join(subjects) if subjects else 'none'}")
    return 0 if manifest else 1


if __name__ == "__main__":
    sys.exit(main())

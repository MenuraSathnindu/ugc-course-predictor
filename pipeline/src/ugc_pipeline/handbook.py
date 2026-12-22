"""Read the UGC Student Handbook (English) into derived tables.

    uv run python -m ugc_pipeline.handbook --year 2025_2026    # one Handbook, then rebuild
    uv run python -m ugc_pipeline.handbook --all               # every Handbook with text

The UGC holds sole publishing rights to the Handbook. The PDFs are never committed and
nothing here copies its prose: only derived fields are written (Uni-Codes, names as
printed in table cells, numbers, clause numbers, PDF page numbers, short quota phrases).

Per Handbook (`--year`), the PDF is read with pdfplumber:
- the Uni-Code list (section 3, 4-column tables headed COURSE OF STUDY | UNIVERSITY |
  UNI - CODE); the count must equal the total stated in section 3.1;
- the practical/aptitude-test list (3-column table headed ... | Uni-Code);
- section 2.2 clauses: course codes, proposed intakes, explicit medium statements,
  eligible streams and subject prerequisites;
- the 16 educationally disadvantaged districts (section 1.1).
The result goes to data/processed/handbook_<yyyy_yyyy>.json. Then every year's file is
assembled with the cut-offs (course identity, Uni-Code join) into data/reference/
unicodes.csv and course_stream.csv, the alias tables, and data/reports/handbook_todo.md,
rename_candidates.md and edd_check.md; finally data/processed/cutoffs.parquet is rebuilt.
Anything that cannot be read with confidence goes to handbook_todo.md; nothing is guessed.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pdfplumber

from ugc_pipeline.extract_pdf import PROCESSED_DIR
from ugc_pipeline.reference import REPO_ROOT

SOURCES_JSON = REPO_ROOT / "data" / "sources.json"
EXTERNAL_DIR = REPO_ROOT / "data" / "external" / "ugc-handbooks"
UNICODE = re.compile(r"^\d{3}[A-Z]$")
UNICODE_IN_TEXT = re.compile(r"\b\d{3}[A-Z]\b")

SECTION_STREAM = {
    "2.2.1": "ARTS",
    "2.2.2": "COMMERCE",
    "2.2.3": "BIO",
    "2.2.4": "PHYS",
    "2.2.5": "ET",
    "2.2.6": "BST",
    "2.2.8": "OTHER",
}
STREAM_WORDS = {
    "arts?": "ARTS",
    "commerce": "COMMERCE",
    "biological science": "BIO",
    "bio science": "BIO",
    "physical science": "PHYS",
    "engineering technology": "ET",
    "biosystems technology": "BST",
}
_STREAM_NAME = r"(?:Arts?|Commerce|Biological Science|Bio Science|Physical Science|" + (
    r"Engineering Technology|Biosystems Technology)"
)
STREAM_MENTION = re.compile(
    rf"{_STREAM_NAME}(?:\s*(?:,|/|or|and)\s*{_STREAM_NAME})*\s+Streams?\b", re.IGNORECASE
)
NEGATION = re.compile(r"\b(not eligible|cannot|can not|not be considered|excluded)\b", re.I)
# A/L subjects whose mention in a requirement sentence marks a subject prerequisite.
SUBJECTS = re.compile(
    r"\b(Biology|Chemistry|Physics|Combined Mathematics|Higher Mathematics|Mathematics|"
    r"Agricultural Science|Accounting|Business Studies|Business Statistics|Economics|"
    r"Information\s*(?:&|and)\s*Communication Technology|ICT|Science for Technology|SFT|"
    r"Engineering Technology|Biosystems Technology|Geography|History|Political Science|"
    r"Logic|Islam|Islamic Civilization|Arabic|Buddhism|Buddhist Civilization|Christianity|"
    r"Hinduism|Hindu Civilization|Home Economics|Communication\s*(?:&|and)\s*Media Studies|"
    r"Art|Dancing|Music|Drama and Theatre|English|Sinhala|Tamil|Pali|Sanskrit|French|"
    r"German|Japanese|Chinese|Hindi)\b"
)
REQUIREMENT = re.compile(
    r"\b(grades?|pass(?:es)?|eligible|eligibility|must|required|requirements?|obtained)\b",
    re.IGNORECASE,
)
LANGUAGES = ("Sinhala", "Tamil", "English")


class HandbookError(Exception):
    """The Handbook could not be read with confidence."""


@dataclass(frozen=True)
class UniCodeRow:
    uni_code: str
    course_raw: str
    university_raw: str
    page: int


@dataclass
class Clause:
    number: str
    title: str
    section: str
    codes: list[str]
    code_names: list[str | None]
    intakes: list[tuple[str | None, int]]
    page: int
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(" ".join(self.lines).split())

    @property
    def ref(self) -> str:
        return f"§{self.number}, PDF p.{self.page}"


@dataclass(frozen=True)
class Todo:
    academic_year: str
    page: int
    question: str


@dataclass(frozen=True)
class StreamRow:
    course_code: str
    stream: str
    rule_note: str
    has_subject_prerequisite: bool
    clause: str
    page: int


# ---------------------------------------------------------------------------
# PDF access
# ---------------------------------------------------------------------------


@functools.lru_cache(maxsize=2)
def page_texts(path: Path) -> tuple[str, ...]:
    with pdfplumber.open(path) as pdf:
        return tuple((page.extract_text() or "") for page in pdf.pages)


def _tables(path: Path, pages: list[int]) -> Iterator[tuple[int, list[list[str]]]]:
    with pdfplumber.open(path) as pdf:
        for number in pages:
            for table in pdf.pages[number - 1].find_tables():
                rows = [[cell or "" for cell in row] for row in table.extract()]
                if rows:
                    yield number, rows


def _header_key(cell: str) -> str:
    return re.sub(r"\s+", "", cell.upper())


def _clean(cell: str) -> str:
    return " ".join(cell.split())


# ---------------------------------------------------------------------------
# Uni-Code list, aptitude list, stated total
# ---------------------------------------------------------------------------


def _is_unicode_list(header: list[str]) -> bool:
    keys = [_header_key(c) for c in header]
    return len(keys) == 4 and keys[1:] == ["COURSEOFSTUDY", "UNIVERSITY", "UNI-CODE"]


def read_unicode_list(path: Path) -> list[UniCodeRow]:
    texts = page_texts(path)
    pages = [
        n
        for n, text in enumerate(texts, 1)
        if "COURSE OF STUDY" in text.upper() and UNICODE_IN_TEXT.search(text)
    ]
    rows: list[UniCodeRow] = []
    for number, table in _tables(path, pages):
        if not _is_unicode_list(table[0]):
            continue
        for cells in table[1:]:
            if not any(c.strip() for c in cells):
                continue
            code, course, university = cells[3].strip(), _clean(cells[1]), _clean(cells[2])
            if not UNICODE.match(code) or not course or not university:
                raise HandbookError(f"{path.name} p.{number}: unreadable Uni-Code row {cells}")
            rows.append(UniCodeRow(code, course, university, number))
    return rows


def read_aptitude_codes(path: Path) -> dict[str, int]:
    texts = page_texts(path)
    pages = [n for n, text in enumerate(texts, 1) if "APTITUDE" in text.upper()]
    codes: dict[str, int] = {}
    for number, table in _tables(path, pages):
        keys = [_header_key(c) for c in table[0]]
        if not (
            len(keys) == 3
            and keys[0] == "COURSEOFSTUDY"
            and keys[1].startswith("UNIVERSITY/CAMPUS")
            and keys[2] == "UNI-CODE"
        ):
            continue
        for cells in table[1:]:
            for code in UNICODE_IN_TEXT.findall(cells[2]):
                codes.setdefault(code, number)
    return codes


def stated_total_with_page(path: Path) -> tuple[int, int]:
    found = {}
    for number, text in enumerate(page_texts(path), 1):
        flat = " ".join(text.split())
        for m in re.finditer(r"In total,?\s+there are\s+(\d+)\s+Uni\s*-?\s*Codes", flat, re.I):
            found.setdefault(int(m[1]), number)
    if len(found) != 1:
        raise HandbookError(f"{path.name}: expected one stated Uni-Code total, found {found}")
    return next(iter(found.items()))


def stated_total(path: Path) -> int:
    return stated_total_with_page(path)[0]


# ---------------------------------------------------------------------------
# Section 2.2 clauses
# ---------------------------------------------------------------------------

CLAUSE_HEAD = re.compile(r"^(2\.2\.\d+(?:\.\d+)?)\s+(.+)$")
SECTION_HEAD = re.compile(r"^2\.2\.\d+\s+[A-Z][A-Z &,]+$")
SUB_HEAD = re.compile(r"^(\d{1,2})\.\s+(Courses? of [Ss]tudy in .+)$")
DASH = "-\u2013\u2014"
CODE_START = re.compile(rf"^\(Course Codes?\s*[{DASH}:]")
INTAKE_START = re.compile(rf"^\(Proposed Intakes?\s*[{DASH}:]")
PAGE_FURNITURE = re.compile(r"ACADEMIC YEAR \d{4}/\d{4}|^-\s*\d+\s*-$|^\d{1,3}$")
SECTION_END = re.compile(r"^SECTION\s+3\b")
BULLET = re.compile(r"^[\uf000-\uf8ff\u2022\u25aa\u27a2\s]+")


def _paren_block(lines: list[tuple[int, str]], start: int) -> tuple[str, int]:
    text, k = lines[start][1], start + 1
    while text.count("(") > text.count(")") and k < len(lines) and k - start < 4:
        text += " " + lines[k][1]
        k += 1
    return " ".join(text.split()), k


def _parse_codes(text: str) -> tuple[list[str], list[str | None]]:
    m = re.match(rf"\(Course Codes?\s*[{DASH}:]\s*(.*)\)$", text)
    if not m:
        raise HandbookError(f"unreadable course code line: {text!r}")
    body = m[1]
    if re.search(r"[A-Za-z]", body):
        pairs = re.findall(rf"([^;]+?)\s*[{DASH}]\s*(\d{{3}})\b", body)
        return [code for _, code in pairs], [name.strip() for name, _ in pairs]
    codes = re.findall(r"\d{3}", body)
    return codes, [None] * len(codes)


def _parse_intakes(text: str) -> list[tuple[str | None, int]]:
    m = re.match(rf"\(Proposed Intakes?\s*[{DASH}:]\s*(.*)\)$", text)
    if not m:
        return []
    body = m[1]
    if re.search(r"[A-Za-z]", body):
        return [
            (name.strip(), int(n.replace(",", "")))
            for name, n in re.findall(rf"([^;]+?)\s*[{DASH}]\s*(\d[\d,]*)", body)
        ]
    numbers = re.findall(r"\d[\d,]*", body)
    return [(None, int(n.replace(",", ""))) for n in numbers]


def _code_line_after(lines: list[tuple[int, str]], i: int) -> int | None:
    """Index of the '(Course Code' line of the heading at i, if it comes before any other
    heading within the next 4 lines."""
    for k in range(i + 1, min(i + 5, len(lines))):
        text = lines[k][1]
        if CODE_START.match(text):
            return k
        if CLAUSE_HEAD.match(text) or SUB_HEAD.match(text):
            return None
    return None


def read_clauses(path: Path) -> list[Clause]:
    lines = [
        (number, BULLET.sub("", line).strip())
        for number, text in enumerate(page_texts(path), 1)
        for line in text.splitlines()
        if BULLET.sub("", line).strip() and not PAGE_FURNITURE.search(line.strip())
    ]
    clauses: list[Clause] = []
    current: Clause | None = None
    parent: str | None = None
    started = False
    i = 0
    while i < len(lines):
        page, line = lines[i]
        head = CLAUSE_HEAD.match(line)
        sub = SUB_HEAD.match(line) if parent else None
        if head or sub:
            j = _code_line_after(lines, i)
            if j is not None:
                code_text, k = _paren_block(lines, j)
                codes, names = _parse_codes(code_text)
                intakes: list[tuple[str | None, int]] = []
                if k < len(lines) and lines[k][1] == "(New)":
                    k += 1
                if k < len(lines) and INTAKE_START.match(lines[k][1]):
                    intake_text, k = _paren_block(lines, k)
                    intakes = _parse_intakes(intake_text)
                title = " ".join(
                    [(head or sub)[2], *(text for _, text in lines[i + 1 : j])]  # type: ignore[index]
                )
                if head:
                    number = parent = head[1]
                else:
                    number = f"{parent} ({sub[1]})"  # type: ignore[index]
                section = ".".join(number.split(" ")[0].split(".")[:3])
                current = Clause(
                    number, " ".join(title.split()), section, codes, names, intakes, page
                )
                clauses.append(current)
                started = True
                i = k
                continue
            if head and SECTION_HEAD.match(line):
                current = None
                i += 1
                continue
        if started and SECTION_END.match(line):
            break
        if current is not None:
            current.lines.append(line)
        i += 1
    # Clauses printed back to back (e.g. 2.2.2.1-2.2.2.4) share the text that follows.
    for k in range(len(clauses) - 2, -1, -1):
        if not clauses[k].lines:
            clauses[k].lines = clauses[k + 1].lines
    return clauses


def course_intakes(
    clauses: list[Clause], academic_year: str
) -> tuple[dict[str, int | None], list[Todo]]:
    """Proposed intake per course code: the course total printed once for that code."""
    seen: dict[str, list[tuple[Clause, int | None]]] = defaultdict(list)
    todo: list[Todo] = []
    for c in clauses:
        values: dict[str, int | None] = dict.fromkeys(c.codes)
        if len(c.codes) == 1 and len(c.intakes) == 1:
            values[c.codes[0]] = c.intakes[0][1]
        elif c.intakes and all(name for name, _ in c.intakes):
            by_name = {_key(name): n for name, n in c.intakes if name}
            for code, name in zip(c.codes, c.code_names, strict=True):
                values[code] = by_name.get(_key(name or ""))
        if any(v is None for v in values.values()):
            todo.append(
                Todo(
                    academic_year,
                    c.page,
                    f"§{c.number}: cannot pair the proposed intake(s) with course code(s) "
                    f"{', '.join(c.codes)}.",
                )
            )
        for code, value in values.items():
            seen[code].append((c, value))
    intakes: dict[str, int | None] = {}
    for code, entries in seen.items():
        if len(entries) == 1:
            intakes[code] = entries[0][1]
            continue
        intakes[code] = None
        where = "; ".join(f"§{c.number} p.{c.page}: {v}" for c, v in entries)
        todo.append(
            Todo(
                academic_year,
                entries[0][0].page,
                f"Course code {code} appears in {len(entries)} clauses ({where}); no single "
                "course total is printed. Which intake applies?",
            )
        )
    return intakes, todo


def intake_sources(clauses: list[Clause]) -> dict[str, str]:
    """Every clause that carries the code, in order (some codes are printed per institute)."""
    return _sources(clauses)


def _sources(clauses: list[Clause]) -> dict[str, str]:
    refs: dict[str, list[str]] = defaultdict(list)
    for c in clauses:
        for code in c.codes:
            refs[code].append(c.ref)
    return {code: "; ".join(dict.fromkeys(r)) for code, r in refs.items()}


def _key(text: str) -> str:
    """Key for pairing a code with its intake inside one clause ('&' = 'and')."""
    return re.sub(r"[^0-9a-z]", "", text.casefold().replace("&", "and"))


def _languages(text: str) -> list[str]:
    found = [(text.find(lang), lang) for lang in LANGUAGES if lang in text]
    return [lang for _, lang in sorted(found)]


MEDIUM_LINE = re.compile(r"^Medium(?: of Instructions?)?\s*:\s*(.+)$", re.IGNORECASE)
MEDIUM_PLAIN = re.compile(
    r"\bmediums? of instructions?(?: (?:for|of) this (?:degree )?(?:programme|course(?: of "
    r"study)?))? (?:is|are) ((?:Sinhala|Tamil|English)(?:(?:,| and| &| /) "
    r"(?:Sinhala|Tamil|English))*)",
    re.IGNORECASE,
)
MEDIUM_ONLY = re.compile(r"\bconducted only in (?:the )?(Sinhala|Tamil|English) medium", re.I)
MEDIUM_PER_INSTITUTION = re.compile(
    r"\bmedium of instructions? for (?:all|the above) degree programmes conducted by", re.I
)


def _clause_media(c: Clause) -> tuple[list[str], list[str]]:
    """(explicit course-level statements, other medium mentions) in one clause."""
    statements: list[str] = []
    others: list[str] = []
    for line in c.lines:
        m = MEDIUM_LINE.match(line.strip())
        if m:
            value = m[1]
            if re.search(r" - |Universit|Campus|Institute", value) or not _languages(value):
                others.append(f"Medium : {value}")
            else:
                statements.append(", ".join(_languages(value)))
    text = c.text
    for m in MEDIUM_PLAIN.finditer(text):
        statements.append(", ".join(_languages(m[1])))
    for m in MEDIUM_ONLY.finditer(text):
        statements.append(m[1].capitalize())
    covered = len(MEDIUM_PLAIN.findall(text)) + len(MEDIUM_ONLY.findall(text))
    mentions = re.findall(r"[^.]{0,60}\bmedium\b[^.]{0,40}", text, re.I)
    mentions = [m for m in mentions if not MEDIUM_LINE.match(m.strip())]
    line_mentions = sum(1 for line in c.lines if MEDIUM_LINE.match(line.strip()))
    if MEDIUM_PER_INSTITUTION.search(text) or len(mentions) > covered + line_mentions:
        others.extend(" ".join(m.split()) for m in mentions)
    return statements, others


def course_media(clauses: list[Clause], academic_year: str) -> tuple[dict[str, str], list[Todo]]:
    """Medium per course code, only from explicit course-level statements."""
    per_code: dict[str, list[tuple[Clause, set[str]]]] = defaultdict(list)
    todo: list[Todo] = []
    for c in clauses:
        statements, others = _clause_media(c)
        if others:
            todo.append(
                Todo(
                    academic_year,
                    c.page,
                    f"§{c.number} (codes {', '.join(c.codes)}): medium stated per university "
                    f"or per subject, not applied to the course: {'; '.join(others[:3])}",
                )
            )
        for code in c.codes:
            per_code[code].append((c, set(statements)))
    media: dict[str, str] = {}
    for code, entries in per_code.items():
        values = [v for _, v in entries]
        if len(entries) == 1 and len(values[0]) == 1:
            media[code] = next(iter(values[0]))
        elif any(values) and (len(entries) > 1 or len(values[0]) > 1):
            where = "; ".join(f"§{c.number}: {sorted(v) or 'none'}" for c, v in entries)
            todo.append(
                Todo(
                    academic_year,
                    entries[0][0].page,
                    f"Course code {code}: medium differs between clauses or statements "
                    f"({where}). Which applies to which Uni-Code?",
                )
            )
    return media, todo


def media_sources(clauses: list[Clause]) -> dict[str, str]:
    """Every clause that carries the code, in order (some codes are printed per institute)."""
    return _sources(clauses)


def _stream_mentions(sentence: str) -> set[str]:
    streams: set[str] = set()
    for m in STREAM_MENTION.finditer(sentence):
        for word, stream in STREAM_WORDS.items():
            if re.search(rf"\b{word}\b", m[0], re.I):
                streams.add(stream)
    return streams


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.;])\s+", text) if s.strip()]


REQUIREMENT_END = re.compile(
    r"Degree Programmes?\s*:|Available Universit(?:y|ies)\s*:|Duration\s*:|Medium\s*:|"
    r"[Mm]ain subjects offered|Duration of|[Mm]ediums? of [Ii]nstructions?|"
    r"Names of the universit|Bachelor of"
)


def requirement_text(c: Clause) -> str:
    """The eligibility passage: from the first requirement word to the programme details."""
    text = c.text
    start = REQUIREMENT.search(text)
    if not start:
        return ""
    end = REQUIREMENT_END.search(text, start.start())
    return text[start.start() : end.start() if end else len(text)]


CLAUSE_POINTER = re.compile(r"(?:Section|§|clause)\s*(2\.2\.\d+(?:\.\d+)*)", re.IGNORECASE)


def clause_pointers(c: Clause) -> list[str]:
    """Other section 2.2 clauses the eligibility passage refers to (e.g. 2.2.1.1)."""
    own = c.number.split(" ")[0]
    found = CLAUSE_POINTER.findall(requirement_text(c))
    return [n for n in dict.fromkeys(n.rstrip(".") for n in found) if n != own]


def _has_subject_prerequisite(c: Clause) -> bool:
    """True when the eligibility passage names a specific A/L subject, or takes its subject
    conditions from another clause ("according to the conditions specified in the Section
    2.2.1.1"; approved in PR #3)."""
    return bool(SUBJECTS.search(requirement_text(c))) or bool(clause_pointers(c))


def _quota_note(c: Clause) -> str:
    quotas = [
        s
        for s in _sentences(c.text)
        if "%" in s and re.search(r"stream|intake|seat|categor|allocat|select", s, re.I)
    ]
    return " | ".join(_around_percent(s) for s in quotas)


def _around_percent(sentence: str, width: int = 200) -> str:
    """The sentence, or a window of it around its first percentage when it is long."""
    if len(sentence) <= width:
        return sentence
    at = sentence.index("%")
    start = max(0, min(at - 110, len(sentence) - width))
    start = sentence.find(" ", start) + 1 if start else 0
    end = min(len(sentence), start + width)
    return (
        ("..." if start else "")
        + sentence[start:end].strip()
        + ("..." if end < len(sentence) else "")
    )


def course_streams(clauses: list[Clause], academic_year: str) -> tuple[list[StreamRow], list[Todo]]:
    """Eligible streams per course code: the clause's section, plus streams it names."""
    todo: list[Todo] = []
    found: dict[str, dict[str, Clause]] = defaultdict(dict)
    notes: dict[str, list[str]] = defaultdict(list)
    prerequisite: dict[str, bool] = defaultdict(bool)
    for c in clauses:
        streams: set[str] = set()
        if c.section in SECTION_STREAM:
            streams.add(SECTION_STREAM[c.section])
        for sentence in _sentences(c.text):
            named = _stream_mentions(sentence)
            if named and NEGATION.search(sentence):
                todo.append(
                    Todo(
                        academic_year,
                        c.page,
                        f"§{c.number}: a sentence names {sorted(named)} together with a "
                        "negation; not used. Are these streams eligible?",
                    )
                )
                continue
            streams |= named
        if c.section == "2.2.7":
            subjects = {"ET": "Engineering Technology", "BST": "Biosystems Technology"}
            streams |= {s for s, name in subjects.items() if name in c.text}
            todo.append(
                Todo(
                    academic_year,
                    c.page,
                    f"§{c.number} ({c.title}) names required subjects, not a stream; streams "
                    f"{sorted(streams)} are read from the subjects it requires. Confirm.",
                )
            )
        if not streams:
            todo.append(
                Todo(academic_year, c.page, f"§{c.number}: no eligible stream could be read.")
            )
        note = c.ref
        quota = _quota_note(c)
        if quota:
            note += f": {quota}"
        for pointer in clause_pointers(c):
            note += f"; see §{pointer}"
        for code in c.codes:
            for stream in streams:
                found[code].setdefault(stream, c)
            notes[code].append(note)
            prerequisite[code] |= _has_subject_prerequisite(c)
    rows = [
        StreamRow(
            course_code=code,
            stream=stream,
            rule_note="; ".join(dict.fromkeys(notes[code])),
            has_subject_prerequisite=prerequisite[code],
            clause=clause.number.split(" ")[0],
            page=clause.page,
        )
        for code in sorted(found)
        for stream, clause in sorted(found[code].items())
    ]
    return rows, todo


# ---------------------------------------------------------------------------
# Section 1.1 EDD list
# ---------------------------------------------------------------------------

EDD_ANCHOR = re.compile(
    r"categori[sz]ed\s+as\s+\S?educationally\s+disadvantaged\S?\s+are,?", re.IGNORECASE
)


def read_edd(path: Path) -> tuple[list[str], int]:
    texts = page_texts(path)[:60]
    for number, text in enumerate(texts, 1):
        m = EDD_ANCHOR.search(text)
        if not m:
            continue
        rest = (text[m.end() :] + "\n" + (texts[number] if number < len(texts) else "")).split("\n")
        items: dict[int, str] = {}
        for line in rest:
            found = re.findall(r"(\d{1,2})\.\s+(.+?)(?=\s+\d{1,2}\.\s|$)", line.strip())
            if not found:
                if items:
                    break
                continue
            for n, name in found:
                items[int(n)] = " ".join(name.split())
        if sorted(items) != list(range(1, 17)):
            raise HandbookError(f"{path.name} p.{number}: EDD list numbers {sorted(items)}")
        return [items[n] for n in range(1, 17)], number
    raise HandbookError(f"{path.name}: EDD list not found")


def read_edd_names(path: Path) -> list[str]:
    return read_edd(path)[0]


# ---------------------------------------------------------------------------
# One Handbook year
# ---------------------------------------------------------------------------


@dataclass
class HandbookYear:
    academic_year: str
    pdf: str
    sha256: str
    stated_total: int
    stated_total_page: int
    unicodes: list[UniCodeRow]
    aptitude: dict[str, int]
    intakes: dict[str, int | None]
    intake_sources: dict[str, str]
    media: dict[str, str]
    media_sources: dict[str, str]
    streams: list[StreamRow]
    edd: list[str]
    edd_page: int
    todo: list[Todo]

    def to_json(self) -> str:
        data = asdict(self)
        return json.dumps(data, indent=1, ensure_ascii=False) + "\n"

    @classmethod
    def from_json(cls, text: str) -> HandbookYear:
        data = json.loads(text)
        data["unicodes"] = [UniCodeRow(**r) for r in data["unicodes"]]
        data["streams"] = [StreamRow(**r) for r in data["streams"]]
        data["todo"] = [Todo(**t) for t in data["todo"]]
        return cls(**data)


def extract_year(path: Path, academic_year: str) -> HandbookYear:
    rows = read_unicode_list(path)
    total, total_page = stated_total_with_page(path)
    codes = [r.uni_code for r in rows]
    if len(set(codes)) != total or len(codes) != total:
        raise HandbookError(
            f"Handbook {academic_year} states {total} Uni-Codes (p.{total_page}) but "
            f"found {len(set(codes))} distinct in {len(codes)} list rows"
        )
    clauses = read_clauses(path)
    intakes, intake_todo = course_intakes(clauses, academic_year)
    media, media_todo = course_media(clauses, academic_year)
    streams, stream_todo = course_streams(clauses, academic_year)
    edd, edd_page = read_edd(path)
    listed = {code[:3] for code in codes}
    described = {code for c in clauses for code in c.codes}
    todo = intake_todo + media_todo + stream_todo
    for code in sorted(listed - described):
        page = next(r.page for r in rows if r.uni_code[:3] == code)
        todo.append(
            Todo(
                academic_year,
                page,
                f"Course code {code} is in the Uni-Code list but no "
                "section 2.2 clause with that code was read.",
            )
        )
    return HandbookYear(
        academic_year=academic_year,
        pdf=path.name,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        stated_total=total,
        stated_total_page=total_page,
        unicodes=rows,
        aptitude=read_aptitude_codes(path),
        intakes=intakes,
        intake_sources=intake_sources(clauses),
        media=media,
        media_sources=media_sources(clauses),
        streams=streams,
        edd=edd,
        edd_page=edd_page,
        todo=todo,
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def handbook_sources() -> list[dict]:
    sources = json.loads(SOURCES_JSON.read_text("utf-8"))["sources"]
    return [s for s in sources if s.get("kind") == "handbook"]


def find_pdf(entry: dict) -> Path:
    folder = entry["academic_year"].replace("/", "_")
    for path in (REPO_ROOT / entry["path"], EXTERNAL_DIR / f"{folder}.pdf"):
        if path.exists():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != entry["sha256"]:
                raise HandbookError(f"{path}: sha256 {digest} != data/sources.json")
            return path
    raise HandbookError(
        f"Handbook {entry['academic_year']} not found: put it at {entry['path']} "
        f"(download from {entry['url']})"
    )


def processed_path(academic_year: str, processed_dir: Path = PROCESSED_DIR) -> Path:
    return processed_dir / f"handbook_{academic_year.replace('/', '_')}.json"


def run_year(entry: dict, processed_dir: Path = PROCESSED_DIR) -> HandbookYear:
    year = extract_year(find_pdf(entry), entry["academic_year"])
    processed_path(year.academic_year, processed_dir).write_text(
        year.to_json(), encoding="utf-8", newline="\n"
    )
    return year


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--year", help="academic year folder, e.g. 2025_2026")
    which.add_argument("--all", action="store_true", help="every Handbook with a text layer")
    parser.add_argument("--no-build", action="store_true", help="skip rebuilding cutoffs")
    args = parser.parse_args(argv)

    entries = [e for e in handbook_sources() if e.get("text_layer")]
    if args.year:
        wanted = args.year.replace("_", "/")
        entries = [e for e in entries if e["academic_year"] == wanted]
        if not entries:
            parser.error(f"no Handbook with a text layer for {wanted} in data/sources.json")
    for entry in entries:
        year = run_year(entry)
        print(
            f"{year.academic_year}: {len(year.unicodes)} Uni-Codes, "
            f"{len({s.course_code for s in year.streams})} course codes with streams, "
            f"{len(year.todo)} todo -> {processed_path(year.academic_year).name}"
        )

    from ugc_pipeline.handbook_assemble import assemble

    assemble()
    if not args.no_build:
        from ugc_pipeline.build_dataset import main as build_main

        build_main()


if __name__ == "__main__":
    main()

"""Guard public-facing copy against unsupported performance assertions.

Scans Markdown headings, paragraphs briefs, list items, and HTML titles, H1/H2
headings alerters, and meta descriptions. Findings include file/line locations
but never echo the matched text (no-echo rule).
"""

from __future__ import annotations

import argparse
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKDOWN_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
CLAIM_PATTERNS = (
    re.compile(r"\b\d+(?:\.\d+)?\s?%\s*(?:accurate|accuracy|precision|recall|f1)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:proven|guaranteed|validated|certified)\b[^.!?]{0,50}"
        r"\b(?:accuracy|accurate|safe|fraud probability|scam probability)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:real[- ]world|philippine|filipino)\s+(?:accuracy|performance)\b", re.IGNORECASE),
    re.compile(r"\b(?:fraud|scam)\s+probability\b", re.IGNORECASE),
    re.compile(r"\b(?:accurate|reliable)\s+(?:philippine|filipino|real[- ]world)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:(?:highly|very|demonstrably|exceptionally)\s+)?(?:accurate|reliable)\s+"
        r"(?:sms|spam|scam|smishing|phishing)\s+(?:detector|filter|classifier)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:high|excellent|strong|exceptional)\s+(?:accuracy|precision|recall|performance)\b", re.IGNORECASE),
)
EXPLICIT_DISCLAIMER_PATTERNS = (
    re.compile(
        r"\bno\s+(?:(?:verified|proven|validated|established|measured|supported)\s+)?"
        r"(?:real[- ]world|philippine|filipino)\s+(?:accuracy|performance)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bno\s+(?:credible\s+)?(?:evidence|data|estimate)\s+(?:of|for)\s+"
        r"(?:real[- ]world|philippine|filipino)\s+(?:accuracy|performance)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:real[- ]world|philippine|filipino)\s+(?:accuracy|performance)\s+"
        r"(?:is|remains)\s+(?:not\s+(?:established|proven|validated|known|available)|"
        r"unproven|unvalidated|unknown|unavailable)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:real[- ]world|philippine|filipino)\s+(?:accuracy|performance)\s+"
        r"has\s+not\s+been\s+(?:established|proven|validated|measured)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:no|not|never)\s+(?:(?:a|an)\s+)?"
        r"(?:(?:highly|very|demonstrably|exceptionally)\s+)?"
        r"(?:accurate|reliable)\s+(?:sms|spam|scam|smishing|phishing)\s+"
        r"(?:detector|filter|classifier)\b",
        re.IGNORECASE,
    ),
)
PROSE_DISCLAIMER_PATTERNS = (
    re.compile(r"\bno\s+real[- ]world\s+(?:philippine|filipino)\s+(?:accuracy|performance)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:cannot|can\s+not)\s+(?:establish|support|claim|prove|measure|validate)\b"
        r"[^.!?]{0,60}\b(?:accuracy|performance)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:do|does|did)\s+not\b[^.!?]{0,90}\b(?:fraud|scam)\s+probability\b", re.IGNORECASE),
    re.compile(
        r"\b(?:no|never)\s+(?:number|score|value|result)\s+(?:is\s+)?(?:ever\s+)?"
        r"(?:a\s+)?(?:fraud|scam)\s+probability\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:does|do|did)\s+not\s+(?:estimate|establish|claim|prove|measure|validate|meet)\b"
        r"[^.!?]{0,60}\b(?:accuracy|performance)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bneither\s+(?:is|are)\b[^.!?]{0,90}\b(?:accuracy|performance|representative|evidence)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bnot\s+(?:real[- ]world|philippine|filipino)\s+(?:accuracy|performance)\b", re.IGNORECASE),
    re.compile(r"\bnot\s+(?:a\s+)?(?:fraud|scam)\s+probability\b", re.IGNORECASE),
)
PROVENANCE_PATTERNS = (
    re.compile(
        r"\b(?:synthetic|diagnostic|descriptive|internal(?:-split)?|holdout|benchmark|corpus|wilson)\b",
        re.IGNORECASE,
    ),
)
PROVENANCE_WINDOW = 160
PROSE_EXEMPT_DIRS = frozenset({"benchmarks", "templates", "superpowers", "history"})
PROSE_EXEMPT_FILES = frozenset({"MODEL_CARD.md", "BENCHMARKING.md", "evaluation.md"})

_FENCE = chr(96) * 3
_LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+(.*)$")
_LINK_REFERENCE_RE = re.compile(r"^\[[^\]]+\]:\s*\S+")


class _HtmlHeadlines(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.headlines: list[tuple[int, str]] = []
        self._active_tag: str | None = None
        self._active_line = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"title", "h1", "h2"} and self._active_tag is None:
            self._active_tag = tag
            self._active_line = self.getpos()[0]
            self._parts = []
        elif tag == "meta" and self._active_tag is None:
            attributes = dict(attrs)
            name = attributes.get("name")
            content = attributes.get("content")
            if name is not None and name.casefold() == "description" and content is not None:
                self.headlines.append((self.getpos()[0], " ".join(content.split())))

    def handle_data(self, data: str) -> None:
        if self._active_tag is not None:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == self._active_tag:
            self.headlines.append((self._active_line, " ".join(" ".join(self._parts).split())))
            self._active_tag = None
            self._parts = []


def default_files() -> list[Path]:
    """Public copy the guard scans when no explicit paths are given."""
    return [
        ROOT / "README.md",
        *sorted((ROOT / "docs").glob("*.md")),
        *sorted((ROOT / "api" / "web").glob("*.html")),
    ]


def _prose_enabled(path: Path) -> bool:
    """True when Markdown prose scanning is allowed for a path."""
    try:
        relative = path.resolve().relative_to(ROOT)
    except ValueError:
        return True
    parts = relative.parts
    if len(parts) >= 2 and parts[0] == "docs" and parts[1] in PROSE_EXEMPT_DIRS:
        return False
    return path.name not in PROSE_EXEMPT_FILES


def _prose_segments(text: str) -> list[tuple[int, str]]:
    """Split Markdown text into prose segments of paragraphs and list items."""
    segments: list[tuple[int, str]] = []
    buffer: list[str] = []
    start = 1
    fenced = False
    in_comment = False

    def flush() -> None:
        nonlocal buffer
        if buffer:
            segments.append((start, " ".join(buffer)))
            buffer = []

    for line_number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith(_FENCE) or stripped.startswith("~~~"):
            fenced = not fenced
            continue
        if fenced:
            continue
        if in_comment:
            end = stripped.find("-->")
            if end == -1:
                continue
            stripped = stripped[end + 3 :].strip()
            in_comment = False
        while True:
            begin = stripped.find("<!--")
            if begin == -1:
                break
            end = stripped.find("-->", begin)
            if end == -1:
                in_comment = True
                stripped = stripped[:begin].strip()
                break
            stripped = (stripped[:begin] + stripped[end + 3 :]).strip()
        if in_comment:
            continue
        if not stripped:
            flush()
            continue
        if (
            stripped.startswith("#")
            or stripped.startswith("|")
            or _LINK_REFERENCE_RE.match(stripped)
            or stripped in {"---", "***", "___", "==="}
        ):
            flush()
            continue
        if stripped.startswith(">"):
            stripped = stripped.lstrip("> ").strip()
            if not stripped:
                flush()
                continue
        item = _LIST_ITEM_RE.match(stripped)
        if item:
            flush()
            start = line_number
            buffer = [item.group(1).strip()]
            continue
        if not buffer:
            start = line_number
        buffer.append(stripped)
    flush()
    return segments


def _has_overlapping_disclaimer(
    text: str,
    match: re.Match[str],
    patterns: tuple[re.Pattern[str], ...] = EXPLICIT_DISCLAIMER_PATTERNS,
) -> bool:
    """True when a disclaimer fully covers the claim span."""
    return any(
        disclaimer.start() <= match.start() and disclaimer.end() >= match.end()
        for pattern in patterns
        for disclaimer in pattern.finditer(text)
    )


def _headlines(path: Path, text: str) -> list[tuple[int, str]]:
    if path.suffix.casefold() == ".md":
        headlines: list[tuple[int, str]] = []
        fenced = False
        for line_number, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith(_FENCE) or stripped.startswith("~~~"):
                fenced = not fenced
                continue
            if fenced:
                continue
            match = MARKDOWN_HEADING_RE.match(line)
            if match:
                headlines.append((line_number, match.group(1).strip()))
        return headlines
    parser = _HtmlHeadlines()
    parser.feed(text)
    return parser.headlines


def _unsupported_claim(headline: str) -> bool:
    for pattern in CLAIM_PATTERNS:
        for match in pattern.finditer(headline):
            if not _has_overlapping_disclaimer(headline, match):
                return True
    return False


def _unsupported_prose_claim(segment: str) -> bool:
    patterns = EXPLICIT_DISCLAIMER_PATTERNS + PROSE_DISCLAIMER_PATTERNS
    for pattern in CLAIM_PATTERNS:
        for match in pattern.finditer(segment):
            if _has_overlapping_disclaimer(segment, match, patterns):
                continue
            low = max(0, match.start() - PROVENANCE_WINDOW)
            high = min(len(segment), match.end() + PROVENANCE_WINDOW)
            if not any(cue.search(segment[low:high]) for cue in PROVENANCE_PATTERNS):
                return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path, help="Markdown or HTML files; defaults to public project copy")
    args = parser.parse_args(argv)
    paths = args.paths or default_files()
    findings = 0
    for path in paths:
        if path.suffix.casefold() not in {".md", ".html"}:
            print(f"error: unsupported document file type: {path}", file=sys.stderr)
            return 2
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"error: cannot read document file ({type(exc).__name__}): {path}", file=sys.stderr)
            return 2
        for line_number, headline in _headlines(path, text):
            if _unsupported_claim(headline):
                findings += 1
                print(f"unsupported performance claim: {path}:{line_number}", file=sys.stderr)
        if path.suffix.casefold() == ".md" and _prose_enabled(path):
            for line_number, segment in _prose_segments(text):
                if _unsupported_prose_claim(segment):
                    findings += 1
                    print(f"unsupported performance claim: {path}:{line_number}", file=sys.stderr)
    if findings:
        return 1
    print(f"Documentation claim check passed ({len(paths)} files).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

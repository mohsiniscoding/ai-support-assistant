"""Split a guidelines file into searchable chunks.

The input format is not fixed, so:
1. Split on headings when the file has them (numbered, Markdown, underlined,
   or short ALL CAPS lines).
2. Split anything still too long recursively: paragraphs, then lines, then
   sentences, then words.

Pure Python: no database or API calls.
"""

import math
import re
from dataclasses import dataclass
from itertools import pairwise

CHARS_PER_TOKEN = 4  # deliberately high: Gemini counted ~5 on the samples
MIN_CHUNK_TOKENS = 50
MAX_HEADING_CHARS = 100

# "1. Title", "4) Title" or "2.3 Title"
NUMBERED = re.compile(r"^(\d+[.)]|\d+(\.\d+)+\.?)\s+\S")
MARKDOWN = re.compile(r"^#{1,6}\s+(\S.*)$")
UNDERLINE = re.compile(r"^(=+|-+)\s*$")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass
class Chunk:
    position: int
    heading: str
    text: str
    token_estimate: int


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def normalise(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    return CONTROL.sub("", text)


def heading_of(line: str, next_line: str = "") -> str | None:
    """Return the heading text if this line is a heading, otherwise None."""
    stripped = line.strip()
    if not stripped or len(stripped) > MAX_HEADING_CHARS:
        return None
    if match := MARKDOWN.match(stripped):
        return match.group(1).strip()
    if stripped.endswith((".", ":", ",", ";")):
        return None  # a sentence or a step, not a title
    if NUMBERED.match(stripped):
        return stripped
    if next_line and UNDERLINE.match(next_line.strip()) and len(next_line.strip()) >= 3:
        return stripped
    letters = [c for c in stripped if c.isalpha()]
    words = stripped.split()
    if (
        len(words) >= 2
        and len(letters) >= 3
        and all(c.isupper() for c in letters)
        and len(stripped) <= 60
    ):
        return stripped
    return None


def split_sections(text: str) -> list[tuple[str, str]]:
    """Split text into (heading, body) pairs. Without headings: one ("", text)."""
    lines = text.split("\n")
    sections: list[tuple[str, list[str]]] = [("", [])]
    skip_next = False
    for index, line in enumerate(lines):
        if skip_next:  # the ===/--- line under an underlined heading
            skip_next = False
            continue
        next_line = lines[index + 1] if index + 1 < len(lines) else ""
        heading = heading_of(line, next_line)
        if heading is not None:
            underlined = not MARKDOWN.match(line.strip()) and UNDERLINE.match(
                next_line.strip() or "x"
            )
            skip_next = bool(underlined)
            sections.append((heading, []))
        else:
            sections[-1][1].append(line)

    result = []
    for position, (heading, body) in enumerate(sections):
        body_text = "\n".join(body).strip()
        if not body_text:
            continue
        if position == 0 and len(sections) > 1:
            heading = "Introduction"  # text before the first heading
        result.append((heading, body_text))
    return result


def split_recursively(text: str, target_tokens: int, max_tokens: int) -> list[str]:
    """Split text into pieces of about target_tokens, never over max_tokens."""
    if estimate_tokens(text) <= max_tokens:
        return [text]
    for separator in ("\n\n", "\n", SENTENCE_END, " "):
        parts = (
            separator.split(text)
            if isinstance(separator, re.Pattern)
            else text.split(separator)
        )
        parts = [part.strip() for part in parts if part.strip()]
        if len(parts) > 1:
            joiner = separator if isinstance(separator, str) else " "
            return merge(parts, joiner, target_tokens, max_tokens)
    # One enormous word: cut by characters.
    size = max_tokens * CHARS_PER_TOKEN
    return [text[i : i + size] for i in range(0, len(text), size)]


def merge(
    parts: list[str], joiner: str, target_tokens: int, max_tokens: int
) -> list[str]:
    """Join small parts up to the target; split parts that are still too big."""
    pieces: list[str] = []
    current = ""
    for part in parts:
        if estimate_tokens(part) > max_tokens:
            if current:
                pieces.append(current)
                current = ""
            pieces.extend(split_recursively(part, target_tokens, max_tokens))
            continue
        candidate = f"{current}{joiner}{part}" if current else part
        if estimate_tokens(candidate) <= target_tokens:
            current = candidate
        else:
            if current:
                pieces.append(current)
            current = part
    if current:
        pieces.append(current)
    return pieces


def add_overlap(pieces: list[str], overlap_tokens: int) -> list[str]:
    """Start each piece with the end of the previous one (within one section)."""
    if overlap_tokens <= 0 or len(pieces) < 2:
        return pieces
    result = [pieces[0]]
    for previous, piece in pairwise(pieces):
        words = previous.split()
        tail, size = [], 0
        for word in reversed(words):
            size += estimate_tokens(word + " ")
            if size > overlap_tokens:
                break
            tail.insert(0, word)
        result.append(("… " + " ".join(tail) + "\n" + piece) if tail else piece)
    return result


def merge_tiny_tail(pieces: list[str], joiner: str = "\n\n") -> list[str]:
    if len(pieces) > 1 and estimate_tokens(pieces[-1]) < MIN_CHUNK_TOKENS:
        pieces = [*pieces[:-2], pieces[-2] + joiner + pieces[-1]]
    return pieces


def pack(units: list[tuple[str, str]]) -> tuple[str, str]:
    """Combine whole sections into one chunk. With several, each keeps its heading line."""
    if len(units) == 1:
        return units[0]
    heading = "; ".join(h for h, _ in units if h)
    text = "\n\n".join(f"{h}\n{body}" if h else body for h, body in units)
    return heading, text


def split_into_chunks(
    text: str,
    target_tokens: int = 500,
    max_tokens: int = 600,
    overlap_tokens: int = 60,
    *,
    pack_sections: bool = True,
) -> list[Chunk]:
    """pack_sections=False keeps one section per chunk (used by the retrieval
    benchmark to measure what packing costs)."""
    # 1. Sections that fit stay whole; long ones are split into parts.
    units: list[tuple[str, str, bool]] = []  # (heading, text, can be packed)
    for heading, body in split_sections(normalise(text)):
        if estimate_tokens(body) <= max_tokens:
            units.append((heading, body, True))
            continue
        # Leave room for the overlap so no piece ends up over max_tokens.
        room = min(overlap_tokens, max_tokens // 4)
        pieces = split_recursively(body, target_tokens - room, max_tokens - room)
        pieces = add_overlap(merge_tiny_tail(pieces), room)
        for number, piece in enumerate(pieces, start=1):
            label = (
                f"{heading} (part {number} of {len(pieces)})"
                if heading
                else f"Part {number}"
            )
            units.append((label, piece, False))

    # 2. Pack neighbouring whole sections up to the target, never cutting one.
    #    Fewer, fuller chunks: Gemini counts every chunk as a request.
    packed: list[tuple[str, str]] = []
    group: list[tuple[str, str]] = []
    for heading, body, can_pack in units:
        if not can_pack or not pack_sections:
            if group:
                packed.append(pack(group))
                group = []
            packed.append((heading, body))
            continue
        if (
            group
            and estimate_tokens(pack([*group, (heading, body)])[1]) > target_tokens
        ):
            packed.append(pack(group))
            group = []
        group.append((heading, body))
    if group:
        packed.append(pack(group))

    return [
        Chunk(
            position=position,
            heading=heading[:255],
            text=body,
            token_estimate=estimate_tokens(body),
        )
        for position, (heading, body) in enumerate(packed)
    ]

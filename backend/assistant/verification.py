"""Check a suggestion before the agent sees it.

- every quote must really be in the guidelines that were sent, and be
  guidance rather than a heading or label
- the reply must not say an action has already been done
"""

import re

# Shorter quotes are headings or labels, not guidance.
MIN_QUOTE_WORDS = 3

QUOTE_MARKS = str.maketrans(
    {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'}
)

# Claims that the agent has already done something. "I have escalated" is
# allowed: the guidelines themselves tell agents to escalate.
CLAIMED_ACTION = re.compile(
    r"\bI(?: have|'ve)\s+(?:already\s+)?"
    r"(?:checked|verified|refunded|issued|applied|processed|reset|unlocked|updated|"
    r"cancel+ed|shipped|sent|contacted|reviewed|confirmed)\b",
    re.IGNORECASE,
)


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(QUOTE_MARKS)).strip().lower()


def citation_problems(suggestion, sent_text: str) -> list[str]:
    """Empty list when every citation checks out."""
    problems = []
    sent = normalise(sent_text)
    if not suggestion.citations and not (
        suggestion.needs_escalation or suggestion.asks_for_details
    ):
        problems.append(
            "No citations, but the reply neither escalates nor asks for details."
        )
    for citation in suggestion.citations:
        quote = normalise(citation.quote)
        if not quote:
            problems.append(f'Empty quote for "{citation.section}".')
        elif quote not in sent:
            problems.append(
                f'Quote not found in the guidelines: "{citation.quote}" '
                f'(cited from "{citation.section}")'
            )
        elif (
            quote.endswith(":")
            or len(quote.split()) < MIN_QUOTE_WORDS
            or quote == normalise(citation.section)
        ):
            # Real text, but a heading or label such as "Approach to solve:"
            # proves nothing about the reply.
            problems.append(
                f'Quote is a heading or label, not guidance: "{citation.quote}". '
                "Quote the guideline sentence or bullet you used."
            )
    return problems


def claim_problems(suggestion) -> list[str]:
    return [
        f'The reply says an action was already done: "{match.group(0)}"'
        for match in CLAIMED_ACTION.finditer(suggestion.reply)
    ]


def quality_problems(suggestion, sent_text: str) -> list[str]:
    return citation_problems(suggestion, sent_text) + claim_problems(suggestion)

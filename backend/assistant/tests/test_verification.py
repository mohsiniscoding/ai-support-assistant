from django.test import SimpleTestCase

from assistant.llm import Citation, Suggestion
from assistant.verification import citation_problems, claim_problems, quality_problems

SENT = "4. Returns and Refunds\nRefunds are processed within 5 business days.\n- Offer a prepaid label."


def suggestion(citations, escalate=False):
    return Suggestion(
        reply="Hello [Name]", steps=[], citations=citations, needs_escalation=escalate
    )


class CitationTests(SimpleTestCase):
    def test_exact_quote_passes(self):
        cited = Citation(
            section="4. Returns and Refunds", quote="processed within 5 business days"
        )
        self.assertEqual(citation_problems(suggestion([cited]), SENT), [])

    def test_paraphrase_fails(self):
        cited = Citation(
            section="4. Returns and Refunds", quote="refunds take five working days"
        )
        problems = citation_problems(suggestion([cited]), SENT)
        self.assertEqual(len(problems), 1)
        self.assertIn("refunds take five working days", problems[0])

    def test_whitespace_case_and_curly_quotes_are_tolerated(self):
        sent = "Don't promise a date.\nCheck   the order."
        cited = Citation(section="x", quote="don’t promise a date. check the ORDER.")
        self.assertEqual(citation_problems(suggestion([cited]), sent), [])

    def test_headings_and_labels_fail(self):
        sent = "1. Shipping Issues\nApproach to solve:\n- Contact the courier now."
        for quote in ["Approach to solve:", "1. Shipping Issues", "the courier"]:
            with self.subTest(quote=quote):
                cited = Citation(section="1. Shipping Issues", quote=quote)
                problems = citation_problems(suggestion([cited]), sent)
                self.assertEqual(len(problems), 1)
                self.assertIn("heading or label", problems[0])
        cited = Citation(section="1. Shipping Issues", quote="Contact the courier now.")
        self.assertEqual(citation_problems(suggestion([cited]), sent), [])

    def test_no_citations_is_only_fine_when_escalating(self):
        self.assertEqual(len(citation_problems(suggestion([]), SENT)), 1)
        self.assertEqual(citation_problems(suggestion([], escalate=True), SENT), [])

    def test_no_citations_is_fine_when_asking_for_details(self):
        asking = suggestion([])
        asking.asks_for_details = True
        self.assertEqual(citation_problems(asking, SENT), [])

    def test_empty_quote_fails(self):
        self.assertEqual(
            len(
                citation_problems(suggestion([Citation(section="4", quote=" ")]), SENT)
            ),
            1,
        )


class ClaimTests(SimpleTestCase):
    def reply(self, text):
        return Suggestion(reply=text, steps=[], citations=[], needs_escalation=True)

    def test_claimed_actions_are_problems(self):
        problems = claim_problems(
            self.reply("I have checked with the courier and I've refunded you.")
        )
        self.assertEqual(len(problems), 2)
        self.assertIn("I have checked", problems[0])

    def test_future_actions_and_escalation_are_fine(self):
        self.assertEqual(
            claim_problems(
                self.reply("I will check with the courier. I have escalated this.")
            ),
            [],
        )

    def test_quality_problems_combine_both(self):
        cited = Citation(section="4", quote="not in the text")
        bad = Suggestion(
            reply="I have refunded you.",
            steps=[],
            citations=[cited],
            needs_escalation=False,
        )
        self.assertEqual(len(quality_problems(bad, SENT)), 2)

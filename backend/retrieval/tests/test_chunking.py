from pathlib import Path

from django.test import SimpleTestCase

from retrieval.chunking import estimate_tokens, heading_of, split_into_chunks

GUIDELINES = Path(__file__).resolve().parents[3] / "example_guidelines"


def section_headings(path):
    return [line for line in path.read_text().splitlines() if heading_of(line)]


class SampleFileTests(SimpleTestCase):
    def check_packed(self, name, expected_chunks):
        path = GUIDELINES / name
        chunks = split_into_chunks(path.read_text())
        self.assertEqual(len(chunks), expected_chunks)
        self.assertTrue(all(c.token_estimate <= 500 for c in chunks))
        self.assertEqual([c.position for c in chunks], list(range(expected_chunks)))
        # Every section heading appears once, in order, and no section is cut.
        joined = "; ".join(c.heading for c in chunks)
        self.assertEqual(joined.split("; "), section_headings(path))
        return chunks

    def test_bookstore_sections_are_packed_into_five_chunks(self):
        chunks = self.check_packed("inkwell_books_guidelines.txt", 5)
        self.assertTrue(
            chunks[0].text.startswith(
                "1. Shipping Delays and Lost Parcels\nApproach to solve:"
            )
        )
        self.assertIn("\n\n2. Wrong Item Delivered\n", chunks[0].text)

    def test_vpn_sections_are_packed_into_six_chunks(self):
        self.check_packed("cascade_vpn_guidelines.txt", 6)


class HeadingTests(SimpleTestCase):
    def test_heading_styles(self):
        cases = {
            "1. Shipping Issues": "1. Shipping Issues",
            "2.3 Refunds and Returns": "2.3 Refunds and Returns",
            "4) Billing": "4) Billing",
            "## Refunds": "Refunds",
            "REFUNDS AND RETURNS": "REFUNDS AND RETURNS",
        }
        for line, expected in cases.items():
            with self.subTest(line):
                self.assertEqual(heading_of(line), expected)

    def test_steps_and_sentences_are_not_headings(self):
        for line in [
            "1. Check the tracking number.",
            "Approach to solve:",
            "- Verify the order.",
            "Hello [Name],",
            "VPN",
            "x" * 120,
            "",
        ]:
            with self.subTest(line):
                self.assertIsNone(heading_of(line))

    def test_underlined_heading(self):
        text = "Refunds\n=======\nRefund within 30 days.\n\nShipping\n--------\nShip in 2 days."
        chunks = split_into_chunks(text, target_tokens=1)  # no packing
        self.assertEqual([c.heading for c in chunks], ["Refunds", "Shipping"])
        self.assertNotIn("===", chunks[0].text)

    def test_numbered_steps_stay_inside_their_section(self):
        text = "1. Shipping Issues\nApproach to solve:\n1. Check the tracking number.\n2. Call the courier."
        chunks = split_into_chunks(text)
        self.assertEqual(len(chunks), 1)
        self.assertIn("2. Call the courier.", chunks[0].text)

    def test_text_before_the_first_heading_is_the_introduction(self):
        chunks = split_into_chunks(
            "Be polite at all times.\n\n1. Billing\nRefund duplicates.", target_tokens=1
        )
        self.assertEqual([c.heading for c in chunks], ["Introduction", "1. Billing"])


class PackingTests(SimpleTestCase):
    def test_small_neighbouring_sections_share_a_chunk(self):
        chunks = split_into_chunks(
            "1. Billing\nRefund duplicates.\n\n2. Shipping\nShip in 2 days."
        )
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].heading, "1. Billing; 2. Shipping")
        self.assertEqual(
            chunks[0].text,
            "1. Billing\nRefund duplicates.\n\n2. Shipping\nShip in 2 days.",
        )

    def test_a_chunk_stops_before_going_over_the_target(self):
        body = "Explain the policy to the customer clearly. " * 20  # ~220 tokens
        text = "\n\n".join(f"{n}. Topic {n}\n{body}" for n in range(1, 6))
        chunks = split_into_chunks(text)
        self.assertEqual(
            [c.heading for c in chunks],
            ["1. Topic 1; 2. Topic 2", "3. Topic 3; 4. Topic 4", "5. Topic 5"],
        )
        self.assertTrue(all(c.token_estimate <= 500 for c in chunks))

    def test_parts_of_a_long_section_are_never_packed_with_neighbours(self):
        long_body = "\n\n".join(
            "Check the order history carefully. " * 30 for _ in range(6)
        )
        text = f"1. Billing\nRefund duplicates.\n\n2. Shipping\n{long_body}\n\n3. Refunds\nWithin 30 days."
        headings = [c.heading for c in split_into_chunks(text)]
        self.assertEqual(headings[0], "1. Billing")
        self.assertTrue(all("(part" in h for h in headings[1:-1]))
        self.assertEqual(headings[-1], "3. Refunds")


class SizeTests(SimpleTestCase):
    def long_text(self, paragraphs=40):
        sentence = (
            "Check the customer's order history and confirm the delivery address. "
        )
        return "\n\n".join(sentence * 6 for _ in range(paragraphs))

    def test_long_section_is_split_and_keeps_its_heading(self):
        chunks = split_into_chunks("1. Shipping Issues\n" + self.long_text())
        self.assertGreater(len(chunks), 1)
        total = len(chunks)
        self.assertEqual(chunks[0].heading, f"1. Shipping Issues (part 1 of {total})")
        self.assertTrue(all(c.token_estimate <= 600 for c in chunks))

    def test_split_pieces_overlap_with_the_previous_piece(self):
        chunks = split_into_chunks("1. Shipping Issues\n" + self.long_text())
        self.assertTrue(chunks[1].text.startswith("… "))
        overlap = chunks[1].text[2:].split("\n")[0]
        self.assertTrue(chunks[0].text.endswith(overlap))

    def test_file_without_headings_is_split_into_parts(self):
        chunks = split_into_chunks(self.long_text())
        self.assertGreater(len(chunks), 1)
        self.assertEqual(chunks[0].heading, "Part 1")
        self.assertTrue(all(c.token_estimate <= 600 for c in chunks))

    def test_one_huge_paragraph_is_split_by_sentences_then_words(self):
        chunks = split_into_chunks("word " * 5000)
        self.assertTrue(all(c.token_estimate <= 600 for c in chunks))
        # Every word appears once, apart from the overlap line at the start of each piece.
        words = chunks[0].text.count("word") + sum(
            c.text.split("\n", 1)[1].count("word") for c in chunks[1:]
        )
        self.assertEqual(words, 5000)

    def test_tiny_last_piece_is_merged(self):
        chunks = split_into_chunks("1. Billing\n" + self.long_text(8) + "\n\nThanks.")
        self.assertFalse(any(c.text.strip() == "Thanks." for c in chunks))

    def test_small_section_is_never_split(self):
        chunks = split_into_chunks(
            "1. Billing\nRefund duplicate charges within 5 days."
        )
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].heading, "1. Billing")


class CleanUpTests(SimpleTestCase):
    def test_line_endings_tabs_and_control_characters(self):
        chunks = split_into_chunks("1. Billing\r\n\tRefund\x07 duplicates.\r\n")
        self.assertEqual(chunks[0].text, "Refund duplicates.")

    def test_packing_can_be_turned_off(self):
        text = "1. One\nShort.\n\n2. Two\nShort.\n\n3. Three\nShort."
        self.assertEqual(len(split_into_chunks(text)), 1)
        chunks = split_into_chunks(text, pack_sections=False)
        self.assertEqual([c.heading for c in chunks], ["1. One", "2. Two", "3. Three"])

    def test_empty_text_gives_no_chunks(self):
        self.assertEqual(split_into_chunks("  \n\n "), [])

    def test_token_estimate_is_cautious(self):
        self.assertEqual(estimate_tokens("abcdefgh"), 2)
        self.assertEqual(estimate_tokens("abcdefghi"), 3)

import unittest
from datetime import datetime, timezone

from specialist import audit, parse_deadline


class SpecialistTests(unittest.TestCase):
    def test_pt_deadline_converts_to_bangladesh(self):
        deadline = parse_deadline("Deadline Dec 19, 2026 11:59 PM PT")
        self.assertIsNotNone(deadline)
        self.assertEqual(deadline.astimezone(timezone.utc).hour, 7)
        self.assertEqual(deadline.astimezone(timezone.utc).day, 20)

    def test_expected_value_and_gates(self):
        result = audit(
            "$1,500 cash pool, 2 winners, 200 entrants, free entry, "
            "6 hours work, deadline Dec 19, 2026 11:59 PM PT, bank transfer, peer feedback",
            now=datetime(2026, 12, 18, tzinfo=timezone.utc),
            fx_rate=120,
        )
        self.assertIn("20 Dec 2026, 01:59 PM Bangladesh time", result["text"])
        self.assertIn("expected value: $7.50", result["text"])
        self.assertIn("৳180,000", result["text"])
        self.assertIn("peer feedback/users", result["text"])

    def test_dangerous_claim_is_flagged(self):
        result = audit(
            "$500 token prize, deposit required, send seed phrase, deadline 2027-01-04 10:00 UTC",
            now=datetime(2026, 12, 18, tzinfo=timezone.utc),
            fx_rate=None,
        )
        self.assertIn("Never share a seed phrase", result["text"])
        self.assertLess(result["score"], 50)


if __name__ == "__main__":
    unittest.main(verbosity=2)

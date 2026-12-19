import json
from pathlib import Path
import subprocess
import sys
import unittest

from checker import check_answer, demo_cases, numbers


REFERENCE = (
    "Customers may return an item within 30 days. "
    "A receipt is required for all returns."
)
CHECKER = Path(__file__).resolve().parents[1] / "checker.py"


class GroundedCheckerTests(unittest.TestCase):
    def test_supported_claim(self):
        result = check_answer(REFERENCE, "Customers may return an item within 30 days.")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["verdict"], "supported")
        self.assertEqual(result[0]["evidence"], "Customers may return an item within 30 days.")

    def test_unsupported_claim(self):
        result = check_answer(REFERENCE, "Customers can return an item after 90 days.")
        self.assertEqual(result[0]["verdict"], "unsupported")

    def test_mixed_answer(self):
        result = check_answer(
            REFERENCE,
            "Customers may return an item within 30 days. Returns do not require a receipt."
        )
        self.assertEqual([item["verdict"] for item in result], ["supported", "unsupported"])

    def test_changed_policy_qualifiers(self):
        cases = [
            ("Employees may work remotely.", "Employees must work remotely."),
            ("Employees must work remotely.", "Employees may work remotely."),
            ("Customers may return an item within 30 days.",
             "Customers may return an item after 30 days."),
            ("Customers may return an item after 30 days.",
             "Customers may return an item within 30 days."),
            ("Customers may return an item within 30 days.",
             "Customers may return an item within 30 years."),
        ]
        for reference, answer in cases:
            with self.subTest(reference=reference, answer=answer):
                self.assertEqual(check_answer(reference, answer)[0]["verdict"], "unsupported")

    def test_negation_scope_not_collapsed_to_boolean(self):
        reference = "Returns are not accepted without a receipt."
        answer = "Returns are accepted without a receipt."
        self.assertEqual(check_answer(reference, answer)[0]["verdict"], "unsupported")
        self.assertEqual(check_answer(answer, reference)[0]["verdict"], "unsupported")
        self.assertEqual(check_answer(reference, reference)[0]["verdict"], "supported")

    def test_contractions_and_curly_apostrophes(self):
        for contraction in ("can't", "can\u2019t", "cannot", "don't", "don\u2019t"):
            with self.subTest(contraction=contraction):
                result = check_answer("Customers can return items.", f"Customers {contraction} return items.")
                self.assertEqual(result[0]["verdict"], "unsupported")
        self.assertEqual(
            check_answer("Customers cannot return items.", "Customers can't return items.")[0]["verdict"],
            "supported"
        )

    def test_compound_claim_is_partial(self):
        result = check_answer(
            REFERENCE,
            "Customers may return an item within 30 days and receive free shipping."
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["verdict"], "partial")
        self.assertIn("full claim is not established", result[0]["reason"])

    def test_compound_with_new_number_is_partial(self):
        result = check_answer(
            REFERENCE,
            "Customers may return an item within 30 days and receive a refund within 7 days."
        )
        self.assertEqual(result[0]["verdict"], "partial")

    def test_compound_with_new_obligation_is_partial(self):
        result = check_answer(
            "Employees may work remotely.",
            "Employees may work remotely and must attend weekly meetings."
        )
        self.assertEqual(result[0]["verdict"], "partial")

    def test_long_evidence_does_not_bypass_conflicts(self):
        context = " during processing inspection review verification assessment and documentation"
        cases = [
            ("Returns are not accepted without a receipt" + context + ".",
             "Returns are accepted without a receipt."),
            ("The restocking fee is 10%" + context + ".", "The fee is 10."),
        ]
        for reference, answer in cases:
            with self.subTest(answer=answer):
                self.assertEqual(check_answer(reference, answer)[0]["verdict"], "unsupported")

    def test_fully_supported_compound_claim(self):
        text = "Customers may return an item within 30 days and receive free shipping."
        self.assertEqual(check_answer(text, text)[0]["verdict"], "supported")

    def test_semicolon_separates_claims(self):
        result = check_answer(REFERENCE, "Customers may return an item within 30 days; shipping is free.")
        self.assertEqual([item["verdict"] for item in result], ["supported", "unsupported"])

    def test_numeric_subset_is_supported(self):
        reference = "Returns are accepted within 30 days and refunds arrive within 7 days."
        for answer in ("Returns are accepted within 30 days.", "Refunds arrive within 7 days."):
            with self.subTest(answer=answer):
                self.assertEqual(check_answer(reference, answer)[0]["verdict"], "supported")

    def test_numeric_mismatch_is_unsupported(self):
        reference = "Returns are accepted within 30 days and refunds arrive within 7 days."
        self.assertEqual(
            check_answer(reference, "Returns are accepted within 90 days.")[0]["verdict"],
            "unsupported"
        )

    def test_numeric_units_are_preserved(self):
        self.assertEqual(numbers("10%, 30 days, 2 years, 4"),
                         {("10", "%"), ("30", "day"), ("2", "year"), ("4", "")})
        self.assertEqual(numbers("10 percent, 1 day, 1 year"),
                         {("10", "%"), ("1", "day"), ("1", "year")})

    def test_percentage_mismatch_is_unsupported(self):
        for answer in ("The restocking fee is 10.", "The restocking fee is 20%."):
            with self.subTest(answer=answer):
                self.assertEqual(
                    check_answer("The restocking fee is 10%.", answer)[0]["verdict"], "unsupported"
                )

    def test_new_numeric_detail_is_not_supported(self):
        self.assertEqual(
            check_answer("Customers may return items.", "Customers may return items within 30 days.")[0]["verdict"],
            "unsupported"
        )

    def test_unrelated_claim(self):
        result = check_answer(REFERENCE, "Shipping is free worldwide.")
        self.assertEqual(result[0]["verdict"], "unsupported")
        self.assertIsNone(result[0]["evidence"])

    def test_blank_input_is_rejected(self):
        for reference, answer in (("", "Answer."), (" \t\n", "Answer."),
                                  (REFERENCE, ""), (REFERENCE, " \t\n"), (REFERENCE, "-")):
            with self.subTest(reference=reference, answer=answer):
                with self.assertRaises(ValueError):
                    check_answer(reference, answer)

    def test_demo_verdicts(self):
        expected = {
            "supported": ["supported"], "unsupported": ["unsupported"],
            "partial": ["partial"], "mixed": ["supported", "unsupported"],
        }
        for case in demo_cases():
            with self.subTest(case=case["name"]):
                result = check_answer(case["reference"], case["answer"])
                self.assertEqual([item["verdict"] for item in result], expected[case["name"]])


class CommandLineTests(unittest.TestCase):
    def test_json_output(self):
        result = subprocess.run(
            [sys.executable, "-B", str(CHECKER), "--reference", REFERENCE,
             "--answer", "Customers may return an item within 30 days."],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)[0]["verdict"], "supported")
        self.assertEqual(result.stderr, "")

    def test_invalid_arguments(self):
        cases = [[], ["--reference", REFERENCE],
                 ["--reference", " \t", "--answer", "An answer."],
                 ["--reference", REFERENCE, "--answer", " \n"]]
        for args in cases:
            with self.subTest(args=args):
                result = subprocess.run(
                    [sys.executable, "-B", str(CHECKER), *args], capture_output=True, text=True
                )
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("error:", result.stderr)
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()

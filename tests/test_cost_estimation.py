"""Cost projections must not turn missing prices into a fake $0."""
import unittest

from scripts.eval.estimate_costs import cost_table, summarize_calls


class CostEstimationTests(unittest.TestCase):
    def setUp(self):
        self.measured = summarize_calls([
            {"ok": True, "prompt_tok": 100, "compl_tok": 50, "sec": 2.0},
            {"ok": True, "prompt_tok": 300, "compl_tok": 150, "sec": 4.0},
            {"ok": False, "error": "429 rate limited"},
        ])

    def test_unknown_prices_produce_null_not_zero_cost(self):
        result = cost_table(self.measured, case_count=2)
        self.assertEqual(result["price_mode"], "not_provided")
        self.assertIsNone(result["measured_per_call"]["cost_usd"])
        self.assertIsNone(result["measured_live_run_cost_usd"])
        self.assertIsNone(result["projected_per_1000_questions"]["nominal_5_calls"]["cost_usd"])
        self.assertEqual(result["nominal_per_question"]["calls"], 5)
        self.assertEqual(result["budget_per_question_if_full_batch"]["calls"], 3)
        self.assertEqual(result["hard_cap_per_question_if_single_run"]["calls"], 24)
        self.assertAlmostEqual(result["observed_sample_average_per_case"]["calls_per_case"], 1.5)

    def test_supplied_prices_calculate_cost(self):
        result = cost_table(self.measured, case_count=2, price_in=2.0, price_out=4.0)
        self.assertEqual(result["price_mode"], "provided")
        # Mean call: 200 input + 100 output tokens.
        self.assertAlmostEqual(result["measured_per_call"]["cost_usd"], 0.0008)
        self.assertIsNotNone(result["measured_live_run_cost_usd"])

    def test_429_failures_are_counted_without_inventing_tokens(self):
        self.assertEqual(self.measured["calls_total"], 3)
        self.assertEqual(self.measured["calls_ok"], 2)
        self.assertEqual(self.measured["calls_failed"], 1)
        self.assertAlmostEqual(self.measured["failure_rate"], 1 / 3, places=4)
        self.assertEqual(self.measured["tokens_total"], 600)


if __name__ == "__main__":
    unittest.main()

from scripts.eval.estimate_costs import cost_table


def _measured():
    return {
        "prompt_tokens": {"mean": 2573.0, "sum": 573828},
        "completion_tokens": {"mean": 561.0, "sum": 125081},
    }


def test_missing_prices_do_not_report_zero_usd():
    result = cost_table(_measured(), None, None)
    assert result["price_inputs_set"] is False
    assert result["measured_per_call"]["cost_usd"] is None
    assert result["projected_per_question_worst_case"]["cost_usd"] is None
    assert result["projected_per_1000_questions_worst_case_usd"] is None
    assert result["measured_live_run_cost_usd"] is None


def test_cost_formula_uses_per_million_token_prices():
    result = cost_table(_measured(), 2.0, 4.0)
    assert result["price_inputs_set"] is True
    assert result["measured_per_call"]["cost_usd"] == 0.00739
    assert result["projected_per_1000_questions_worst_case_usd"] == 36.95

"""postings_behind must come from code, not from the LLM's claim."""
from scout.analysis import confidence, evidence_count

A = {"n_analysed": 96,
     "salary": {"n_disclosed": 19},
     "skills": [{"skill": "ai", "postings": 7}, {"skill": "c++", "postings": 6},
                {"skill": "postgresql", "postings": 4}]}


def test_demand_uses_postings_analysed():
    assert evidence_count("demand", [], 5, A) == 96


def test_salary_uses_disclosed_count_not_llm_claim():
    n = evidence_count("salary", [], 96, A)   # the LLM claimed all 96 postings
    assert n == 19 and confidence(n) == "Medium"


def test_skills_use_weakest_named_skill_and_merge_variants():
    assert evidence_count("skills", ["AI", "C++"], 96, A) == 6
    assert evidence_count("skills", ["Postgres"], 96, A) == 4      # alias -> postgresql
    n = evidence_count("skills", ["ai"], 96, A)
    assert n == 7 and confidence(n) == "Low"


def test_unlisted_skill_is_capped_by_smallest_top_skill():
    assert evidence_count("skills", ["rust"], 96, A) == 4


def test_other_trusts_llm_but_caps_at_postings_analysed():
    assert evidence_count("other", [], 500, A) == 96
    assert evidence_count("other", [], -3, A) == 0

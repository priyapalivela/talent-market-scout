"""Offline tests: LLM and jobs API are stubbed, so these check graph wiring, pause/resume and retries."""
import re
import uuid
import pytest
from langchain_core.messages import AIMessage
from langgraph.types import Command

from scout import llm as L, tools
from scout.graph import build_graph
from scout.schemas import *


class FakeLLM:
    def with_structured_output(self, schema):
        return _Struct(schema)

    def bind_tools(self, _):
        class T:
            def invoke(self, msgs):
                import json
                plan = json.loads(msgs[1].content.split("\nUse pages")[0])
                return AIMessage(content="", tool_calls=[
                    {"name": "search_jobs", "id": f"t{i}", "args": {"country": plan["country"], "what": v,
                     "where": plan["where"], "max_days_old": plan["max_days_old"], "pages": 1}}
                    for i, v in enumerate(plan["title_variants"])])
        return T()


class _Struct:
    def __init__(self, schema): self.s = schema

    def invoke(self, msgs):
        text = msgs[-1].content
        n = self.s.__name__
        if n == "HiringRequest":
            if "Clarifications" in text:
                return HiringRequest(role="Software Engineer", location="Austin, Texas", is_clear=True)
            if "Engineer, Texas" in text:
                return HiringRequest(role="Engineer", location="Texas", is_clear=False,
                                     questions=["What kind of engineer?", "Whole state or one city?"])
            return HiringRequest(role="Data Analyst", location="Bangalore", is_clear=True)
        if n == "SearchPlan":
            return SearchPlan(country="in", title_variants=["Data Analyst", "Business Analyst"], where="Bangalore")
        if n == "SkillBatch":
            ids = re.findall(r"^\[(\w+)\]", text, re.M)
            return SkillBatch(postings=[PostingSkills(id=i, skills=["Postgres", "PostgreSQL", "Python"]) for i in ids])
        if n == "BriefDraft":
            return BriefDraft(summary="s", insights=[InsightDraft(finding="f", postings_behind=40)],
                              job_title="Data Analyst", outlook=Outlook(rating="Competitive", reason="r"))


def fake_pages(count_by_call):
    calls = {"n": 0}

    def _f(country, page, params):
        calls["n"] += 1
        k = count_by_call(calls["n"])
        return {"results": [{"id": f"{calls['n']}x{i}", "title": f"{params['what']} {i}",
                             "company": {"display_name": f"Co{i % 7}"}, "location": {"display_name": "X"},
                             "salary_min": 600000 + i * 1000, "salary_max": 800000, "salary_is_predicted": "0",
                             "created": "2026-12-10T00:00:00Z", "description": "sql python"} for i in range(k)]}
    return _f


@pytest.fixture(autouse=True)
def stubs(monkeypatch):
    monkeypatch.setattr(L, "get_llm", lambda: FakeLLM())
    monkeypatch.setenv("ADZUNA_APP_ID", "x"); monkeypatch.setenv("ADZUNA_APP_KEY", "y")


def cfg(): return {"configurable": {"thread_id": str(uuid.uuid4())}}


def test_clear_request_skips_pause(monkeypatch):
    monkeypatch.setattr(tools, "_fetch_page", fake_pages(lambda n: 30))
    r = build_graph().invoke({"request": "Data Analyst, Bangalore"}, cfg())
    assert "__interrupt__" not in r and r["brief"]["run_notes"]["search_retries"] == 0
    assert r["brief"]["recommendations"]["top_skills"][0] in ("postgresql", "python")
    assert r["analysis"]["skills"][0]["postings"] == r["analysis"]["n_analysed"]  # once per posting, variants merged


def test_ambiguous_pauses_and_resumes(monkeypatch):
    monkeypatch.setattr(tools, "_fetch_page", fake_pages(lambda n: 30))
    g, c = build_graph(), cfg()
    r = g.invoke({"request": "Engineer, Texas"}, c)
    assert len(r["__interrupt__"][0].value["questions"]) == 2
    r = g.invoke(Command(resume=["software", "Austin"]), c)
    assert r["brief"]["role"] == "Software Engineer"
    assert r["brief"]["run_notes"]["answers_given"] == ["software", "Austin"]


def test_sparse_results_retry_twice_then_continue(monkeypatch):
    monkeypatch.setattr(tools, "_fetch_page", fake_pages(lambda n: 3))
    r = build_graph().invoke({"request": "Data Analyst, Bangalore"}, cfg())
    assert r["retries"] == 2 and "brief" in r
    assert any("directional" in n for n in r["brief"]["run_notes"]["assumptions"])


def test_api_failure_does_not_crash(monkeypatch):
    def boom(*a, **k): raise RuntimeError("HTTP 429")
    monkeypatch.setattr(tools, "_fetch_page", boom)
    r = build_graph().invoke({"request": "Data Analyst, Bangalore"}, cfg())
    assert "brief" in r and any("Jobs API issue" in n for n in r["notes"])

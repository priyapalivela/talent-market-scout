import json
import os
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import interrupt

from . import llm as L
from .analysis import confidence, count_skills, demand_stats, evidence_count, norm_skill, salary_stats
from .schemas import (Brief, BriefDraft, HiringRequest, Insight, InsightDraft, Outlook,
                      Recommendation, RunNotes, SearchPlan, SkillBatch)
from .state import ScoutState
from .tools import search_jobs

MIN_POSTINGS = int(os.getenv("MIN_POSTINGS", 25))
MAX_RETRIES = 2
MAX_ANALYSE = int(os.getenv("MAX_ANALYSE", 300))
BATCH_SIZE = int(os.getenv("BATCH_SIZE", 40))
CURRENCY = {"in": "INR", "us": "USD", "gb": "GBP", "au": "AUD", "ca": "CAD", "de": "EUR",
            "fr": "EUR", "nl": "EUR", "sg": "SGD"}


# ---------- Step 1: intake (+ clarity check) ----------
def intake(state: ScoutState) -> dict:
    req = L.structured(
        HiringRequest,
        "Extract a hiring request. Mark is_clear=true ONLY if the role is a specific job title "
        "(not a broad family like just 'Engineer') AND the location is specific enough to search "
        "(a city, or a state/country that is unambiguous). Otherwise is_clear=false and write 1-3 "
        "short targeted questions (e.g. which kind of engineer? whole state or a city?).",
        state["request"])
    h = req.model_dump()
    h["questions"] = h["questions"][:3]
    if not h["role"].strip() or not h["location"].strip():  # code-level guard on the LLM's decision
        h["is_clear"] = False
        if not h["questions"]:
            h["questions"] = ["Which role are you hiring for, and in which location?"]
    return {"hiring": h, "questions": h["questions"], "retries": 0, "postings": []}


def route_after_intake(state: ScoutState) -> str:
    return "plan" if state["hiring"]["is_clear"] else "clarify"


# ---------- Step 2: human-in-the-loop pause ----------
def clarify(state: ScoutState) -> dict:
    # Execution stops here. The value passed to Command(resume=...) is returned by interrupt().
    answers = interrupt({"questions": state["questions"]})
    if isinstance(answers, str):
        answers = [answers]
    qa = "\n".join(f"Q: {q}\nA: {a}" for q, a in zip(state["questions"], answers))
    req = L.structured(
        HiringRequest,
        "Update the hiring request using the user's answers. If an answer is vague, make a sensible "
        "assumption and set is_clear=true. Always return a role and location.",
        f"Original request: {state['request']}\n\nClarifications:\n{qa}")
    h = req.model_dump()
    notes = []
    if not h["role"].strip() or not h["location"].strip():
        notes.append("Answers were too vague to pin down role/location; fell back to the original request text.")
        h["role"] = h["role"] or state["hiring"]["role"] or state["request"]
        h["location"] = h["location"] or state["hiring"]["location"]
    h["is_clear"] = True
    return {"hiring": h, "answers": answers, "notes": notes}


# ---------- Step 3: plan, fetch, enough?, broaden ----------
def plan_search(state: ScoutState) -> dict:
    h = state["hiring"]
    plan = L.structured(
        SearchPlan,
        "Draft a job-postings search plan for the Adzuna API. Choose the country code from the "
        "location, 2-4 title variants (real job titles), the location string, max_days_old=30 and "
        "target_postings=100. Don't include seniority words in titles unless requested.",
        json.dumps(h))
    p = plan.model_dump()
    p["country"] = p["country"].lower().strip()
    return {"plan": p}


def fetch_postings(state: ScoutState) -> dict:
    p = state["plan"]
    pages = min(4, max(1, -(-p["target_postings"] // 50)))
    model = L.get_llm().bind_tools([search_jobs])
    msg = model.invoke([
        SystemMessage(content="You gather job postings. Call the search_jobs tool once per title "
                              "variant in the plan, using the plan's country, location and max_days_old."),
        HumanMessage(content=json.dumps(p) + f"\nUse pages={pages}.")])
    calls = list(getattr(msg, "tool_calls", []) or [])
    notes = []
    if not calls:  # model skipped tools: fall back to executing the plan directly
        notes.append("Model made no tool calls; ran the search plan directly.")
        calls = [{"args": {"country": p["country"], "what": v, "where": p["where"],
                           "max_days_old": p["max_days_old"], "pages": pages}} for v in p["title_variants"]]
    seen = {_key(x) for x in state.get("postings", [])}
    merged = list(state.get("postings", []))
    for c in calls:
        res = search_jobs.invoke(c["args"])
        if res.get("error"):
            notes.append(f"Jobs API issue: {res['error']}")
        for post in res["postings"]:
            k = _key(post)
            if k not in seen and _relevant(post, p["title_variants"]):
                seen.add(k)
                merged.append(post)
    return {"postings": merged, "notes": notes}


def _key(p):
    return (p["title"].lower().strip(), p["company"].lower().strip(), p["location"].lower().strip())


STOP = {"and", "the", "for", "senior", "junior", "lead", "sr", "jr", "of", "in"}


def _relevant(post, variants) -> bool:
    toks = {w for v in variants for w in v.lower().split() if len(w) > 2 and w not in STOP}
    return not toks or any(t in post["title"].lower() for t in toks)


def route_after_fetch(state: ScoutState) -> str:
    if len(state["postings"]) < MIN_POSTINGS and state.get("retries", 0) < MAX_RETRIES:
        return "broaden"
    return "analyse"


def broaden(state: ScoutState) -> dict:
    """Retry 1: longer window. Retry 2: longer window + whole country."""
    r = state.get("retries", 0) + 1
    p = dict(state["plan"])
    p["max_days_old"] = 60 if r == 1 else 90
    msg = f"Only {len(state['postings'])} postings found; broadened search (retry {r}): last {p['max_days_old']} days"
    if r == 2:
        msg += f", dropped location '{p['where']}' (whole country)"
        p["where"] = ""
    return {"plan": p, "retries": r, "notes": [msg]}


# ---------- Step 4: analyse ----------
def analyse(state: ScoutState) -> dict:
    posts = state["postings"]
    use = posts[:MAX_ANALYSE]
    notes = []
    if len(posts) > MAX_ANALYSE:
        notes.append(f"{len(posts)} postings found; analysed the first {MAX_ANALYSE} to bound cost.")
    if len(posts) < MIN_POSTINGS:
        notes.append(f"Only {len(posts)} relevant postings after {state.get('retries', 0)} retries; "
                     "continued with what was available. Treat findings as directional.")
    per_posting: dict[str, list[str]] = {}
    failed = 0
    for i in range(0, len(use), BATCH_SIZE):
        batch = use[i:i + BATCH_SIZE]
        text = "\n".join(f"[{p['id']}] {p['title']} @ {p['company']}: {p['description'][:500]}" for p in batch)
        try:
            out = L.structured(SkillBatch,
                               "For each posting, list the concrete skills, tools and technologies it "
                               "asks for (not soft skills). Return one entry per posting id.", text)
            per_posting.update({x.id: x.skills for x in out.postings})
        except Exception as e:
            failed += 1
            notes.append(f"Skill extraction failed for batch {i // BATCH_SIZE + 1}: {e}")
    country = state["plan"]["country"]
    analysis = {"demand": demand_stats(use), "salary": salary_stats(use),
                "skills": count_skills(per_posting), "skills_postings_covered": len(per_posting),
                "n_analysed": len(use), "batches_failed": failed, "currency": CURRENCY.get(country, "")}
    return {"analysis": analysis, "notes": notes}


# ---------- Step 5: brief ----------
def write_brief(state: ScoutState) -> dict:
    a, h = state["analysis"], state["hiring"]
    notes = []
    try:
        draft = L.structured(
            BriefDraft,
            "You write a talent market brief for a recruitment marketing CSM. Use ONLY the numbers in "
            "the stats JSON; never invent figures. Produce: a 2-3 sentence summary; 3-5 insights "
            "(demand, compensation, skills). For each insight set topic to demand, salary, skills or "
            "other, and for skills insights list the skill names in skills. Code attaches the real "
            "evidence count, so do not claim a posting count that the stats do not support: salary "
            "figures rest on salary.n_disclosed postings, not on all postings, and skill counts rest "
            "on the postings naming that skill. Also give a suggested job title; and a hiring outlook (Favourable = plenty of talent "
            "vs demand; Competitive = many employers chasing the same profile; Hard to fill = scarce "
            "talent or high demand) with a one-line reason. State salary periods and currency.",
            json.dumps({"request": h, "stats": a, "extra_notes": state.get("notes", [])}))
    except Exception as e:
        notes.append(f"Brief LLM failed ({e}); produced a minimal brief from computed stats.")
        draft = _fallback_draft(h, a)
    cur, sal = a["currency"], a["salary"]
    band = (f"{cur} {sal['p25']:,}-{sal['p75']:,} per year (middle 50%, median {sal['median']:,}; "
            f"{sal['n_disclosed']} postings disclose pay)" if sal["p25"] else
            "Not enough disclosed salaries to recommend a band")
    insights = []
    for i in draft.insights:  # evidence count comes from code, not from the LLM's claim
        n = evidence_count(i.topic, i.skills, i.postings_behind, a)
        insights.append(Insight(finding=i.finding, postings_behind=n, confidence=confidence(n)))
    all_notes = state.get("notes", []) + notes
    if h.get("currency") and h["currency"].upper() != cur:
        all_notes.append(f"User asked for {h['currency']}; figures are in {cur or 'local currency'} (no FX conversion).")
    brief = Brief(
        role=h["role"], location=h["location"], summary=draft.summary, insights=insights,
        recommendations=Recommendation(job_title=draft.job_title, salary_band=band,
                                       top_skills=[s["skill"] for s in a["skills"][:6]]),
        hiring_outlook=draft.outlook,
        run_notes=RunNotes(questions_asked=state.get("questions", []) if state.get("answers") else [],
                           answers_given=state.get("answers", []), postings_fetched=len(state["postings"]),
                           postings_analysed=a["n_analysed"], search_retries=state.get("retries", 0),
                           assumptions=all_notes))
    return {"brief": brief.model_dump()}


def _fallback_draft(h, a) -> BriefDraft:
    n = a["n_analysed"]
    return BriefDraft(
        summary=f"{n} postings analysed for {h['role']} in {h['location']}.",
        insights=[InsightDraft(finding=f"{n} relevant postings found.", topic="demand", postings_behind=n)],
        job_title=h["role"],
        outlook=Outlook(rating="Competitive", reason="Default rating: the model could not produce one."))

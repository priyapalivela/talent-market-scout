def to_markdown(b: dict) -> str:
    r, n = b["recommendations"], b["run_notes"]
    L = [f"# Talent Market Brief: {b['role']}, {b['location']}", "", "## Summary", b["summary"], "",
         "## Insights"]
    L += [f"- **[{i['confidence']}]** {i['finding']} _(based on {i['postings_behind']} postings)_" for i in b["insights"]]
    L += ["", "## Recommendations", f"- **Job title:** {r['job_title']}", f"- **Salary band:** {r['salary_band']}",
          f"- **Lead the JD with:** {', '.join(r['top_skills']) or 'n/a'}", "", "## Hiring outlook",
          f"**{b['hiring_outlook']['rating']}**: {b['hiring_outlook']['reason']}", "", "## Run notes",
          f"- Postings fetched: {n['postings_fetched']}; analysed: {n['postings_analysed']}; search retries: {n['search_retries']}"]
    for q, a in zip(n["questions_asked"], n["answers_given"]):
        L.append(f"- Asked: {q} -> Answered: {a}")
    L += [f"- Note: {x}" for x in n["assumptions"]]
    return "\n".join(L) + "\n"

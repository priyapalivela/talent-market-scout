"""Deterministic maths. The LLM never computes a number: code does, so every figure traces to postings."""
import re
import statistics
from collections import Counter
from datetime import datetime, timezone

ALIASES = {
    "postgres": "postgresql", "postgre sql": "postgresql", "js": "javascript", "node": "node.js",
    "nodejs": "node.js", "ms excel": "excel", "microsoft excel": "excel", "powerbi": "power bi",
    "ml": "machine learning", "k8s": "kubernetes", "amazon web services": "aws", "aws cloud": "aws",
    "gcp": "google cloud", "tensor flow": "tensorflow", "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn", "golang": "go", "reactjs": "react", "react.js": "react",
    "mssql": "sql server", "ms sql server": "sql server", "tableau desktop": "tableau",
}


def norm_skill(s: str) -> str:
    s = re.sub(r"\s+", " ", s.strip().lower().replace("_", " "))
    return ALIASES.get(s, s)


def count_skills(per_posting: dict[str, list[str]], top_n: int = 10) -> list[dict]:
    """Count each skill once per posting (set), after merging spelling variants."""
    c = Counter()
    for skills in per_posting.values():
        c.update({norm_skill(s) for s in skills if s.strip()})
    n = max(len(per_posting), 1)
    return [{"skill": k, "postings": v, "share": round(v / n, 2)} for k, v in c.most_common(top_n)]


def annualise(value: float) -> tuple[float, bool]:
    """Values under 500 are treated as hourly rates (x2080 hours). Returns (annual, was_hourly)."""
    return (value * 2080, True) if value < 500 else (value, False)


def salary_stats(postings: list[dict]) -> dict:
    vals, hourly = [], 0
    for p in postings:
        if p.get("salary_predicted"):  # Adzuna's own estimate, not a disclosed salary
            continue
        parts = [v for v in (p.get("salary_min"), p.get("salary_max")) if v]
        if not parts:
            continue
        mid, was_hourly = annualise(sum(parts) / len(parts))
        hourly += was_hourly
        vals.append(mid)
    if len(vals) >= 5:  # drop obvious data errors (>5x or <1/5 of median)
        med = statistics.median(vals)
        vals = [v for v in vals if med / 5 <= v <= med * 5]
    total = max(len(postings), 1)
    out = {"n_disclosed": len(vals), "n_total": len(postings),
           "disclosure_share": round(len(vals) / total, 2), "converted_from_hourly": hourly,
           "median": None, "p25": None, "p75": None, "min": None, "max": None}
    if vals:
        out["median"] = round(statistics.median(vals))
        out["min"], out["max"] = round(min(vals)), round(max(vals))
        if len(vals) >= 4:
            q = statistics.quantiles(vals, n=4)
            out["p25"], out["p75"] = round(q[0]), round(q[2])
    return out


def demand_stats(postings: list[dict]) -> dict:
    now, ages = datetime.now(timezone.utc), []
    for p in postings:
        try:
            ages.append((now - datetime.fromisoformat(p["created"].replace("Z", "+00:00"))).days)
        except Exception:
            pass
    employers = Counter(p["company"] for p in postings if p.get("company") != "Unknown")
    return {"n_postings": len(postings),
            "median_age_days": statistics.median(ages) if ages else None,
            "share_last_14_days": round(sum(a <= 14 for a in ages) / len(ages), 2) if ages else None,
            "top_employers": [{"employer": k, "postings": v} for k, v in employers.most_common(5)],
            "distinct_employers": len(employers)}


def confidence(n: int) -> str:
    """High: >=30 postings (stable median/shares). Medium: 10-29. Low: <10 (directional only)."""
    return "High" if n >= 30 else "Medium" if n >= 10 else "Low"


def evidence_count(topic: str, skills: list[str], claimed: int, a: dict) -> int:
    """Postings that actually carry the evidence for an insight, computed from the stats.

    The LLM's own count is only trusted for topic='other', and is capped at the postings analysed.
    demand -> postings analysed; salary -> postings with disclosed pay;
    skills -> postings naming the (weakest) skill the finding is about.
    """
    n = a["n_analysed"]
    if topic == "demand":
        return n
    if topic == "salary":
        return a["salary"]["n_disclosed"]
    if topic == "skills":
        counts = {s["skill"]: s["postings"] for s in a["skills"]}
        named = [counts[norm_skill(k)] for k in skills if norm_skill(k) in counts]
        if named:
            return min(named)
        # skill not in the top list: it has at most as many postings as the smallest top skill
        return min(claimed, min(counts.values())) if counts else 0
    return max(0, min(claimed, n))

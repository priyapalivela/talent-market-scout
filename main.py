"""CLI: python main.py "Data Analyst, Bangalore" [--out samples/clear]"""
import argparse
import json
import os
import uuid
from pathlib import Path

from langgraph.types import Command

from scout.graph import build_graph
from scout.render import to_markdown


def run(request: str, ask=input) -> dict:
    graph = build_graph()
    cfg = {"configurable": {"thread_id": str(uuid.uuid4())}}  # same thread_id => resume same run
    result = graph.invoke({"request": request}, cfg)
    while result.get("__interrupt__"):
        questions = result["__interrupt__"][0].value["questions"]
        print("\nI need a bit more detail:")
        answers = [ask(f"  {i}. {q}\n     > ") for i, q in enumerate(questions, 1)]
        result = graph.invoke(Command(resume=answers), cfg)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("request")
    ap.add_argument("--out", help="folder to save brief.json / brief.md / questions.json")
    args = ap.parse_args()
    res = run(args.request)
    md = to_markdown(res["brief"])
    print("\n" + md)
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "brief.json").write_text(json.dumps(res["brief"], indent=2))
        (out / "brief.md").write_text(md)
        qa = [{"question": q, "answer": a} for q, a in zip(res.get("questions", []), res.get("answers", []))]
        (out / "questions.json").write_text(json.dumps(qa, indent=2))

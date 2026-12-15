import operator
from typing import Annotated, TypedDict


class ScoutState(TypedDict, total=False):
    request: str                              # raw text from the user
    hiring: dict                              # HiringRequest as dict (role, location, is_clear, ...)
    questions: list[str]                      # clarifying questions shown at the pause
    answers: list[str]                        # user's answers (from Command(resume=...))
    plan: dict                                # SearchPlan as dict
    postings: list[dict]                      # deduped postings, accumulated across retries
    retries: int                              # how many times we broadened the search
    analysis: dict                            # computed stats (demand, salary, skills)
    brief: dict                               # final Brief as dict
    notes: Annotated[list[str], operator.add]  # assumptions / warnings; reducer appends

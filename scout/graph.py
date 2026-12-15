from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from .nodes import (analyse, broaden, clarify, fetch_postings, intake, plan_search,
                    route_after_fetch, route_after_intake, write_brief)
from .state import ScoutState


def build_graph(checkpointer=None):
    g = StateGraph(ScoutState)
    for name, fn in [("intake", intake), ("clarify", clarify), ("plan", plan_search),
                     ("fetch", fetch_postings), ("broaden", broaden), ("analyse", analyse),
                     ("write_brief", write_brief)]:
        g.add_node(name, fn)
    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", route_after_intake, {"clarify": "clarify", "plan": "plan"})  # decision 1
    g.add_edge("clarify", "plan")
    g.add_edge("plan", "fetch")
    g.add_conditional_edges("fetch", route_after_fetch, {"broaden": "broaden", "analyse": "analyse"})  # decision 2
    g.add_edge("broaden", "fetch")
    g.add_edge("analyse", "write_brief")
    g.add_edge("write_brief", END)
    return g.compile(checkpointer=checkpointer or MemorySaver())

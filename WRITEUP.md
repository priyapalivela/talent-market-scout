# Talent Market Scout: write-up

## Architecture
A LangGraph `StateGraph` with a typed `ScoutState` (request, hiring, questions, answers, plan, postings, retries,
analysis, brief, notes). Seven nodes: intake, clarify, plan, fetch, broaden, analyse, write_brief. Both routing
decisions are conditional edges in the graph: `intake -> clarify | plan` and `fetch -> broaden | analyse`.
`notes` uses an append reducer so any node can record assumptions. I split work by who is reliable at what:
the LLM understands text (intake, planning, skill extraction, narrative); Python does all counting and statistics
(salary quartiles, employer counts, skill counts, confidence tags), so every number traces to postings.

## Human-in-the-loop
`intake` decides if role and location are specific. If not, `clarify` calls `interrupt()` with 1-3 questions; the
checkpointer (MemorySaver) saves state under a `thread_id`. The CLI collects answers and calls
`invoke(Command(resume=answers), same_thread)`. The node restarts, `interrupt()` returns the answers, the request is
re-parsed with them, and the run continues to `plan`. Vague answers do not loop: the agent assumes and notes it.

## Failure modes (honest)
- Skill counts come from truncated Adzuna snippets, so they miss skills mentioned deeper in the full ad.
- Hourly/annual detection is a magnitude heuristic; a low annual figure could be misread as hourly.
- Title-keyword relevance filtering can drop valid titles or keep loosely related ones.
- Broadening to the whole country changes the market; it is flagged in run notes but a brief mixing both is imperfect.
- The hiring outlook is an LLM judgement from supply/demand-style stats I do not have (no candidate-side data).
- Tested offline with stubs; live-run quality depends on the model and Adzuna coverage (weaker for small locations).

## What's next
Second pause to approve/edit the search plan; parallel batch analysis with `Send`; full descriptions via page
fetch where terms allow; an eval set for skill extraction and regression checks across prompt/model changes;
a small web UI and deployment; a LangGraph Store for remembering currency/preferences; prompt caching and a
cheaper model for batch extraction.

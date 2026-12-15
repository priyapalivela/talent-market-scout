# \# Talent Market Scout Agent



# A human-in-the-loop LangGraph agent that turns a hiring request (e.g. \*"Data Analyst, Bangalore"\*) into an evidence-backed talent market brief covering demand, pay, skills and hiring outlook, using real \[Adzuna](https://developer.adzuna.com/) job postings.



# \## How it works



# ```

# START → intake ──clear──→ plan → fetch ──enough──→ analyse → write\_brief → END

# &#x20;          │                       ▲  └─too few (max 2)─→ broaden ─┘

# &#x20;          └──unclear──→ clarify (interrupt) ──→ plan

# ```



# | Piece | Location | Role |

# |---|---|---|

# | State | `scout/state.py` | Typed `ScoutState` |

# | Nodes | `scout/nodes.py` | Graph steps |

# | Wiring | `scout/graph.py` | Edges and routing |

# | Schemas | `scout/schemas.py` | Pydantic models for every LLM output |

# | Analysis | `scout/analysis.py` | All numbers computed in code |



# \- \*\*Human in the loop:\*\* `clarify` calls `interrupt()`. Resume with `Command(resume=\[answers])` on the same `thread\_id` (`MemorySaver`).

# \- \*\*Tool calling:\*\* `search\_jobs` (`@tool`) is bound to the model, which decides the calls from the search plan.

# \- \*\*Structured output:\*\* every LLM response is a validated Pydantic model.

# \- \*\*Traceable figures:\*\* the LLM never produces numbers. Every figure is computed in code from the postings.



# \## Setup



# ```bash

# python -m venv .venv

# source .venv/bin/activate        # Windows: .venv\\Scripts\\activate

# pip install -r requirements.txt

# cp .env.example .env             # then fill in the values below

# ```



# \### Configuration (`.env`)



# | Variable | Required | Description |

# |---|---|---|

# | `LLM\_PROVIDER` | No | `anthropic` (default) or `gemini` |

# | `ANTHROPIC\_API\_KEY` | If provider is `anthropic` | Anthropic API key |

# | `GOOGLE\_API\_KEY` | If provider is `gemini` | Google API key |

# | `LLM\_MODEL` | No | Overrides the provider default |

# | `ADZUNA\_APP\_ID` | Yes | Adzuna job search credentials |

# | `ADZUNA\_APP\_KEY` | Yes | Adzuna job search credentials |



# Default models when `LLM\_MODEL` is unset:



# | Provider | Default model |

# |---|---|

# | `anthropic` | `claude-sonnet-5-5` |

# | `gemini` | `gemini-3.5-flash-lite` |



# \## Usage



# ```bash

# \# Clear request: runs straight through

# python main.py "Data Analyst, Bangalore" --out samples/clear\_data\_analyst\_bangalore



# \# Ambiguous request: pauses to ask clarifying questions

# python main.py "Engineer, Texas" --out samples/ambiguous\_engineer\_texas



# \# Tests

# pytest -q

# ```



# \## Design choices



# \*\*Confidence tags\*\* are set in code from the number of postings behind each insight.



# | Tag | Postings |

# |---|---|

# | High | ≥ 30 |

# | Medium | 10–29 |

# | Low | < 10 |



# \*\*Salary\*\*

# \- Adzuna's predicted salaries are excluded; only disclosed pay is used.

# \- Values under 500 are treated as hourly (× 2080).

# \- Outliers beyond 5× or 1/5 of the median are dropped.

# \- Median and middle 50% are reported only with ≥ 4 disclosed salaries.



# \*\*Skills\*\*

# \- The LLM extracts skills per posting in batches of 40.

# \- Code merges variants (e.g. Postgres = PostgreSQL) and counts each skill once per posting.



# \*\*Retries and failures\*\*

# \- Too few results: broaden twice (longer date window, then whole country), then continue and say so in the brief.

# \- API rate limits or timeouts: back off and keep partial results.

# \- Malformed LLM output: retry, then fall back to a minimal brief built from computed stats.



# \## Known limitations



# \- Adzuna descriptions are truncated snippets, so skill counts under-represent full job descriptions.

# \- Hourly vs annual pay is inferred by a magnitude heuristic; Adzuna has no explicit period field.

# \- No FX conversion; currency follows the country searched.

# \- The relevance filter is a title-keyword check, so niche titles can be over- or under-filtered.

# \- Only the first 300 postings are analysed (cost bound), and batches run sequentially rather than with `Send`.

# \- CLI only: no web UI, no second pause for plan approval, no long-term memory.

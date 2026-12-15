import os
import time
from dotenv import load_dotenv
load_dotenv()


def get_llm():
    if os.getenv("LLM_PROVIDER", "anthropic").lower() == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=os.getenv("LLM_MODEL", "gemini-3.5-flash-lite"),
                                      temperature=0, max_retries=3, timeout=90)
    from langchain_anthropic import ChatAnthropic
    return ChatAnthropic(model=os.getenv("LLM_MODEL", "claude-sonnet-5-5"),
                         temperature=0, max_retries=3, timeout=90)


def structured(schema, system: str, human: str, retries: int = 2):
    """Call the LLM with a Pydantic schema; retry on malformed/empty output."""
    from langchain_core.messages import SystemMessage, HumanMessage
    last = None
    for attempt in range(retries + 1):
        try:
            out = get_llm().with_structured_output(schema).invoke(
                [SystemMessage(content=system), HumanMessage(content=human)])
            if out is not None:
                return out
        except Exception as e:  # malformed output, timeout, rate limit...
            last = e
            time.sleep(2 * (attempt + 1))  # short wait: helps with free-tier rate limits
    raise RuntimeError(f"Structured output failed for {schema.__name__}: {last}")

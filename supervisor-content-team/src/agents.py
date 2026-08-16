"""The four specialist nodes: researcher, writer, editor, SEO."""

import json

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_tavily import TavilySearch

from src.config import MODEL_WORKER, TAVILY_MAX_RESULTS, make_llm
from src.prompts import (
    EDITOR_PROMPT,
    RESEARCHER_PROMPT,
    SEO_PROMPT,
    WRITER_PROMPT,
)
from src.state import ContentState


# Tavily web search tool
_search = TavilySearch(
    max_results=TAVILY_MAX_RESULTS,
    topic="general",
)


def _ask(
    system: str,
    user: str,
    temperature: float = 0.4,
) -> str:
    """Send one system + user message to the worker model."""

    llm = make_llm(
        MODEL_WORKER,
        temperature=temperature,
    )

    reply = llm.invoke(
        [
            SystemMessage(content=system),
            HumanMessage(content=user),
        ]
    )

    return reply.text


def researcher_node(state: ContentState) -> dict:
    """Search the web for the topic and synthesize a research brief."""

    topic = state["topic"]

    raw = _search.invoke(
        {
            "query": topic
        }
    )

    # Tavily returns a dictionary containing a "results" list.
    snippets = "\n\n".join(
        f"- {r.get('title', '')}: {r.get('content', '')}"
        for r in raw.get("results", [])
    )

    brief = _ask(
        RESEARCHER_PROMPT,
        f"Topic: {topic}\n\nSearch results:\n{snippets}",
    )

    return {
        "research": brief,
        "history": [
            "researcher: gathered and synthesized sources"
        ],
    }


def writer_node(state: ContentState) -> dict:
    """Draft or rewrite the article from the research brief."""

    topic = state["topic"]
    research = state.get("research", "")
    revisions = state.get("revision_count", 0)

    # Rewrite mode
    if (
        state.get("draft")
        and state.get("editor_verdict") == "revision"
    ):
        feedback = state.get("editor_feedback", "")
        edited = state.get("edited", "")

        user = (
            f"Topic: {topic}\n\n"
            f"Research brief:\n{research}\n\n"
            f"Editor's current version:\n{edited}\n\n"
            f"The editor asked for a change: {feedback}\n\n"
            "Rewrite the full article addressing that feedback."
        )

        revisions += 1

        note = (
            f"writer: rewrote draft "
            f"(revision {revisions})"
        )

    # First-draft mode
    else:
        user = (
            f"Topic: {topic}\n\n"
            f"Research brief:\n{research}\n\n"
            "Write the article."
        )

        note = "writer: produced first draft"

    draft = _ask(
        WRITER_PROMPT,
        user,
        temperature=0.6,
    )

    return {
        "draft": draft,
        "revision_count": revisions,
        "history": [note],
    }


def editor_node(state: ContentState) -> dict:
    """Tighten the draft and emit an APPROVED / REVISION verdict."""

    draft = state.get("draft", "")

    result = _ask(
        EDITOR_PROMPT,
        f"Draft to edit:\n\n{draft}",
        temperature=0.3,
    )

    # The verdict should be on the final line.
    lines = result.strip().splitlines()

    # Defensive handling if the model returns nothing.
    if not lines:
        return {
            "edited": draft,
            "editor_verdict": "approved",
            "editor_feedback": "",
            "history": [
                "editor: approved the article"
            ],
        }

    last_line = lines[-1].strip().upper()

    # Editor requests the one allowed revision.
    if (
        last_line.startswith("REVISION")
        and state.get("revision_count", 0) == 0
    ):
        verdict = "revision"
        feedback = lines[-1].strip()
        note = "editor: requested one revision"

    # APPROVED or a second REVISION request.
    elif last_line.startswith(
        ("APPROVED", "REVISION")
    ):
        verdict = "approved"
        feedback = ""
        note = "editor: approved the article"

    # Unknown verdict -> approve defensively.
    else:
        return {
            "edited": result,
            "editor_verdict": "approved",
            "editor_feedback": "",
            "history": [
                "editor: approved the article"
            ],
        }

    # Remove the verdict line from the article.
    article = "\n".join(lines[:-1]).strip()

    return {
        "edited": article,
        "editor_verdict": verdict,
        "editor_feedback": feedback,
        "history": [note],
    }


def seo_node(state: ContentState) -> dict:
    """Produce the SEO package as a parsed dictionary."""

    article = (
        state.get("edited")
        or state.get("draft", "")
    )

    raw = _ask(
        SEO_PROMPT,
        f"Article:\n\n{article}",
        temperature=0.2,
    )

    seo = _parse_seo(raw)

    return {
        "seo": seo,
        "history": [
            "seo: generated title, meta, keywords, slug"
        ],
    }


def _parse_seo(raw: str) -> dict:
    """Parse the SEO model's JSON, tolerating markdown fences."""

    text = raw.strip()

    # Handle ```json ... ``` responses.
    if text.startswith("```"):
        text = text.strip("`")

        if text.startswith("json"):
            text = text[4:].strip()

    # Extract the JSON object.
    start = text.find("{")
    end = text.rfind("}")

    if start != -1 and end != -1:
        text = text[start : end + 1]

    try:
        return json.loads(text)

    except json.JSONDecodeError:
        return {
            "title": "",
            "meta_description": "",
            "keywords": [],
            "slug": "article",
        }
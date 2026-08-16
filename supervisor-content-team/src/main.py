"""CLI entry point for the supervisor content team."""

import sys
from pathlib import Path

from google.genai.errors import ClientError

from src.config import require_keys
from src.graph import build_graph


# Force UTF-8 output on Windows.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


DEFAULT_TOPIC = "How retrieval-augmented generation improves LLM accuracy"

OUTPUT_DIR = Path("output")


def run(topic: str) -> None:
    """Run the graph for one topic and report the results."""

    require_keys()

    graph = build_graph()

    print(f"\nTopic: {topic}\n" + "=" * 60)
    print("\nHANDOFF LOG")
    print("-" * 60)

    final: dict = {}
    printed = 0

    for state in graph.stream(
        {"topic": topic},
        {"recursion_limit": 50},
        stream_mode="values",
    ):
        final = state

        history = state.get("history", [])

        for line in history[printed:]:
            print(line, flush=True)

        printed = len(history)

    # Get the final article.
    article = final.get(
        "edited"
    ) or final.get(
        "draft",
        "(no article produced)",
    )

    # Get SEO package.
    seo = final.get("seo", {})

    print("\nSEO PACKAGE")
    print("-" * 60)
    print(f"Title : {seo.get('title', '')}")
    print(f"Meta  : {seo.get('meta_description', '')}")
    print(
        f"Words : {', '.join(seo.get('keywords', []))}"
    )
    print(f"Slug  : {seo.get('slug', '')}")

    print("\nARTICLE")
    print("-" * 60)
    print(article)

    _save(article, seo)


def _save(article: str, seo: dict) -> None:
    """Save the finished article to output/<slug>.md."""

    OUTPUT_DIR.mkdir(exist_ok=True)

    slug = seo.get("slug") or "article"

    path = OUTPUT_DIR / f"{slug}.md"

    header = (
        f"# {seo.get('title', '')}\n\n"
        f"> {seo.get('meta_description', '')}\n\n"
        f"**Keywords:** "
        f"{', '.join(seo.get('keywords', []))}\n\n"
        "---\n\n"
    )

    path.write_text(
        header + article,
        encoding="utf-8",
    )

    print(f"\nSaved -> {path}")


if __name__ == "__main__":

    topic = (
        " ".join(sys.argv[1:])
        if len(sys.argv) > 1
        else DEFAULT_TOPIC
    )

    try:
        run(topic)

    except ClientError as exc:

        if exc.code == 429:
            print(
                "\nGemini quota hit (HTTP 429)."
            )
            print(
                "Your Gemini API free-tier quota has been reached."
            )
            print(
                "Try again later or use another available model/API quota."
            )
            sys.exit(1)

        raise
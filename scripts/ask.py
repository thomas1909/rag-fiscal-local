"""Ask a grounded question end to end: hybrid retrieval -> local LLM -> verified
French answer with inline citations + an automated grounding report.

Usage:
    python scripts/ask.py "Quel est le barème de l'impôt sur le revenu ?"
    python scripts/ask.py "plafond du quotient familial" --k 6
    python scripts/ask.py "..." --think        # enable qwen3 thinking mode
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from rag.config import get_settings  # noqa: E402
from rag.generation.generator import GroundedGenerator  # noqa: E402
from rag.logging_config import configure_logging  # noqa: E402

GREEN, RED, GREY, BOLD, RESET = "\033[32m", "\033[31m", "\033[90m", "\033[1m", "\033[0m"


def main() -> int:
    parser = argparse.ArgumentParser(description="Grounded, cited question answering.")
    parser.add_argument("query", help="The question (French).")
    parser.add_argument(
        "--k", type=int, default=None, help="Context passages (default: RERANK_TOP_K)."
    )
    parser.add_argument("--think", action="store_true", help="Enable qwen3 thinking mode.")
    args = parser.parse_args()

    configure_logging()
    settings = get_settings()
    gen = GroundedGenerator(settings=settings)
    result = gen.answer(args.query, top_k=args.k, enable_thinking=args.think or None)

    think_label = "on" if args.think else "off"
    print(f"\n{BOLD}Question{RESET} : {args.query}")
    print(f"{BOLD}Modèle{RESET}   : {settings.llm_model}  (thinking={think_label})")

    if result.thinking:
        print(f"\n{GREY}— raisonnement (think) —\n{result.thinking[:600]}{RESET}")

    print(f"\n{BOLD}Réponse{RESET} :\n{result.answer}")

    if result.refused:
        print(f"\n{GREY}(refus : information non trouvée — rien à vérifier){RESET}")
        return 0

    # Citations
    print(f"\n{BOLD}Citations{RESET} :")
    for c in result.citations:
        page = f", page {c.page_number}" if c.page_number is not None else ""
        print(f"  [{c.marker}] {c.source_file}{page}  ({c.chunk_id})")

    # Verification
    print(f"\n{BOLD}Vérification du grounding{RESET} :")
    for s in result.sentences:
        if not s.is_claim:
            tag = f"{GREY}· non-factuelle{RESET}"
        elif s.supported:
            tag = f"{GREEN}✓ étayée{RESET}"
        else:
            tag = f"{RED}✗ NON ÉTAYÉE{RESET}"
        snippet = (s.sentence[:96] + "…") if len(s.sentence) > 96 else s.sentence
        print(f"  {tag}  {snippet}")
        if s.is_claim and (not s.supported or s.missing_figures):
            print(f"        {RED}{s.reason}{RESET}")

    score = result.grounding_score
    colour = GREEN if score >= 0.999 else (RED if score < 0.6 else "\033[33m")
    print(
        f"\n{BOLD}Score de grounding{RESET} : {colour}{result.n_supported}/{result.n_claims} "
        f"= {score:.0%}{RESET}  (phrases factuelles étayées / total)"
    )
    print(
        f"{BOLD}Chiffres en échec{RESET} : {result.n_mis_cited} mal cité(s) "
        f"(présents ailleurs dans le contexte), {result.n_hallucinated} hallucination(s) "
        f"(absents de tout le contexte)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

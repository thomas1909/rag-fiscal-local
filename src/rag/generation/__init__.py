"""Generation: grounded French answers from retrieved context with verified
inline citations, plus an automated grounding-verification pass.
"""

from rag.generation.generator import GroundedGenerator
from rag.generation.llm import LLM, ChatResult, LLMError, OllamaLLM
from rag.generation.models import Citation, FigureFinding, GroundedAnswer, SentenceCheck
from rag.generation.verify import GroundingVerifier, extract_figures, normalize_figures

__all__ = [
    "GroundedGenerator",
    "GroundedAnswer",
    "Citation",
    "SentenceCheck",
    "FigureFinding",
    "GroundingVerifier",
    "extract_figures",
    "normalize_figures",
    "OllamaLLM",
    "LLM",
    "ChatResult",
    "LLMError",
]

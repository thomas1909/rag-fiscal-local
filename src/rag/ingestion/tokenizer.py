"""Token counting and token-based splitting using mxbai-embed-large's ACTUAL
tokenizer.

This module is the single source of truth for "how many tokens is this text",
which is how the whole pipeline enforces the mxbai-embed-large 512-token window.

Why the model's own tokenizer and not tiktoken? mxbai-embed-large is a BERT
(WordPiece) model. tiktoken's BPE under-counts versus WordPiece — badly enough
for non-English text (e.g. French, which fragments into many subword pieces)
that a chunk measured "safe" by tiktoken can blow past the real 512-token window
and get rejected by Ollama with "input length exceeds the context length". So we
count with the real `BertTokenizerFast` for the model. It exposes character
offset mappings, which lets us split the ORIGINAL text losslessly (accents and
casing preserved) at true token boundaries — something WordPiece decode, which
lowercases and strips accents, cannot do.
"""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

from rag.config import get_settings
from rag.logging_config import get_logger

if TYPE_CHECKING:
    from transformers import PreTrainedTokenizerBase

logger = get_logger(__name__)


@lru_cache(maxsize=4)
def get_tokenizer(model_name: str | None = None) -> PreTrainedTokenizerBase:
    """Return the cached model tokenizer (lazy singleton).

    First call downloads the tokenizer files from Hugging Face (small, cached
    thereafter). We require the fast tokenizer because the splitter needs
    character offset mappings.
    """
    from transformers import AutoTokenizer
    from transformers.utils import logging as hf_logging

    # We intentionally tokenize text longer than 512 to MEASURE it before splitting;
    # silence the per-call "sequence longer than 512" warning that would otherwise flood logs.
    hf_logging.set_verbosity_error()

    name = model_name or get_settings().embedding_tokenizer
    logger.info("loading embedding tokenizer (first load downloads from HF)", extra={"model": name})
    tokenizer = AutoTokenizer.from_pretrained(name, use_fast=True)
    if not tokenizer.is_fast:
        raise RuntimeError(
            f"Tokenizer for {name!r} is not a fast tokenizer; offset-based "
            "splitting requires a fast tokenizer."
        )
    return tokenizer


def count_tokens(text: str) -> int:
    """Number of mxbai content tokens in `text` (excludes [CLS]/[SEP]).

    The cap (MAX_CHUNK_TOKENS) is sized so that count + the 2 special tokens
    Ollama adds still fits under the 512-token window.
    """
    return len(get_tokenizer().encode(text, add_special_tokens=False))


def split_by_tokens(text: str, max_tokens: int, overlap: int = 0) -> list[str]:
    """Split `text` into windows of at most `max_tokens` REAL tokens, with `overlap`.

    Slicing is done on the original text via the tokenizer's character offset
    mappings, so accents and casing are preserved exactly. Guarantees every
    returned piece has `count_tokens(piece) <= max_tokens` (a re-tokenization
    drift guard shrinks the window if standalone tokenization edges over).
    Empty/whitespace pieces are dropped.
    """
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    if overlap >= max_tokens:
        raise ValueError("overlap must be smaller than max_tokens")

    tokenizer = get_tokenizer()
    encoding = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)
    offsets: list[tuple[int, int]] = encoding["offset_mapping"]
    n = len(offsets)

    if n <= max_tokens:
        stripped = text.strip()
        return [stripped] if stripped else []

    step = max_tokens - overlap
    pieces: list[str] = []
    start = 0
    while start < n:
        end = min(start + max_tokens, n)
        char_start = offsets[start][0]
        piece = text[char_start : offsets[end - 1][1]].strip()
        # Guard: standalone re-tokenization of the slice can edge over the cap
        # (boundary effects); shrink the window until it is provably within cap.
        while end - 1 > start and piece and count_tokens(piece) > max_tokens:
            end -= 1
            piece = text[char_start : offsets[end - 1][1]].strip()
        if piece:
            pieces.append(piece)
        if end >= n:
            break
        start += step
    return pieces

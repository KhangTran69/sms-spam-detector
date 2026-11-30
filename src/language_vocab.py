"""One canonical language vocabulary for the Philippine SMS pilot.

Before this module the repository carried four spellings of the same three
distinctions:

- the ratified evaluation plan keys on ``en`` / ``tl`` / ``tl-en``
- the consented rehearsal generates ``en`` / ``fil`` / ``tl-en``
- the development-study diagnostics aggregate ``en`` / ``fil`` / ``tl`` /
  ``tl-en`` / ``other_or_unknown``
- the synthetic fixtures and the donation flow emit ``taglish`` / ``fil``

A row labelled ``fil`` therefore counts towards nothing in a ``tl`` gate, and a
round can complete while reporting a cell at zero. The mapping below is the
single place that equivalence is written down; everything that compares codes
across gate and intake must go through :func:`canonical_language`.

Choosing a canonical code is an owner decision (roadmap gate G1b). The default,
:data:`DEFAULT_CANONICAL_LANGUAGE`, is the ratified plan's vocabulary so that the
un-normalized status report keeps showing every seam until the owner signs a
mapping.
"""

from __future__ import annotations

#: The ratified evaluation plan vocabulary (``minimum_coverage.language`` keys).
PLAN_LANGUAGES: tuple[str, ...] = ("en", "tl", "tl-en")

#: Default canonical vocabulary: the ratified plan's codes.
DEFAULT_CANONICAL_LANGUAGE = "tl"

#: Every alternate spelling accepted at intake, and the canonical plan code it
#: denotes. ``taglish`` and ``tl-en`` are both the code-switching cell; ``fil``
#: and ``tl`` are both Filipino.
LANGUAGE_EQUIVALENTS: dict[str, str] = {
    "en": "en",
    "eng": "en",
    "english": "en",
    "fil": "tl",
    "filipino": "tl",
    "tl": "tl",
    "tagalog": "tl",
    "tl-en": "tl-en",
    "taglish": "tl-en",
}

#: The alternate codes that normalization folds; used to describe reports without
#: listing every acceptable spelling.
NORMALIZABLE_CODES: tuple[str, ...] = tuple(
    sorted(code for code, target in LANGUAGE_EQUIVALENTS.items() if code != target)
)


def canonical_language(code: object) -> str:
    """Return the canonical plan code for ``code``.

    Unknown codes are returned casefolded and stripped rather than guessed at:
    a code the vocabulary has never seen is a definition defect and must stay
    visible, exactly like the existing plan-external warning.
    """
    folded = str(code if code is not None else "").strip().casefold()
    return LANGUAGE_EQUIVALENTS.get(folded, folded)

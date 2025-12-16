"""A small agent that slugifies titles — and faults in realistic ways.

The agent turns a human title into a URL slug. It ships with two latent bugs you
would never notice in the single run you happened to watch, but that surface the
moment the engine runs unattended over a stream:

  * accented characters are not folded  ("Café" -> "café", an invalid slug)
  * ampersands are not expanded         ("Tom & Jerry" -> "tom-&-jerry")

The :class:`SlugAnalyst` plays the recovery brain. It reads the faulting run,
names a root cause, and proposes a concrete mend (flip a feature flag the agent
reads at runtime — a stand-in for shipping a diff).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from keystone.diagnose import Diagnosis
from keystone.guard import Verdict
from keystone.run import RunRecord

# These flags stand in for "the code". Accepting a mend flips a flag, the way
# accepting a diff would change behaviour. A real analyst would emit a patch.
CONFIG: Dict[str, bool] = {
    "fold_accents": False,     # bug A: accented chars survive into the slug
    "expand_ampersand": False,  # bug B: '&' survives into the slug
}

_ACCENTS = str.maketrans(
    "àáâãäåçèéêëìíîïñòóôõöùúûüýÿ",
    "aaaaaaceeeeiiiinooooouuuuyy",
)

_VALID_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def reset_config() -> None:
    CONFIG["fold_accents"] = False
    CONFIG["expand_ampersand"] = False


def _slugify(title: str, *, fold_accents: bool, expand_ampersand: bool) -> str:
    text = title.strip().lower()
    if expand_ampersand:
        text = text.replace("&", " and ")
    if fold_accents:
        text = text.translate(_ACCENTS)
    text = re.sub(r"\s+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return text


def slugify_agent(inputs: Dict[str, Any]) -> RunRecord:
    """The agent under test. Always returns a run, faulted or not."""
    title = inputs.get("title", "")
    run = RunRecord(inputs=dict(inputs))

    read = run.step("read", title=title)
    if not title.strip():
        read.done(fault="empty title")
        return run.settle(fault="empty title")
    read.done(output=title)

    transform = run.step("transform", title=title)
    slug = _slugify(
        title,
        fold_accents=CONFIG["fold_accents"],
        expand_ampersand=CONFIG["expand_ampersand"],
    )
    transform.done(output=slug)

    validate = run.step("validate", slug=slug)
    if not _VALID_SLUG.match(slug):
        bad = sorted({c for c in slug if not re.match(r"[a-z0-9-]", c)})
        validate.done(fault=f"invalid slug {slug!r}; offending chars: {bad}")
        return run.settle(fault=validate.fault)
    validate.done(output=slug)

    return run.settle(result={"slug": slug})


class SlugAnalyst:
    """Reads a faulty run and proposes the flag flip that mends it.

    Deterministic by design so the loop is fully runnable and testable offline.
    Replace :meth:`diagnose` with a model call returning a real patch to make it
    adaptive.
    """

    def diagnose(self, run: RunRecord, faults: List[Verdict]) -> Optional[Diagnosis]:
        step = run.faulting_step
        if step is None or step.name != "validate":
            return None
        slug = step.inputs.get("slug", "")

        if any(c in _ACCENTS_KEYS for c in slug):
            return Diagnosis(
                root_cause="accented characters reached the slug because fold_accents was off",
                mend_summary="enable fold_accents in the transform step",
                apply=lambda: CONFIG.__setitem__("fold_accents", True),
                expectation={"slug": _expected_slug(run)},
                confidence=0.92,
            )

        if "&" in slug:
            return Diagnosis(
                root_cause="ampersand survived into the slug because expand_ampersand was off",
                mend_summary="enable expand_ampersand in the transform step",
                apply=lambda: CONFIG.__setitem__("expand_ampersand", True),
                expectation={"slug": _expected_slug(run)},
                confidence=0.92,
            )

        return None


_ACCENTS_KEYS = set("àáâãäåçèéêëìíîïñòóôõöùúûüýÿ")


def _expected_slug(run: RunRecord) -> str:
    """The slug a fully-correct agent should produce, used to freeze the ward."""
    title = run.inputs.get("title", "")
    return _slugify(title, fold_accents=True, expand_ampersand=True)

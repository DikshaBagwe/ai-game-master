"""Check that a model-written sentence adds nothing to the facts.

Every word must come from the facts or from a short list of harmless words, so
invented things ("an old oak tree") and conditions ("glowing") are rejected.
"""

import re

# Pronouns, joining words, gentle adverbs and movement or handling verbs only.
# No nouns for things or places, no states, no directions and no negations.
SAFE_WORDS = set("""
a an the and then as so while with of in on at to into from for by it its this that
you your yourself is are now once soon last here there both all after before
carefully quietly gently slowly quickly firmly softly neatly calmly deftly steadily
take takes taking took pick picks picked lift lifts lifted gather gathers gathered
drop drops dropped set sets put puts place places placed hold holds hand hands
walk walks walked step steps stepped go goes went head heads headed make makes made
way follow follows followed climb climbs climbed arrive arrives arrived reach reaches
use uses used turn turns turned eat eats ate enjoy enjoys enjoyed feel feels felt
buy buys bought pay pays paid sell sells sold receive receives received get gets got
unlock unlocks unlocked open opens opened regain regains regained lose loses lost
coin coins health
""".split())


def ungrounded(story: str, facts: list[str]) -> str | None:
    """Return why the story is not supported by the facts, or None if it is."""
    known = " ".join(facts).lower()
    told = story.lower()
    extra = set(re.findall(r"[a-z]+", told)) - set(re.findall(r"[a-z]+", known)) - SAFE_WORDS
    if extra:
        return "adds words that are not in the facts: " + ", ".join(sorted(extra)[:5])
    if set(re.findall(r"\d+", told)) - set(re.findall(r"\d+", known)):
        return "adds a number that is not in the facts"
    return None

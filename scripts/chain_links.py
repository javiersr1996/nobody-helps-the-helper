"""The coach's chain: its words, its verdicts and its row geometry, without matplotlib.

`help_figures.py` draws the chain from these; the page and the video read the same rows, so
the five links, their readings and the way an estimate is written exist in one place.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

#: The coach's chain (20.k), in his order. measure, the row's label, the factor to the unit
#: drawn, the unit, the sign the coach expects of committed minus reference, how he says it,
#: the plain reading when the interval clears 0 the expected way / does not clear it / clears
#: it the other way, what is quietly said about when the measure was fixed, then the decimals
#: and the unit written after the estimate.
CHAIN = (
    ("rim", "Shots at the rim", 100.0, "percentage points of drives ending at the rim", -1, "fewer",
     ("Rim shot taken away", "Rim shot stays", "More rim shots"),
     "seen in an earlier look", 0, " % points"),
    ("passes", "Passes before the first shot", 1.0, "passes per drive", 1, "more",
     ("One pass more", "No extra pass", "A pass fewer"), "written down before the data", 2, ""),
    ("secs", "Seconds to the first shot", 1.0, "seconds from drive start", 1, "more",
     ("Seconds burned", "No seconds burned", "Shot comes sooner"),
     "written down before the data", 2, " s"),
    ("clock", "Shot clock left at the shot", 1.0, "seconds left on the clock", -1, "less",
     ("Shot clock taken", "No shot clock taken", "More shot clock left"),
     "written down before the data", 2, " s"),
    ("xpts", "Expected points per drive", 1.0, "points per drive", -1, "fewer",
     ("A worse shot", "Same expected points", "A better shot"), "secondary", 2, ""),
)
VERDICT = ("as the coach expected", "not as the coach expected",
           "against what the coach expected")
#: Row geometry of the chain figure, in inches (and the type size in points).
CHAIN_WIDTH_IN, CHAIN_ROW_IN, CHAIN_PT = 8.4, 1.35, 11.5
CHAIN_HEADER_IN, CHAIN_FOOT_IN = 1.75, 1.3


def estimate_text(diff: float, low: float, high: float, decimals: int, suffix: str) -> str:
    """"+0.19 (+0.05 to +0.33)" the way the README writes an estimate: signed, rounded to
    `decimals`, the unit after the point estimate only; a bound that rounds to 0 reads +0."""
    def signed(v: float) -> str:
        r = round(v, decimals)
        return f"{(r if r != 0 else 0.0):+.{decimals}f}"

    return f"{signed(diff)}{suffix} ({signed(low)} to {signed(high)})"


def chain_rows(summary: pd.DataFrame) -> list[dict]:
    """The chain's five rows from the summary's `all` stratum: value, interval and n in the
    unit drawn, the reading, its words and the estimate as written on the figure."""
    from near_help_effect import reading

    rows = []
    for measure, link, scale, unit, sign, expect, words, when, dec, suffix in CHAIN:
        r = summary[(summary["stratum"] == "all") & (summary["measure"] == measure)]
        if len(r) != 1:
            raise ValueError(f"expected one 'all' row for {measure}, found {len(r)}")
        r = r.iloc[0]
        state = reading(r["ci_low"], r["ci_high"], sign)
        k = ("SUPPORTS", "OPEN", "AGAINST").index(state)
        diff, low, high = r["diff"] * scale, r["ci_low"] * scale, r["ci_high"] * scale
        rows.append({"measure": measure, "link": link, "unit": unit, "sign": sign,
                     "expect": expect, "diff": diff, "low": low, "high": high,
                     "n_committed": int(r["n_committed"]), "n_ref": int(r["n_ref"]),
                     "state": state, "when": when, "words": words[k], "verdict": VERDICT[k],
                     "estimate": estimate_text(diff, low, high, dec, suffix)})
    return rows


def nice_limit(x: float) -> float:
    """The smallest 1, 2, 2.5 or 5 times a power of ten that is at least x."""
    step = 10 ** np.floor(np.log10(x))
    return next(m * step for m in (1, 2, 2.5, 5, 10) if m * step >= x)

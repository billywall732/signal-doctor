"""interpret_speed_test: the one big number from fast.com -> verdict. Only feeds Billy's summary."""

import re

# Upper bounds in Mbps: below 10 very slow, below 25 slow, below 100 ok, else good.
THRESHOLDS = [(10, "very_slow"), (25, "slow"), (100, "ok")]

_NUMBER = re.compile(r"(\d+(?:[.,]\d+)?)\s*(gbps|gb|gigs?|mbps|mb|megs?)?", re.IGNORECASE)


def interpret_speed_test(down: str | float, plan_mbps: float | None = None) -> dict:
    """Return {"verdict", "mbps", "below_plan"}. Verdict is "unknown" when no number is found."""
    if isinstance(down, (int, float)):
        mbps = float(down)
    else:
        # Several numbers ("I pay for 500 megs and get 90"): the last one is the measured speed.
        m = next(reversed(list(_NUMBER.finditer(down))), None)
        if not m:
            return {"verdict": "unknown", "mbps": None, "below_plan": None}
        mbps = float(m.group(1).replace(",", "."))
        if (m.group(2) or "").lower().startswith("g"):
            mbps *= 1000
    verdict = next((name for limit, name in THRESHOLDS if mbps < limit), "good")
    # Wi-Fi often gets 50-70% of the plan, so only flag well under half.
    below_plan = mbps < plan_mbps * 0.5 if plan_mbps else None
    return {"verdict": verdict, "mbps": mbps, "below_plan": below_plan}

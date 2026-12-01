"""scope_check and near_box_check: where the problem lives, from plain questions (no scraping).

Inputs are button ids from buttons.SLOTS / buttons.NEAR_BOX; None means the question wasn't asked.
"""

from signal_doctor.buttons import NEAR_BOX


def scope_check(area: str, scope: str | None = None, wired_too: str | None = None,
                neighbors_down: str | None = None) -> str:
    """Return single_device | home_wifi | home_equipment | isp_outage_likely | cell_network."""
    if area == "cell":
        return "cell_network"
    if scope == "one_device":
        return "single_device"
    if wired_too == "wired_too_no":
        return "home_wifi"
    if neighbors_down == "neighbors_down_yes":
        return "isp_outage_likely"
    return "home_equipment"


_NEAR_BOX = dict(zip(NEAR_BOX, [("better", "coverage"), ("same", "restart"), ("unknown", "show_how")]))


def near_box_check(answer: str) -> dict:
    """answer: near_better | near_same | near_where. Return {"near_box", "branch"}."""
    near_box, branch = _NEAR_BOX[answer]
    return {"near_box": near_box, "branch": branch}

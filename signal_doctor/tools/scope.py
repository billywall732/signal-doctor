"""scope_check and near_box_check: where the problem lives, from plain questions (no scraping)."""

from signal_doctor.buttons import NEAR_BOX


def scope_check(area: str, all_devices: bool, wired_too: bool | None = None, neighbors_down: bool | None = None) -> str:
    """Return single_device | home_wifi | home_equipment | isp_outage_likely | cell_network.

    wired_too / neighbors_down: None means "don't know" or "no wired device".
    """
    if area == "cell":
        return "cell_network"
    if not all_devices:
        return "single_device"
    if wired_too is False:
        return "home_wifi"
    if neighbors_down:
        return "isp_outage_likely"
    return "home_equipment"


_NEAR_BOX = dict(zip(NEAR_BOX, [("better", "coverage"), ("same", "restart"), ("unknown", "show_how")]))


def near_box_check(answer: str) -> dict:
    """answer: near_better | near_same | near_where. Return {"near_box", "branch"}."""
    near_box, branch = _NEAR_BOX[answer]
    return {"near_box": near_box, "branch": branch}

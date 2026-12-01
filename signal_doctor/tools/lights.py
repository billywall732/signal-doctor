"""interpret_lights: generic light meanings (always "usually"; never brand claims).

Returns keys only; the wording (EN/ES) lives in data/lights_generic.yaml.
Inputs are the lights-picker button ids, e.g. which="light_internet", color="red", pattern="solid",
restarted="just_restarted" (only asked when the light is blinking).
"""

_OK_COLORS = {"green", "white", "blue"}
_BAD_COLORS = {"red", "orange", "amber"}


def interpret_lights(which: str, color: str, pattern: str, restarted: str | None = None) -> dict:
    """Return {"meaning", "next"}. next: check_power | wait | provider | continue | light_guide."""
    if color == "off" or pattern == "off":
        return {"meaning": "no_power", "next": "check_power"}
    if pattern == "blinking" and restarted == "just_restarted":
        return {"meaning": "starting_up", "next": "wait"}
    if color in _BAD_COLORS and which == "light_internet":
        return {"meaning": "no_provider_connection", "next": "provider"}
    if color in _BAD_COLORS:
        return {"meaning": "device_problem", "next": "light_guide"}
    if color in _OK_COLORS and pattern == "solid":
        return {"meaning": "usually_ok", "next": "continue"}
    if color in _OK_COLORS:
        return {"meaning": "activity_or_connecting", "next": "wait"}
    return {"meaning": "unclear", "next": "light_guide"}

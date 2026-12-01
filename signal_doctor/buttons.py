"""Button ids: the one contract between playbook YAML, the UI and the tools."""

# near_box_check
NEAR_BOX = ("near_better", "near_same", "near_where")

# interpret_lights
LIGHT_WHICH = ("light_power", "light_internet", "light_wifi")
LIGHT_COLOR = ("green", "white", "blue", "red", "orange", "amber", "off")
LIGHT_PATTERN = ("solid", "blinking", "off")
JUST_RESTARTED = "just_restarted"

TOOL_BUTTONS = {*NEAR_BOX, *LIGHT_WHICH, *LIGHT_COLOR, *LIGHT_PATTERN, JUST_RESTARTED}

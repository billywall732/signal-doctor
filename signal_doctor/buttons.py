"""Button ids: the one contract between playbook YAML, the UI, the tools and the eval scripts.

Labels (EN/ES) live in i18n.py under "btn_<id>"; provider buttons use their name from providers.yaml.
"""

# Step 2: pick an area, then a sub-problem (button id -> playbook id).
AREAS = ("wifi", "internet", "cell", "other")
SUBPROBLEMS = {
    "wifi": {
        "wifi_slow": "wifi_slow_all",
        "wifi_none": "wifi_none",
        "wifi_one_device": "wifi_one_device",
        "wifi_weak": "wifi_weak_rooms",
        "wifi_no_internet": "wifi_connected_no_internet",
        "wifi_drops": "wifi_drops_congestion",
    },
    "internet": {
        "internet_down": "internet_down",
        "lights": "lights",
        "internet_restart": "restart",
        "too_many_devices": "too_many_devices",
        "mesh": "mesh_extender",
        "slower_than_plan": "slower_than_plan",
    },
    "cell": {
        "cell_no_service": "cell_no_service",
        "cell_dropped": "cell_dropped_calls",
        "cell_texts": "cell_texts",
        "cell_slow_data": "cell_slow_data",
        "cell_wifi_calling": "cell_wifi_calling",
        "cell_home_signal": "cell_home_signal",
    },
    "other": {"billing": "billing_account"},
}

# Every step: That fixed it! / Still not working / Show me how / I can't do this one.
# "yes" / "no" also answer any plain yes/no question.
STEP_RESULTS = ("yes", "no", "how", "cant")
SAFETY_GATE = ("safety_ok", "safety_skip")
SPEED_OFFER = ("speed_yes", "speed_skip")
FEEDBACK = ("thumbs_up", "thumbs_down")
START_OVER = "start_over"
SOMETHING_ELSE = "something_else"  # after "is it one of these?" suggestions: back to the areas

# Provider pickers: ids are the providers.yaml keys, plus "not sure".
ISPS = ("spectrum", "att_internet", "xfinity", "verizon_fios", "cox", "tmobile_home", "isp_other")
CARRIERS = ("att_wireless", "verizon_wireless", "tmobile", "carrier_other")

# Context slots asked before step 1 (collect_context), one at a time.
SLOTS = {
    "scope": ("all_devices", "one_device"),
    "thing": ("videos", "websites", "video_calls", "everything"),
    "device_os": ("iphone", "android", "other_device"),
    "provider_isp": ISPS,
    "carrier": CARRIERS,
    "wired_too": ("wired_too_yes", "wired_too_no", "wired_too_unknown"),
    "cell_works": ("cell_works_yes", "cell_works_no"),
    "neighbors_down": ("neighbors_down_yes", "neighbors_down_no", "neighbors_unknown"),
    "apartment": ("apartment_yes", "apartment_no"),
    "many_networks": ("many_networks_yes", "many_networks_no"),
    "evenings": ("evenings_yes", "evenings_no"),
    "network_visible": ("yes", "no"),
    "router_lights": ("lights_on", "lights_off"),
    "router_location": ("router_closet", "router_floor", "router_tv", "router_open"),
    "signal_where": ("everywhere", "one_place"),
    "drop_where": ("at_home", "in_car", "one_spot", "everywhere"),
    "text_who": ("everyone", "one_person", "group_texts"),
    "wired_device": ("has_wired", "no_wired"),
    "bill_type": ("bill_phone", "bill_internet"),  # billing only, asked at the provider handoff
}

# near_box_check
NEAR_BOX = ("near_better", "near_same", "near_where")

# interpret_lights: which light -> color -> pattern -> (only if blinking) restarted?
LIGHT_WHICH = ("light_power", "light_internet", "light_wifi")
LIGHT_COLOR = ("green", "white", "blue", "red", "orange", "amber", "off")
LIGHT_PATTERN = ("solid", "blinking", "off")
LIGHT_RESTARTED = ("just_restarted", "not_restarted")

TOOL_BUTTONS = {*NEAR_BOX, *LIGHT_WHICH, *LIGHT_COLOR, *LIGHT_PATTERN, *LIGHT_RESTARTED}

ALL = {
    *AREAS,
    *(b for subs in SUBPROBLEMS.values() for b in subs),
    *STEP_RESULTS,
    *SAFETY_GATE,
    *SPEED_OFFER,
    *FEEDBACK,
    START_OVER,
    SOMETHING_ELSE,
    *(b for options in SLOTS.values() for b in options),
    *TOOL_BUTTONS,
}
PROVIDER_BUTTONS = set(ISPS[:-1]) | set(CARRIERS[:-1])

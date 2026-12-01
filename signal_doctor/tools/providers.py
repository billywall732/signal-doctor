"""provider_links: official outage / coverage / support URLs from data/providers.yaml. Never scraped."""

from pathlib import Path

import yaml

PROVIDERS_YAML = Path(__file__).resolve().parents[2] / "data" / "providers.yaml"
FCC_BROADBAND_MAP = "https://broadbandmap.fcc.gov/"


def provider_links(name: str, kind: str, path: Path = PROVIDERS_YAML) -> str:
    """name: provider id or display name (case-insensitive). kind: outage | coverage | support.

    Falls back to the FCC National Broadband Map when the provider, kind or file is missing.
    """
    if not path.exists():
        return FCC_BROADBAND_MAP
    providers = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    key = name.strip().lower()
    for pid, info in providers.items():
        if key in (pid.lower(), str(info.get("name", "")).lower()):
            url = info.get(kind)
            if isinstance(url, str) and url.startswith("https://"):
                return url
            break
    return FCC_BROADBAND_MAP

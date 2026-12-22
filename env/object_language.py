"""Public descriptions of physical products, independent of their hidden layout."""

from functools import cache

import yaml

from env.paths import CONFIG_DIR
from env.seed import sample_choice


@cache
def descriptions():
    """Use the same vocabulary for offline instructions and exported description.json files."""
    source = CONFIG_DIR / "object" / "captions.yaml"
    captions = yaml.safe_load(source.read_text(encoding="utf-8"))
    records = {}
    for asset, caption in captions.items():
        short, alternate = caption["name"]
        colour, shade = caption["color"]
        # The first material describes a visible part. Keep the two phrases grammatical
        # and local to one product instead of mixing attributes from different models.
        phrases = [f"{colour} {short}", f"{shade} {alternate} with {caption['material'][0]}"]
        records[asset] = dict(caption=caption, description=phrases)
    return records


def describe(asset: str, name: str, seed: int) -> str:
    return sample_choice(seed, f"{name}.description", descriptions()[asset]["description"])

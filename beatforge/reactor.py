"""A Reactor = reusable binding of audio -> effect parameters. Saved as JSON presets."""
import json
import random
from dataclasses import dataclass, asdict, field


@dataclass
class Reactor:
    name: str = "Bass Pump"
    band: str = "bass"            # bass | mids | highs | full
    attack_ms: float = 30.0
    release_ms: float = 180.0
    sensitivity: float = 1.0
    threshold: float = 0.0        # reactions below this are ignored
    effects: list = field(default_factory=lambda: [{"effect": "pump", "params": {"max_scale": 1.12}}])

    def save(self, path):
        with open(path, "w") as f:
            json.dump(asdict(self), f, indent=2)

    @staticmethod
    def load(path):
        with open(path) as f:
            return Reactor(**json.load(f))

    def randomized(self, seed=None):
        """Same idea, new flavor: vary the settings inside sane ranges."""
        rng = random.Random(seed)
        r = Reactor(**asdict(self))
        r.band = rng.choice(["bass", "bass", "mids", "full"])
        r.attack_ms = rng.uniform(10, 60)
        r.release_ms = rng.uniform(100, 350)
        r.sensitivity = rng.uniform(0.8, 1.4)
        return r

"""Names and parameters of the 3D shot templates. Pure Python: the writer and the validator
import this on GitHub, where Blender is not installed; the scene builders live in templates.py."""

ACCENTS = {
    "lime": (0.40, 0.85, 0.03),
    "cyan": (0.05, 0.62, 0.95),
    "amber": (0.95, 0.52, 0.04),
    "magenta": (0.85, 0.12, 0.55),
    "white": (0.80, 0.80, 0.78),
}
VARIANTS = 3
# Full quality: 5 s shots, 32 Eevee samples, 1920x1080. The Air has hours overnight; one Blender process per shot.
FRAMES = 150
SAMPLES = 32
RENDER_SIZE = (1920, 1080)

# name -> what the shot shows (the writer picks by meaning) and which extra parameter it takes.
TEMPLATES = {
    "chip_hero": {"about": "a processor die covered in thousands of glowing cores, camera swooping in",
                  "extra": None},
    "chip_hero_alt": {"about": "the same glowing chip seen from above, camera sliding across it", "extra": None},
    "chip_moat": {"about": "a chip with rings of light spreading outward: market reach, ecosystem, moat",
                  "extra": None},
    "server_racks": {"about": "a corridor of server racks with blinking lights: data centres, cloud, scale",
                     "extra": None},
    "wireframe": {"about": "a rotating wireframe 3D model over a perspective grid: graphics, design, geometry",
                  "extra": None},
    "quads_vs_tris": {"about": "two wireframe spheres side by side with two text labels (a comparison)",
                      "extra": "left, right: two short labels (max 12 characters each, default QUADS / TRIANGLES)"},
    "phone_slab": {"about": "a smartphone slab rotating with a glowing screen: phones, apps, mobile", "extra": None},
    "laptop_open": {"about": "a laptop opening its lid, screen lighting up: PCs, computing, software", "extra": None},
    "globe_network": {"about": "a globe with glowing arcs linking cities: the internet, global reach, networks",
                      "extra": None},
    "rocket_orbit": {"about": "a rocket / satellite silhouette moving past a planet: space, launches, satellites",
                     "extra": None},
    "bar_towers": {"about": "3D bar towers rising out of a dark floor: growth, a chart, sales, market share",
                   "extra": "values: 3 to 6 numbers, the tower heights relative to each other (default rising)"},
    "circuit_traces": {"about": "glowing circuit-board traces with pulses of light flowing along them: chips, "
                                "electronics, manufacturing", "extra": None},
    "neural_net": {"about": "layers of glowing nodes joined by connections that light up: AI, neural networks, "
                            "machine learning", "extra": None},
    "robot_arm": {"about": "an industrial robot arm moving: robotics, factories, automation", "extra": None},
}
MAX_USES = 2   # one template at most twice in a video


def check_params(template: str, params) -> list[str]:
    """Problems with a blender beat's parameters (empty list = fine)."""
    if template not in TEMPLATES:
        return [f"unknown 3D template {template!r}"]
    if not isinstance(params, dict):
        return ["params must be an object"]
    errors = []
    if "accent" in params and params["accent"] not in ACCENTS:
        errors.append(f"accent must be one of {', '.join(ACCENTS)}")
    if "variant" in params and (not isinstance(params["variant"], int) or isinstance(params["variant"], bool)
                                or not 0 <= params["variant"] < VARIANTS):
        errors.append(f"variant must be an integer 0-{VARIANTS - 1}")
    if "seed" in params and (not isinstance(params["seed"], int) or isinstance(params["seed"], bool)):
        errors.append("seed must be an integer")
    if template == "bar_towers" and "values" in params:
        v = params["values"]
        if (not isinstance(v, list) or not 3 <= len(v) <= 6
                or not all(isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0 for x in v)):
            errors.append("values must be 3-6 positive numbers")
    if template == "quads_vs_tris":
        for k in ("left", "right"):
            if k in params and (not isinstance(params[k], str) or not 0 < len(params[k]) <= 12):
                errors.append(f"{k} must be a label of at most 12 characters")
    allowed = {"accent", "variant", "seed", "values", "left", "right"}
    errors += [f"unknown parameter {k!r}" for k in params if k not in allowed]
    return errors


def describe() -> str:
    """The template list as the writer prompt shows it."""
    lines = []
    for name, t in TEMPLATES.items():
        extra = f" Extra parameter: {t['extra']}." if t["extra"] else ""
        lines.append(f'- "{name}": {t["about"]}.{extra}')
    return "\n".join(lines)

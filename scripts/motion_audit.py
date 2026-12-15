"""Audit every graphic type x variant x theme x size for JS errors, text off-screen, clipped text and scales
that do not fit. Usage: python scripts/motion_audit.py [themes...]   (all themes by default)"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from agent.longform.motion import catalog, renderer, samples, themes  # noqa: E402

PHOTO = os.getenv("MOTION_SAMPLE_PHOTO", "")


def sample(kind):
    d = samples.sample_for_kind(kind)
    if kind == "callouts":
        d["photo"] = "file://" + PHOTO
    return d


def audit_all(theme_names, sizes=((1920, 1080), (1080, 1920)), variants=None, personality="snappy"):
    r = renderer.get_renderer()
    problems = []
    for th in theme_names:
        look = {"theme": th, "accent": 0, "personality": personality}
        for typ, (kind, nv, _) in catalog.TYPES.items():
            for v in (variants if variants is not None else range(nv)):
                for size in sizes:
                    spec = renderer.build_spec(typ, v, sample(kind), size, look, 5)
                    try:
                        a = r.audit(spec)
                    except Exception as e:  # noqa: BLE001
                        problems.append((th, typ, v, size, "ERROR " + str(e)[:200]))
                        continue
                    for key in ("overflow", "offscreen", "checks", "errors"):
                        if a[key]:
                            problems.append((th, typ, v, size, f"{key}: {a[key][:3]}"))
    return problems


if __name__ == "__main__":
    t0 = time.time()
    names = sys.argv[1:] or themes.THEME_ORDER
    probs = audit_all(names)
    for p in probs:
        print(*p)
    print(f"{len(probs)} problems in {time.time() - t0:.0f}s")

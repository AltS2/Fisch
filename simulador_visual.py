"""Ensaio determinístico do leitor do Reel com física simulada, sem captura ou cliques."""
import argparse
import json
import time
from unittest.mock import patch

import numpy as np

import fisch
import fisica


def scene(center, fish, width, height, marker_width, palette, alpha, gradient):
    """O trilho e a barra podem ter a mesma altura. O marcador cruza ambos."""
    bg, rail, fill, line = palette
    frame = np.full((106, 806, 3), bg, dtype=np.uint8)
    rail_h = min(32, height)
    frame[53-rail_h//2:53+rail_h//2, 14:792] = rail
    left = center-width//2
    strip = frame[53-height//2:53+height//2, left:left+width]
    colors = np.clip(fill + np.linspace(-gradient, gradient, height)[:, None, None], 0, 255)
    strip[:] = alpha*colors+(1-alpha)*strip
    if width >= 100:
        for x in (left+19, left+width-21):
            frame[45:61, x:x+3] = bg
    frame[43-height//2:63+height//2, fish-marker_width//2:fish+marker_width//2] = line
    return frame


def run(seed=19, reels=32, frames=100, rod="general"):
    rng = np.random.default_rng(seed)
    model = fisch.DEFAULTS["physics"]
    cfg = dict(fisch.DEFAULTS, rod=rod, precision=True, predictive=True,
               presets={"custom:A":dict(rgb=[240]*3, tol=8, end=None, shapes=True)})
    timings, distance = [], []
    lost = wrong = outside = 0
    with patch.object(fisch, "CFG", cfg):
        for trial in range(reels):
            ctl = fisica.Predictive(model, 1920)
            read = fisch.reel_reader(ctl)
            center, velocity, held = 403., 0., False
            pending = []
            last_good = 0.
            for j in range(frames):
                if j % 10 == 0:
                    palette = rng.integers(0, 256, (4, 3))
                    width = int(rng.choice([36, 56, 92, 150, 230, 356]))
                    height = int(rng.choice([24, 32, 38, 44, 50]))
                    marker = int(rng.choice([4, 6, 8, 12]))
                    alpha = float(rng.choice([.55, .8, 1]))
                    gradient = int(rng.choice([0, 16, 45]))
                t = j/90
                while pending and pending[0][0] <= t:
                    held = pending.pop(0)[1]
                dx, velocity = fisica.advance(model, velocity, held, 1/90)
                center = np.clip(center+dx, 14+width/2, 792-width/2)
                fish = round(403+94*np.sin(4*t+trial)+22*np.sin(16*t))
                x = round(center)
                img = scene(x, fish, width, height, marker, palette, alpha, gradient)
                start = time.perf_counter_ns()
                d = read(img, t)
                timings.append((time.perf_counter_ns()-start)/1e6)
                distance.append(abs(center-fish))
                outside += abs(center-fish) > width/2
                if not d or d["fish_x"] is None:
                    lost += 1
                    if ctl.previous is not None and not ctl.pulsing and t-ctl.previous < .045:
                        cmd = ctl.choose(t, ctl.tracker.width)
                    elif t-last_good >= (.035 if ctl.pulsing else .085):
                        cmd = False
                        ctl.command(t, cmd)
                    else:
                        cmd = ctl.hold
                else:
                    last_good = t
                    err = max(abs(d["bar_c"]-x+.5), abs(d["fish_x"]-fish+.5))
                    wrong += err > 5
                    cmd = ctl.step(d["bar_c"], d["fish_x"], d["bar_r"]-d["bar_l"]+1, t,
                                   partial=d.get("source") == "partial")
                pending.append((t+model["delay"], cmd))
    return dict(frames=len(timings), lost=lost, wrong=wrong,
                centered_px=round(float(np.mean(distance)), 3),
                inside_pct=round(100*(1-outside/len(timings)), 2),
                median_ms=round(float(np.median(timings)), 3),
                p95_ms=round(float(np.percentile(timings, 95)), 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=19)
    parser.add_argument("--rod", default="general", choices=["general", "normal", "merlin", "custom:A"])
    args = parser.parse_args()
    print(json.dumps(run(seed=args.seed, rod=args.rod), indent=2))

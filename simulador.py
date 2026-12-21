"""Comparação offline. Não abre captura nem envia comandos ao jogo."""

import argparse
from collections import deque
import json
import math
from pathlib import Path
from statistics import mean
import time

import fisch
import fisica

ROOT = Path(__file__).resolve().parent
PROFILES = [
    None,
    (0.150, 0.50),
    (0.115, 0.65),
    (0.125, 0.55),
    (0.14, 0.70),
    (0.105, 0.45),
    (0.13, 0.50),
    (0.120, 0.60),
]


def scenarios(root, fallback, zigzag=False):
    models, traces = [], []
    for path in sorted((root / "calibracoes").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for trial in data.get("trials", []):
            frames = trial.get("frames", [])
            if len(frames) < 12 or not trial.get("inputs"):
                continue
            size = data.get("screen") or 1920
            scale = 1920 / (size[0] if isinstance(size, list) else size)
            model = fisica.fit([trial], 1920, data.get("hold_right", True))
            if not model:
                continue
            for k in ("left", "right"):
                model[k] *= scale
            models.append(model)
            start = next(i for i, row in enumerate(frames) if abs(row[1] - frames[0][1]) >= 3)
            t0, _, _, y0 = frames[start]
            traces.append(
                ("gravado", [(t - t0, (y - y0) * scale) for t, _, _, y in frames[start:]])
            )
    if not models:
        models = [fallback]
    if zigzag:
        cases = []
        for fps in (60, 120):
            for period, speed in [
                (0.08, 640),
                (0.13, 600),
                (0.19, 480),
                (0.24, 350),
                (0.29, 300),
                (0.36, 270),
                (0.12, 320),
                (0.45, 220),
            ]:
                y, path = 0.0, []
                for i in range(3 * fps):
                    y += speed * (1 if int(i / fps / period) % 2 == 0 else -1) / fps
                    path.append((i / fps, y))
                cases.extend((m, "zigzag", path, w, False) for m in models for w in (36, 80, 136))
        return cases
    for fps in (60, 120):
        for speed, duration in ((95, 0.5), (160, 0.42), (250, 0.4), (350, 0.22)):
            y, path = 0.0, []
            for i in range(3 * fps):
                t = i / fps
                y += speed * (0, 1, -1, 0, -1, 1)[int(t / duration) % 6] / fps
                path.append((t, y))
            traces.append(("virada", path))
        for distance in (40, 110):
            traces.append(
                ("parada", [(i / fps, distance * min(1, i / fps / 0.45)) for i in range(3 * fps)])
            )
    return [
        (m, name, trace, width, stress)
        for m in models
        for name, trace in traces
        for width in (40, 80, 160)
        for stress in (False, True)
    ]


def simulate(model, name, trace, width, stress, reference, profile):
    ctl = (
        fisica.Predictive(reference, 1920, True, *profile)
        if profile
        else fisch.PrecisionController()
    )
    ctl.model, ctl.screen = reference, 1920
    queue = deque()
    t0 = x = v = 0.0
    down = False
    errors, late, overshoots, reactions, recovery = [], [], [], [], []
    lost_at = turn_at = None
    previous = direction = 0.0
    elapsed = 0
    last_good = 0.0
    for i, (t, fish) in enumerate(trace):
        while queue and queue[0][0] <= t:
            stamp, action = queue.popleft()
            dx, v = fisica.advance(model, v, down, stamp - t0)
            x += dx
            t0, down = stamp, action
        dx, v = fisica.advance(model, v, down, t - t0)
        x += dx
        t0 = t
        w = width[i] if isinstance(width, list) else width
        if stress and i % 90 >= 55:
            w = max(24, w // 2)
        error = x - fish
        errors.append(abs(error))
        late.append(abs(error) > w / 2)
        if name == "parada" and t >= 0.45:
            overshoots.append(error)
        delta = fish - previous
        previous = fish
        if abs(delta) > 0.01:
            if delta * direction < 0:
                turn_at = t
            direction = delta
        age = 0.002 + 0.009 * (0.5 + 0.5 * math.sin(i * 0.12)) if stress else 0.0
        gap = stress and 30 <= i % 97 < 33
        if gap and lost_at is None:
            lost_at = t
        if not gap and lost_at is not None and not late[-1]:
            recovery.append(t - lost_at)
            lost_at = None
        start = time.perf_counter_ns()
        if gap:
            if profile and not ctl.pulsing and t + age - ctl.previous < 0.045:
                action = ctl.choose(t + age, w)
            elif t + age - last_good >= (0.035 if ctl.pulsing else 0.085):
                action = False
                if profile:
                    ctl.command(t + age, False)
                else:
                    ctl.last = None
            else:
                action = ctl.hold
        else:
            last_good = t + age
            args = (round(x) + 400, round(fish) + 400, w, t + age)
            action = ctl.step(*args, age=age) if profile else ctl.step(*args)
        elapsed += time.perf_counter_ns() - start
        if turn_at is not None and not gap and action == (direction > 0):
            reactions.append(t + age - turn_at)
            turn_at = None
        arrival = t + age + model["delay"] + (0.012 if stress and t > 1.5 else 0.0)
        queue.append((arrival, action))
    result = dict(
        error_px=mean(errors), outside_pct=100 * mean(late), cpu_us=elapsed / len(trace) / 1000
    )
    if overshoots:
        tail = errors[len(errors) // 2 :]
        result.update(overshoot_px=max(0, max(overshoots)), stationary_error_px=mean(tail))
    if reactions:
        result["reaction_ms"] = 1000 * mean(reactions)
    if recovery:
        result["recovery_ms"] = 1000 * mean(recovery)
    if lost_at is not None:
        result["unrecovered"] = 1
    return result


def summarize(rows):
    keys = set().union(*rows)
    return {
        k: round(mean(r[k] for r in rows if k in r), 4) for k in sorted(keys) if k != "unrecovered"
    } | {"unrecovered": sum(r.get("unrecovered", 0) for r in rows)}


def replay(root, reference):
    """Validação separada com alvos e larguras do histórico. Não participa do ajuste."""
    results = {"anterior": [], "preditivo": []}
    for path in sorted((root / "auditoria").glob("reel-*.json"))[-20:]:
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = [r for r in data["decisions"] if "raw_width" in r and "fish" in r]
        if len(rows) < 30 or data.get("status") != "ended":
            continue
        scale = 1920 / data["screen"]
        x0 = rows[0]["raw_center"]
        trace = [(row["t"] - rows[0]["t"], (row["fish"] - x0) * scale) for row in rows]
        widths = [row["raw_width"] * scale for row in rows]
        for label, profile in zip(results, PROFILES[:2]):
            results[label].append(
                simulate(reference, "historico", trace, widths, False, reference, profile)
            )
    if not results["anterior"]:
        raise SystemExit("Não há pescas concluídas com dados suficientes.")
    return {
        "reels": len(results["anterior"]),
        "metrics": {k: summarize(v) for k, v in results.items()},
    }


def bosses(reference):
    """Ensaio em malha fechada com perturbações independentes da previsão."""
    rows = []
    for fps in (60, 120):
        for period in (.18, .28, .42, .64):
            for direction in (-1, 1):
                for slowdown in (1., .5, .25):
                    for push in (0, 1):
                        ctl = fisica.Predictive(reference, 1920, external_clock=True)
                        recovery = fisica.HoldRecovery(1920, reference, True)
                        dt = 1/fps
                        scheduled = deque([False]*round(reference["delay"]*fps))
                        x, v = 403., 0.
                        errors, outside = [], []
                        for i in range(6*fps):
                            t = i*dt
                            fish = 403+direction*min(62, 120*period)*math.sin(t*math.pi/period)
                            if push and i in (fps, 3*fps, 5*fps):
                                x += direction*(65 if i != 3*fps else -85)
                            slow = slowdown if 1.25 < t < 4.75 else 1.
                            force = reference["right"] if scheduled.popleft() else -reference["left"]
                            if push and (2.2 < t < 2.34 or 4 < t < 4.16):
                                force += direction*(820 if t < 3 else -870)
                            v = max(-240., min(240., v+(force*slow-v*.22)*dt))
                            x = min(681., max(125., x+v*dt))
                            if x in (125., 681.):
                                v = 0.
                            width = 146 if t < .8 else round(95+42*math.cos(8*t))
                            cut = round(width*.38) if 2.65 < t < 2.92 else 0
                            center = round(x+direction*cut/2)
                            width -= cut
                            errors.append(abs(center-fish))
                            outside.append(errors[-1] > width/2)
                            command = ctl.step(center, round(fish), width, t)
                            down, _ = recovery.update(t, command, center, fish, width, 806)
                            ctl.command(t, down)
                            scheduled.append(down)
                        rows.append(dict(error_px=mean(errors), outside_pct=100*mean(outside)))
    return dict(cases=len(rows), error_px=round(mean(r["error_px"] for r in rows), 4),
                outside_pct=round(mean(r["outside_pct"] for r in rows), 4))


def extreme(reference):
    """Perturbações severas com comandos atrasados e quadros perdidos.

    A dinâmica avança em passos de 1/120 s, inclusive entre leituras.
    O controlador recebe somente posições inteiras e o instante de captura.
    """
    results = {}
    for fps in (24, 60, 120):
        for slow in (.05, .25, 1.):
            rows = []
            for sign in (-1, 1):
                for period in (.16, .37, .68):
                    for push in (False, True):
                        ctl = fisica.Predictive(reference, 1920, external_clock=True)
                        recovery = fisica.HoldRecovery(1920, reference, True)
                        x, v = 403., 0.
                        queue = deque()
                        down = False
                        errors, outside = [], []
                        for i in range(720):
                            t = i/120
                            while queue and queue[0][0] <= t:
                                down = queue.popleft()[1]
                            if push and i in (168, 444):
                                x += sign*(64 if i == 168 else -87)
                            force = reference["right"] if down else -reference["left"]
                            power = slow if 1.1 < t < 4.3 else 1.
                            v = max(-235., min(235., v+(force*power-v*.18)/120))
                            x = min(665., max(141., x+v/120))
                            if x in (141., 665.):
                                v = 0.
                            fish = 403 + sign*(48*math.sin(t*math.pi/period)+19*math.sin(t*5))
                            width = 200 if t < 1.5 else round(123+76*math.cos(9*t))
                            if 2.8 < t < 3.4 or 4.9 < t < 5.2:
                                width = 20
                            cut = round(width*.37) if 2.1 < t < 2.35 else 0
                            center = x+sign*cut/2
                            width -= cut
                            errors.append(abs(center-fish))
                            outside.append(errors[-1] > width/2)
                            if i % (120//fps) or 90 <= i % 149 < 98:
                                continue
                            age = .004 + .003*math.sin(t*7)
                            command = ctl.step(round(center), round(fish), width, t+age, age)
                            action, _ = recovery.update(t+age, command, round(center),
                                                        round(fish), width, 806)
                            ctl.command(t+age, action)
                            queue.append((t+age+reference["delay"], action))
                        rows.append(dict(error_px=mean(errors), outside_pct=100*mean(outside)))
            results[f"{fps}fps/{slow:g}"] = dict(
                cases=len(rows), error_px=round(mean(r["error_px"] for r in rows), 4),
                outside_pct=round(mean(r["outside_pct"] for r in rows), 4))
    return dict(cases=sum(r["cases"] for r in results.values()),
                error_px=round(mean(r["error_px"] for r in results.values()), 4),
                outside_pct=round(mean(r["outside_pct"] for r in results.values()), 4),
                groups=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--zigzag", action="store_true", help="Comparar inversões rápidas sucessivas"
    )
    parser.add_argument("--rapido", action="store_true")
    parser.add_argument(
        "--auditoria", action="store_true", help="Reproduzir as últimas pescas registradas"
    )
    parser.add_argument("--boss", action="store_true", help="Simular empurrões, lentidão e cortes")
    parser.add_argument("--extremo", action="store_true",
                        help="Boss a 24–120 FPS, quedas, encolhimento de 90%% e lentidão de 95%%")
    args = parser.parse_args()
    settings = ROOT / "ajustes.json"
    cfg = json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
    ref = cfg.get("physics") or fisch.DEFAULTS["physics"]
    if not fisica.valid(ref):
        parser.error("Calibre a física padrão antes de simular.")
    ref = dict(
        ref,
        left=ref["left"] * 1920 / ref["screen"],
        right=ref["right"] * 1920 / ref["screen"],
        screen=1920,
    )
    if args.extremo:
        print(json.dumps(extreme(ref), indent=2))
        return
    if args.boss:
        print(json.dumps(bosses(ref), indent=2))
        return
    if args.auditoria:
        print(json.dumps(replay(ROOT, ref), indent=2))
        return
    cases = scenarios(ROOT, ref, args.zigzag)
    if args.zigzag:
        print(
            json.dumps(
                {
                    name: summarize([simulate(*case, ref, profile) for case in cases])
                    for name, profile in zip(("classic", "predictive"), PROFILES[:2])
                }
                | {"cases": len(cases)},
                indent=2,
            )
        )
        return
    results = []
    for profile in PROFILES[:2] if args.rapido else PROFILES:
        rows = [simulate(*case, ref, profile) for case in cases]
        stats = summarize(rows)
        score = (
            stats["error_px"]
            + 0.6 * stats["outside_pct"]
            + 0.2 * stats["overshoot_px"]
            + stats["stationary_error_px"]
            + 100 * stats["unrecovered"] / len(rows)
        )
        results.append(
            dict(
                profile=profile,
                score=round(score, 4),
                mean=stats,
                groups={
                    g: summarize([row for row, c in zip(rows, cases) if c[1] == g])
                    for g in sorted({c[1] for c in cases})
                },
            )
        )
    print(
        json.dumps(
            dict(
                runs=len(cases) * len(results),
                ranking=sorted(results, key=lambda item: item["score"]),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

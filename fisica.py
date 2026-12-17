"""Identificação da dinâmica horizontal a partir de posições e comandos datados."""
from datetime import datetime, timezone
import json
import math

import numpy as np

# Acelerações em px/s² na tela de referência, resistência em 1/s, atraso em s.
LIMITS = {"right": (50, 200000), "left": (50, 200000), "drag": (0, 40),
          "delay": (0, .15), "screen": (100, 32768), "score": (.55, 1),
          "peak_right": (1, 100000), "peak_left": (1, 100000)}


def valid(model):
    return (isinstance(model, dict) and set(model) == set(LIMITS)
            and all(type(model[k]) in (int, float) and lo <= model[k] <= hi
                    for k, (lo, hi) in LIMITS.items()))


def selected(cfg):
    if not cfg["use_physics"]:
        return {}
    preset = cfg["presets"].get(cfg["rod"], {})
    if preset.get("own_physics") and preset.get("physics"):
        return preset["physics"]
    return cfg["physics"]


class BarTracker:
    """Reconstrói por pouco tempo uma só borda coberta pelo marcador e a seta."""
    def __init__(self):
        self.last = None
        self.speed = 0.
        self.visible = None

    def update(self, now, center, width, fish):
        dt = now - self.last if self.last is not None else 0.
        if 0 < dt < .075:
            expected = self.center + self.speed * dt
            loss = self.width - width
            # Se as duas bordas encolheram juntas, aceite a nova largura.
            # Na oclusão, só a borda próxima do peixe parece se mover.
            if (fish is not None and now - self.visible <= .085
                    and max(5, self.width*.04) < loss < self.width*.48):
                side = 1 if center > expected else -1
                restored = center - side*loss/2
                near_edge = (expected - fish)*side
                if (abs(restored - expected) < max(2., loss*.24)
                        and abs(near_edge - self.width/2) <= loss + 8):
                    self.last, self.center = now, restored
                    return restored, self.width
            weight = dt / (.025 + dt)
            self.speed += weight * ((center-self.center)/dt - self.speed)
        else:
            self.speed = 0.
        self.last = self.visible = now
        self.center, self.width = center, width
        return center, width


def _windows(trial, hold_right):
    """Diferenças de velocidade em dois intervalos adjacentes de 65 a 100 ms."""
    if len(trial["frames"]) < 12 or len(trial["inputs"]) < 5:
        return
    # Preserve os dados brutos no JSON. Aplique às medições o mesmo filtro
    # usado pelo controle ao vivo, antes de derivar a velocidade.
    t, x, w, fish = np.asarray(trial["frames"], float).T.copy()
    # Para rejeitar saltos mantenha a largura medida. Uma borda inferida
    # ajuda a guiar a barra, mas não confirma a aceleração nesse trecho.
    tracker = BarTracker()
    for n in range(len(t)):
        x[n], _ = tracker.update(t[n], x[n], w[n], fish[n])
    commands, held = np.asarray(trial["inputs"], float).T
    if np.any(np.diff(t) <= 0):
        return
    # A barra pode aparecer bloqueada no início. Comandos durante esse
    # intervalo não medem a resposta da vara e reduziriam a força estimada.
    moving = np.flatnonzero(abs(x-x[0]) >= 3)
    if not len(moving):
        return
    # Descarte bordas, falhas de leitura, saltos de skin e lacunas.
    bad = (np.diff(t) > .075) | (abs(np.diff(w)) > np.maximum(6, w[:-1]*.12))
    bad |= abs(np.diff(x)) > 8 + 4500*np.diff(t)
    excluded = np.zeros(len(t), dtype=bool)
    excluded[trial.get("excluded", [])] = True
    bad |= excluded[:-1] | excluded[1:]
    invalid = np.r_[0, bad.cumsum()]
    i = np.arange(len(t))
    # Intervalos maiores reduzem o efeito do arredondamento em pixels.
    # Em reels curtos preserve amostras independentes para a validação.
    interval = .065 if t[-1] - t[moving[0]] < 2. else .100
    j = np.searchsorted(t, t + interval)
    k = np.searchsorted(t, t[np.minimum(j, len(t)-1)] + interval)
    ok = (k < len(t)) & (t > commands[0] + .15) & (i >= moving[0])
    i, j, k = i[ok], j[ok], k[ok]
    ok = (invalid[k] == invalid[i]) & (t[k]-t[i] < 2*interval + .08)
    i, j, k = i[ok], j[ok], k[ok]
    if len(i) < 8:
        return
    dt1, dt2 = t[j]-t[i], t[k]-t[j]
    dt = (dt1 + dt2) / 2
    def slope_change(y):
        return ((y[k]-y[j])/dt2 - (y[j]-y[i])/dt1) / dt

    acceleration = slope_change(x)
    # Integre x para obter a velocidade média com o mesmo peso triangular.
    speed = slope_change(np.r_[0., np.cumsum(np.diff(t)*(x[1:]+x[:-1])*.5)])
    # Segunda integral de um degrau. Atrasar os comandos permite testar a
    # latência de ponta a ponta sem arredondar cliques para quadros inteiros.
    transitions = np.diff((held == hold_right).astype(float), prepend=0.)
    def right_fraction(delay):
        integral = np.zeros_like(t)
        for stamp, change in zip(commands, transitions):
            integral += .5 * change * np.maximum(t - stamp - delay, 0.)**2
        return np.clip(slope_change(integral), 0., 1.)
    return acceleration, speed, right_fraction, t[i], t[k]


def fit(trials, screen, hold_right):
    """Ajuste robusto de a = força do comando - resistência * velocidade."""
    parts = [p for trial in trials if (p := _windows(trial, hold_right))]
    if not parts:
        return None
    a = np.concatenate([p[0] for p in parts])
    v = np.concatenate([p[1] for p in parts])
    # Separe a parte final para validação, sem janelas sobrepostas ao treino.
    split = int(len(a)*.67)
    starts, ends = [], []
    offset = 0.
    for _, _, _, start, end in parts:
        starts.extend(start + offset)
        ends.extend(end + offset)
        offset += end[-1]
    test_start = int(np.searchsorted(starts, ends[split-1], side="right"))
    if (len(a) < 48 or test_start + 10 > len(a) or np.std(v) < 30
            or ends[-1] - starts[0] < 1.25):
        return None
    best = None
    for ms in range(0, 151, 5):
        fraction = np.concatenate([p[2](ms/1000) for p in parts])
        X = np.column_stack((fraction, fraction-1, -v))
        train = np.arange(split)
        if np.std(fraction[train]) < .18:
            continue
        for _ in range(3):
            beta = np.linalg.lstsq(X[train], a[train], rcond=None)[0]
            if beta[2] < 0:
                beta[:2] = np.linalg.lstsq(X[train, :2], a[train], rcond=None)[0]
                beta[2] = 0
            residual = abs(X[:split] @ beta - a[:split])
            train = np.flatnonzero(residual <= np.percentile(residual, 90))
        loss = np.mean(residual[train]**2)
        if best is None or loss < best[0]:
            best = loss, ms, beta, X
    if best is None:
        return None
    _, ms, beta, X = best
    test = slice(test_start, None)
    if np.std(a[test]) < 100 or np.std(X[test, 0]) < .15:
        return None
    score = 1 - np.mean((X[test] @ beta - a[test])**2) / np.var(a[test])
    model = dict(right=float(beta[0]), left=float(beta[1]), drag=float(beta[2]),
                 delay=ms/1000, score=float(score), screen=screen,
                 peak_right=float(np.percentile(v, 98)), peak_left=float(-np.percentile(v, 2)))
    return model if valid(model) else None


def advance(model, speed, right, dt):
    """Deslocamento e velocidade após dt sob comando constante, sem colisão."""
    force = model["right"] if right else -model["left"]
    drag = model["drag"]
    if drag < 1e-6:
        return speed*dt + .5*force*dt*dt, speed + force*dt
    dv = (force - drag*speed) * (-math.expm1(-drag*dt) / drag)
    return (force*dt - dv)/drag, speed + dv


def braking(model, speed, screen):
    """Distância até inverter o sentido, incluindo o atraso efetivo medido."""
    scale = screen / model["screen"]
    v = speed / scale
    force = model["left"] if v > 0 else model["right"]
    drag = model["drag"]
    t = abs(v) / force
    if drag >= 1e-6:
        t = math.log1p(drag*t) / drag
    distance, _ = advance(model, v, v < 0, t)
    return scale * (v*model["delay"] + distance)


def archive(settings, record):
    directory = settings.parent / "calibracoes"
    directory.mkdir(exist_ok=True)
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ.json")
    path = directory / name
    write_record(path, record)
    return path


def write_record(path, record):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(record, ensure_ascii=False, allow_nan=False))
    temp.replace(path)


def finish_archive(path, record, shots):
    """Preserve os dados numéricos mesmo se não for possível gravar PNGs."""
    record["screenshots"] = []
    write_record(path, record)
    if not shots:
        return
    try:
        from PIL import Image
        folder = path.with_suffix("")
        folder.mkdir(exist_ok=True)
        for i, (meta, image) in enumerate(shots):
            output = folder / f"{i:02d}-{meta['stage']}.png"
            Image.fromarray(image).save(output, compress_level=1)
            record["screenshots"].append(dict(meta, file=str(output.relative_to(path.parent))))
    except (ImportError, OSError, ValueError, TypeError) as exc:
        record["screenshot_error"] = str(exc)
    write_record(path, record)

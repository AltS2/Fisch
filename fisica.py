"""Identificação da dinâmica horizontal a partir de posições e comandos datados."""

from datetime import datetime, timezone
import json
import math

import numpy as np

# Acelerações em px/s² na tela de referência, resistência em 1/s, atraso em s.
LIMITS = {
    "right": (50, 200000),
    "left": (50, 200000),
    "drag": (0, 40),
    "delay": (0, 0.15),
    "screen": (100, 32768),
    "score": (0.55, 1),
    "peak_right": (1, 100000),
    "peak_left": (1, 100000),
}


def valid(model):
    return (
        isinstance(model, dict)
        and set(model) == set(LIMITS)
        and all(
            type(model[k]) in (int, float) and lo <= model[k] <= hi
            for k, (lo, hi) in LIMITS.items()
        )
    )


def selected(cfg):
    if not cfg["use_physics"]:
        return {}
    preset = cfg["presets"].get(cfg["rod"], {})
    if preset.get("own_physics") and preset.get("physics"):
        return preset["physics"]
    return cfg["physics"]


class HoldRecovery:
    """Confira na imagem se um pressionamento sustentado fez efeito."""

    def __init__(self, screen, model, hold_right):
        self.direction = 1 if hold_right else -1
        self.scale = screen / 1920
        self.delay = model["delay"] if model else .08
        self.pending = False
        self.retry_at = self.cooldown = -math.inf
        self.start = self.mid = None
        self.last = -math.inf

    def reset_samples(self):
        self.start = self.mid = None

    def update(self, now, down, bar, fish, width, region_width, confirmed=True):
        # A soltura dura ao menos dois quadros a 60 Hz. Só volte a
        # pressionar se o controle ainda pedir isso com uma leitura nova.
        if not down:
            self.pending = False
            self.reset_samples()
            return False, None
        if self.pending:
            if now < self.retry_at or not confirmed:
                return False, "released"
            self.pending = False
            return True, "retry"

        sign = self.direction
        room = (region_width - bar if sign > 0 else bar) - width/2
        distance = sign*(fish-bar)
        if (not confirmed or now < self.cooldown or room <= region_width*.04
                or distance < max(10*self.scale, min(width*.18, 36*self.scale))):
            self.reset_samples()
            return True, None

        # Meça o movimento observado, sem usar a velocidade que o próprio
        # modelo atribui ao comando. Descarte lacunas e mudanças de tamanho.
        if (self.start is None or now-self.last > .085
                or abs(width-self.start[2]) > max(5, width*.06)):
            self.start = (now, bar, width)
            self.mid = None
        self.last = now
        t, x, _ = self.start
        if self.mid is None and now-t >= self.delay+.045:
            self.mid = (now, bar)
        if self.mid is None or now-self.mid[0] < .105:
            return True, None
        tm, xm = self.mid
        self.reset_samples()
        progress = sign*(bar-xm)
        early = sign*(xm-x)/(tm-t)
        late = progress/(now-tm)
        # Uma barra ainda indo para o lado errado pode estar freando.
        # Só intervenha quando parada ou se afastando sem desacelerar.
        if progress > max(1, 1.5*self.scale) or late-early > 32*self.scale:
            return True, None
        self.pending = True
        self.retry_at = now+.035
        self.cooldown = now+.38
        return False, "release"


class BarTracker:
    """Reconstrói por pouco tempo uma só borda coberta pelo marcador e a seta."""

    def __init__(self):
        self.last = None
        self.speed = 0.0
        self.visible = None

    def update(self, now, center, width, fish):
        dt = now - self.last if self.last is not None else 0.0
        if 0 < dt < 0.075:
            expected = self.center + self.speed * dt
            loss = self.width - width
            # Se as duas bordas encolheram juntas, aceite a nova largura.
            # Na oclusão, só a borda próxima do peixe parece se mover.
            if (
                fish is not None
                and now - self.visible <= 0.085
                and max(5, self.width * 0.04) < loss < self.width * 0.48
            ):
                side = 1 if center > expected else -1
                restored = center - side * loss / 2
                near_edge = (expected - fish) * side
                if (
                    abs(restored - expected) < max(2.0, loss * 0.24)
                    and abs(near_edge - self.width / 2) <= loss + 8
                ):
                    self.last, self.center = now, restored
                    return restored, self.width
            weight = dt / (0.025 + dt)
            self.speed += weight * ((center - self.center) / dt - self.speed)
        else:
            self.speed = 0.0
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
    moving = np.flatnonzero(abs(x - x[0]) >= 3)
    if not len(moving):
        return
    # Descarte bordas, falhas de leitura, saltos de skin e lacunas.
    bad = (np.diff(t) > 0.075) | (abs(np.diff(w)) > np.maximum(6, w[:-1] * 0.12))
    bad |= abs(np.diff(x)) > 8 + 4500 * np.diff(t)
    excluded = np.zeros(len(t), dtype=bool)
    excluded[trial.get("excluded", [])] = True
    bad |= excluded[:-1] | excluded[1:]
    invalid = np.r_[0, bad.cumsum()]
    i = np.arange(len(t))
    # Intervalos maiores reduzem o efeito do arredondamento em pixels.
    # Em reels curtos preserve amostras independentes para a validação.
    interval = 0.065 if t[-1] - t[moving[0]] < 2.0 else 0.100
    j = np.searchsorted(t, t + interval)
    k = np.searchsorted(t, t[np.minimum(j, len(t) - 1)] + interval)
    ok = (k < len(t)) & (t > commands[0] + 0.15) & (i >= moving[0])
    i, j, k = i[ok], j[ok], k[ok]
    ok = (invalid[k] == invalid[i]) & (t[k] - t[i] < 2 * interval + 0.08)
    i, j, k = i[ok], j[ok], k[ok]
    if len(i) < 8:
        return
    dt1, dt2 = t[j] - t[i], t[k] - t[j]
    dt = (dt1 + dt2) / 2

    def slope_change(y):
        return ((y[k] - y[j]) / dt2 - (y[j] - y[i]) / dt1) / dt

    acceleration = slope_change(x)
    # Integre x para obter a velocidade média com o mesmo peso triangular.
    speed = slope_change(np.r_[0.0, np.cumsum(np.diff(t) * (x[1:] + x[:-1]) * 0.5)])
    # Segunda integral de um degrau. Atrasar os comandos permite testar a
    # latência de ponta a ponta sem arredondar cliques para quadros inteiros.
    transitions = np.diff((held == hold_right).astype(float), prepend=0.0)

    def right_fraction(delay):
        integral = np.zeros_like(t)
        for stamp, change in zip(commands, transitions):
            integral += 0.5 * change * np.maximum(t - stamp - delay, 0.0) ** 2
        return np.clip(slope_change(integral), 0.0, 1.0)

    return acceleration, speed, right_fraction, t[i], t[k]


def fit(trials, screen, hold_right):
    """Ajuste robusto de a = força do comando - resistência * velocidade."""
    parts = [p for trial in trials if (p := _windows(trial, hold_right))]
    if not parts:
        return None
    a = np.concatenate([p[0] for p in parts])
    v = np.concatenate([p[1] for p in parts])
    # Separe a parte final para validação, sem janelas sobrepostas ao treino.
    split = int(len(a) * 0.67)
    starts, ends = [], []
    offset = 0.0
    for _, _, _, start, end in parts:
        starts.extend(start + offset)
        ends.extend(end + offset)
        offset += end[-1]
    test_start = int(np.searchsorted(starts, ends[split - 1], side="right"))
    if len(a) < 48 or test_start + 10 > len(a) or np.std(v) < 30 or ends[-1] - starts[0] < 1.25:
        return None
    best = None
    for ms in range(0, 151, 5):
        fraction = np.concatenate([p[2](ms / 1000) for p in parts])
        X = np.column_stack((fraction, fraction - 1, -v))
        train = np.arange(split)
        if np.std(fraction[train]) < 0.18:
            continue
        for _ in range(3):
            beta = np.linalg.lstsq(X[train], a[train], rcond=None)[0]
            if beta[2] < 0:
                beta[:2] = np.linalg.lstsq(X[train, :2], a[train], rcond=None)[0]
                beta[2] = 0
            residual = abs(X[:split] @ beta - a[:split])
            train = np.flatnonzero(residual <= np.percentile(residual, 90))
        loss = np.mean(residual[train] ** 2)
        if best is None or loss < best[0]:
            best = loss, ms, beta, X
    if best is None:
        return None
    _, ms, beta, X = best
    test = slice(test_start, None)
    if np.std(a[test]) < 100 or np.std(X[test, 0]) < 0.15:
        return None
    score = 1 - np.mean((X[test] @ beta - a[test]) ** 2) / np.var(a[test])
    model = dict(
        right=float(beta[0]),
        left=float(beta[1]),
        drag=float(beta[2]),
        delay=ms / 1000,
        score=float(score),
        screen=screen,
        peak_right=float(np.percentile(v, 98)),
        peak_left=float(-np.percentile(v, 2)),
    )
    return model if valid(model) else None


def advance(model, speed, right, dt):
    """Deslocamento e velocidade após dt sob comando constante, sem colisão."""
    force = model["right"] if right else -model["left"]
    drag = model["drag"]
    if drag < 1e-6:
        return speed * dt + 0.5 * force * dt * dt, speed + force * dt
    dv = (force - drag * speed) * (-math.expm1(-drag * dt) / drag)
    return (force * dt - dv) / drag, speed + dv


def braking(model, speed, screen):
    """Distância até inverter o sentido, incluindo o atraso efetivo medido."""
    scale = screen / model["screen"]
    v = speed / scale
    force = model["left"] if v > 0 else model["right"]
    drag = model["drag"]
    t = abs(v) / force
    if drag >= 1e-6:
        t = math.log1p(drag * t) / drag
    distance, _ = advance(model, v, v < 0, t)
    return scale * (v * model["delay"] + distance)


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


class MotionFilter:
    """Kalman de posição e velocidade. O peixe pode mudar de direção sem aviso."""

    def __init__(self, x):
        self.x, self.v = x, 0.0
        self.p, self.c, self.s = 0.3, 0.0, 9000.0

    def update(self, x, dt, dx, velocity, noise, variance=0.18):
        residual = x - self.x - dx
        q = (noise * dt) ** 2
        p = self.p + dt * (2 * self.c + dt * self.s) + 0.25 * dt * dt * q
        c = self.c + dt * (self.s + 0.5 * q)
        s = self.s + q
        k, j = p / (p + variance), c / (p + variance)
        self.x = self.x + dx + k * residual
        self.v = velocity + j * residual
        self.p, self.c, self.s = k * variance, c * (1 - k), max(0.0, s - j * c)
        return residual


class Predictive:
    """MPC com horizonte móvel. Posições em pixels físicos, tempos em segundos."""

    def __init__(
        self, model, screen, hold_right=True, lead=0.15, anticipation=0.50, external_clock=False
    ):
        from collections import deque

        self.model, self.screen, self.hold_right = model.copy(), screen, hold_right
        self.scale = screen / model["screen"]
        self.base = dict(model, right=model["right"] * self.scale, left=model["left"] * self.scale)
        self.live = self.base.copy()
        self.lead, self.anticipation = lead, anticipation
        self.commands = deque(maxlen=256)
        self.tracker = BarTracker()
        self.last = self.previous = None
        self.pulsing = self.hold = False
        self.balance = 0.0
        self.period = 0.012
        self.age = 0.0
        self.external_clock = external_clock
        self.lags = sorted(
            set(max(0.0, min(0.15, self.base["delay"] + i * 0.01)) for i in range(-4, 5))
        )
        self.loss = [0.0] * len(self.lags)
        self.count = 0
        self.flip_at = self.zigzag_until = -100.0
        self.previous_direction = 0
        self.turn_x = None
        self.midpoint = None
        self.history = deque(maxlen=160)
        self.last_fit = -1.0
        self.mobility = 1.
        self.run_since = self.run_direction = 0
        self.resized_at = -math.inf
        self.weak_votes = 0
        self.last_probe = -math.inf
        self.mobility_at = self.pushed_at = -math.inf
        self.weak_at = -math.inf
        self.peaks = [0.0, 0.0]
        self.plateau = [0, 0]
        self.limits = [math.inf, math.inf]

    def command(self, t, down):
        right = down == self.hold_right
        if not self.commands or self.commands[-1][1] != right:
            self.commands.append((t, right))
        while len(self.commands) > 1 and self.commands[1][0] < t - 0.55:
            self.commands.popleft()

    def dynamics(self):
        """Separe a mobilidade momentânea das forças estimadas na calibração."""
        if self.mobility >= .98:
            return self.live
        return dict(self.live, left=self.live["left"]*self.mobility,
                    right=self.live["right"]*self.mobility)

    def probe(self, t):
        # Comando sustentado: a curvatura em uma janela longa permite detectar
        # forças pequenas mesmo com posições arredondadas e larguras variáveis.
        h = self.history
        if (not self.commands or t-self.last_probe < .05 or t-h[0][0] < .235
                or t-self.commands[-1][0] < self.live["delay"]+.235):
            return
        self.last_probe = t
        _, right = self.commands[-1]
        sign = 1 if right else -1
        key = "right" if right else "left"
        mid = next(row for row in reversed(h) if row[0] <= t-.110)
        first = next(row for row in reversed(h) if row[0] <= t-.230)
        a, b = mid[0]-first[0], t-mid[0]
        v0 = (mid[1]-first[1])/a
        v1 = (h[-1][1]-mid[1])/b
        # Uma barra imóvel contra o limite não informa a força disponível.
        if (max(abs(v0), abs(v1)) < 1e-6
                or abs(v1) >= self.base["peak_"+key]*self.scale*.90):
            return
        accel = 2*(v1-v0)/(a+b) + self.live["drag"]*(v1+v0)*.5
        ratio = sign*accel/self.live[key]
        if not -.24 <= ratio <= 1.55:
            self.weak_votes = 0
            return
        if ratio < .60:
            self.weak_votes = (self.weak_votes if t-self.mobility_at < .18 else 0)+1
            self.mobility_at = t
        else:
            self.weak_votes = 0
        if self.weak_votes >= 2 or self.mobility < .98:
            self.mobility += .5*(min(1., max(.05, ratio))-self.mobility)
            self.mobility_at = t

    def propagate(self, t0, t1, velocity, lag):
        """Inclui só comandos já enviados. O atraso não entra duas vezes."""
        m = self.dynamics()
        start, end = t0 - lag, t1 - lag
        distance, right = 0.0, not self.hold_right
        for t, state in self.commands:
            if t >= end:
                break
            if t > start:
                dx, velocity = advance(m, velocity, right, t - start)
                distance += dx
                start = t
            right = state
        dx, velocity = advance(m, velocity, right, end - start)
        return distance + dx, velocity

    def learn(self, t, x, width):
        # Duas velocidades médias consecutivas. Rejeite oclusões e colisões.
        h = self.history
        if h and (abs(width - h[-1][2]) > max(8, 0.14 * width) or t - h[-1][0] > 0.05):
            h.clear()
        h.append((t, x, width))
        self.probe(t)
        if t - self.last_fit < 0.04 or t - h[0][0] < 0.155 or not self.commands:
            return
        self.last_fit = t
        mid = next(row for row in reversed(h) if row[0] <= t - 0.065)
        first = next((row for row in reversed(h) if row[0] <= mid[0] - 0.065), None)
        if not first:
            return
        a, b = mid[0] - first[0], t - mid[0]
        v0, v1 = (mid[1] - first[1]) / a, (x - mid[1]) / b
        accel = 2 * (v1 - v0) / (a + b)
        if (
            abs(accel) > 2 * max(self.base["right"], self.base["left"])
            or max(abs(v0), abs(v1)) < 12
        ):
            return
        fractions = []
        for i, delay in enumerate(self.lags):
            # Peso triangular exato dos comandos entre as três leituras.
            fraction = float(not self.hold_right)
            for stamp, right in self.commands:
                switch = stamp + delay
                if switch <= first[0]:
                    fraction = float(right)
                elif switch >= t:
                    break
                else:
                    weight = (
                        1 - (switch - first[0]) ** 2 / (a * (a + b))
                        if switch < mid[0]
                        else (t - switch) ** 2 / (b * (a + b))
                    )
                    fraction += weight * (1 if right else -1)
            fractions.append(fraction)
            expected = fraction * self.live["right"] - (1 - fraction) * self.live["left"]
            error = accel + 0.5 * (v0 + v1) * self.live["drag"] - expected
            self.loss[i] = 0.94 * self.loss[i] + min(abs(error), self.base["left"])
        self.count += 1
        best = min(range(len(self.lags)), key=lambda i: self.loss[i])
        if self.count >= 8 and max(self.loss) - min(self.loss) > 0.08 * max(self.loss):
            self.live["delay"] += 0.12 * (self.lags[best] - self.live["delay"])
        f = fractions[best]
        if 0.1 < f < 0.9:
            return
        key = "right" if f >= 0.9 else "left"
        sign = 1 if f >= 0.9 else -1
        force = self.live[key]
        measured = sign * (accel + self.live["drag"] * 0.5 * (v0 + v1))
        # Estime a perda temporária de força em comandos sustentados.
        ratio = measured / self.base[key]
        if -.1 <= ratio <= 1.7 and abs(v1) < self.base["peak_"+key]*self.scale*.95:
            ratio = max(.25, min(1., ratio))
            # Duas medições próximas evitam aprender lentidão por causa
            # de uma colisão ou de um único quadro quantizado.
            weak = ratio < .62 and t-self.weak_at <= .13
            self.weak_at = t if ratio < .62 else -math.inf
            if (weak or self.mobility < 1.) and self.weak_votes < 2:
                self.mobility += (.30 if ratio < self.mobility else .45)*(ratio-self.mobility)
                self.mobility_at = t
        if self.mobility >= .86 and 0.3 * force < measured < 1.8 * force:
            self.live[key] = max(
                0.70 * self.base[key],
                min(1.45 * self.base[key], force + 0.08 * (measured - force)),
            )
        # Pico observado é evidência de velocidade, não prova de um limite.
        speed = sign * v1
        if speed > 0:
            self.peaks[int(sign > 0)] = max(self.peaks[int(sign > 0)], speed)
            idx = int(sign > 0)
            self.plateau[idx] = (
                self.plateau[idx] + 1 if speed > 80 and abs(accel) < 0.20 * force else 0
            )
            if self.plateau[idx] >= 3:
                self.limits[idx] = 1.08 * self.peaks[idx]
            if speed > self.limits[idx]:
                self.limits[idx] = math.inf
            if speed > 80 and abs(accel) < 0.35 * force:
                drag = max(0.0, min(self.base["drag"] + 2, (force - sign * accel) / speed))
                self.live["drag"] += 0.03 * (drag - self.live["drag"])

    def plan(self, offset, velocity, fish_v, width, dt):
        # 18 sequências: próximo clique e dois blocos com soltura,
        # sustentação por pulsos equilibrados ou pressão contínua.
        m = self.dynamics()
        left, right = m["left"], m["right"]
        narrow = min(1.0, 55 / max(10.0, width))
        # Em alta velocidade, avalie a frenagem mais à frente. Reduza
        # o horizonte extra durante inversões sucessivas do marcador.
        extra = 0.105
        if abs(offset) > 60*self.scale:
            extra = 0.16 if self.previous is not None and self.previous < self.zigzag_until else 0.21
        length = self.lead * (1.05 - 0.10 * narrow) + extra * min(
            1.0, max(0.0, abs(self.fish.v) - 150) / 70
        )
        length += (1-self.mobility)*.16
        block = (length - dt) * 0.5
        drag = m["drag"]
        k = -math.expm1(-drag * block) / drag if drag > 1e-6 else block
        j = (block - k) / drag if drag > 1e-6 else block * block * 0.5
        decay = 1 - drag * k
        best = math.inf
        actions = (-left, 0.0, right)
        # Futuros concorrentes. O primeiro mantém o rumo, os demais
        # simulam frenagem, parada e inversão em torno da posição atual.
        travel = fish_v * length
        risk = .08 + .12*narrow
        if self.previous is not None and self.previous-self.flip_at < .18:
            risk += .08
        edge = width*.42
        for down in (False, True):
            dx, v = advance(m, velocity, down, dt)
            e = offset + fish_v * dt - dx
            for force in actions:
                x1 = e + (fish_v * block - v * k) - force * j
                v1 = decay * v + force * k
                first = 0.45 * x1 * x1
                for other in actions:
                    x2 = x1 + fish_v * block - v1 * k - other * j
                    v2 = v1 * decay + other * k
                    relative = v2 - fish_v
                    outside = max(0.0, abs(x2) - edge)
                    braking = max(0., abs(x2-.50*travel)-edge)
                    stopped = max(0., abs(x2-travel)-edge)
                    inverted = max(0., abs(x2-1.5*travel)-edge)
                    risk_loss = .4*braking**2+.4*stopped**2+.2*inverted**2
                    cost = (first + x2*x2 + (relative*.075)**2
                            + 2*((1-risk)*outside**2 + risk*risk_loss))
                    if cost < best:
                        best, choice = cost, down
        return choice

    def step(self, bar_c, fish_x, bar_w, now, age=0.0, partial=False):
        t = now - min(0.060, max(0.0, age))
        self.age = now - t
        if self.previous is not None and t <= self.previous:
            return self.hold
        old_width = getattr(self.tracker, "width", bar_w)
        x, width = self.tracker.update(t, bar_c, bar_w, fish_x)
        if not partial and abs(width-old_width) > max(3*self.scale, width*.035):
            self.resized_at = t
        lag = self.live["delay"]
        self.reversal = 0
        if self.previous is None or t - self.previous > 0.085:
            self.flip_at = self.zigzag_until = -100.0
            self.previous_direction = 0
            self.turn_x = self.midpoint = None
            self.weak_at = -math.inf
            self.weak_votes = 0
            self.last_delta = 0.0
            self.period = 0.012
            self.balance = 0.0
            self.bar, self.fish = MotionFilter(x), MotionFilter(fish_x)
            self.history.clear()
        else:
            dt = t - self.previous
            self.period += 0.12 * (min(0.033, dt) - self.period)
            if t-self.mobility_at > .55:
                self.mobility += dt/(dt+.35)*(1-self.mobility)
                if self.mobility > .98:
                    self.mobility = 1.
            dx, v = self.propagate(self.previous, t, self.bar.v, lag)
            error = abs(x - self.bar.x - dx)
            if not partial and error > max(7, self.scale*(5+360*dt)):
                # Empurrão ou corte assimétrico. Não divida o salto pelo
                # tempo de um quadro nem aprenda uma força inexistente.
                self.bar = MotionFilter(x)
                self.pushed_at = t
                self.weak_votes = 0
                self.weak_at = -math.inf
                self.history.clear()
                self.limits = [math.inf, math.inf]
                self.peaks = [0., 0.]
                self.plateau = [0, 0]
                self.balance = 0.
            else:
                noise = 400 + min(3000, error * 450)
                self.bar.update(x, dt, dx, v, noise, 2.0 if partial else 0.18)
            residual = abs(fish_x - self.fish.x - self.fish.v * dt)
            self.fish.update(
                fish_x, dt, self.fish.v * dt, self.fish.v, min(90000.0, 3000 + residual * 4500)
            )
            # Reaja à virada observada antes de extrapolar a direção anterior.
            delta = fish_x - self.raw_fish
            if 0.004 <= dt <= 0.035 and abs(delta) >= 2 and delta * self.fish.v < 0:
                self.fish.v = 0.75 * delta / dt
            if 0.004 <= dt <= 0.035 and delta * self.last_delta < 0 and abs(delta) >= 2:
                self.reversal = delta
            self.last_delta = delta
        if self.reversal and abs(self.fish.v) >= 100:
            gap = t - self.flip_at
            if 0.045 < gap < 0.42 and self.previous_direction * self.reversal < 0:
                self.zigzag_until = t + min(0.42, gap * 1.5)
                self.midpoint = (self.turn_x+self.raw_fish)*.5
            if gap > 0.045:
                self.turn_x = self.raw_fish
                self.flip_at = t
                self.previous_direction = self.reversal
        direction = 1 if self.fish.v > 25 else (-1 if self.fish.v < -25 else 0)
        if self.run_direction != direction:
            self.run_since = t
            self.run_direction = direction
        self.raw_fish = fish_x
        self.previous = self.last = t
        if partial:
            self.weak_votes = 0
            self.history.clear()
        else:
            self.learn(t, x, width)
        return self.choose(now, width)

    def choose(self, now, width):
        lag = self.live["delay"]
        self.age = now - self.previous
        elapsed = self.age + lag
        dx, velocity = self.propagate(self.previous, now + lag, self.bar.v, lag)
        velocity = min(self.limits[1], max(-self.limits[0], velocity))
        fv = max(-380.0, min(380.0, self.fish.v))
        target = fv * max(self.anticipation, min(1.0, 55 / max(1.0, abs(fv))))
        if abs(fv) > 150:
            target *= max(0.24, (150 / abs(fv)) ** 2)
        # Perseguição sustentada de um alvo alcançável. Se o marcador estiver
        # disparando muito acima da velocidade da barra, proteja a virada.
        sustained = self.run_direction != 0 and abs(fv) < 210*self.scale and now-self.run_since > .4
        if sustained:
            target += 0.15*(fv-target)
        if now < self.zigzag_until:
            # Evite perseguir a velocidade anterior em viradas sucessivas.
            target = 0.0
        error = self.fish.x - self.bar.x + target * elapsed - dx
        if now < self.zigzag_until and self.midpoint is not None:
            bound = max(width*.45, 95*self.scale)
            error += max(-bound, min(bound, self.midpoint-self.fish.x))
        self.predicted = error + (target - velocity) * self.lead
        self.pulsing = abs(error) < min(width * 0.25, 16) and abs(velocity - target) < 80
        self.reason = "mpc"
        # Quando o alvo estabiliza, antecipe a frenagem. Abaixo de
        # cinco pixels, integre a demanda para não perseguir arredondamentos.
        if abs(fv) < 30:
            self.reason = "settle"
            brake = error - (velocity - target) * (0.175 + .15*(1-self.mobility))
            if abs(brake) > 5:
                right = brake > 0
                self.balance = 0.0
            else:
                m = self.live
                bias = (m["left"] - m["right"]) / (m["left"] + m["right"])
                demand = brake / 6 + bias
                old = 1 if self.hold == self.hold_right else -1
                self.balance += self.period * (demand - old)
                right = (old > 0) != (self.balance * old <= -0.009)
        else:
            self.balance = 0.0
            right = self.plan(error, velocity, target, width, max(0.006, self.period))
        # Após perturbações ou numa barra estreita, reserve parte da distância
        # de frenagem para uma virada do peixe antes da chegada do comando.
        force = self.dynamics()["left" if velocity > 0 else "right"]
        actual_error = self.fish.x-self.bar.x-dx
        near_limit = (width < 135*self.scale or now-max(self.resized_at, self.pushed_at) < .65
                      or self.mobility < .80)
        forward = max(0., math.copysign(1., velocity)*target)
        if (near_limit
                and (not sustained or velocity*fv < 0)
                and abs(velocity) > 42*self.scale and velocity*actual_error > 0
                and velocity**2 > 2*force*(abs(actual_error)+.18*forward)*.45):
            right = velocity < 0
        if self.reversal and now - self.previous < 0.025:
            right = self.reversal > 0
            self.reversal = 0
            self.reason = "turn"
            self.balance = 0.0
        self.hold = right == self.hold_right
        if not self.external_clock:
            self.command(now, self.hold)
        return self.hold

    def decision(self, stamp, fish):
        return dict(
            t=stamp,
            reason=self.reason,
            down=bool(self.hold),
            center=self.bar.x,
            width=self.tracker.width,
            fish=fish,
            bar_v=self.bar.v,
            fish_v=self.fish.v,
            predicted_error=self.predicted,
            delay=self.live["delay"],
            mobility=self.mobility,
            pushed=bool(self.previous-self.pushed_at < .20),
            age=self.age,
            left=self.live["left"],
            right=self.live["right"],
            drag=self.live["drag"],
            peak_left=self.peaks[0],
            peak_right=self.peaks[1],
        )

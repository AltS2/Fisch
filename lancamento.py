"""Leitura do medidor vertical. Coordenadas relativas à área de busca."""
from collections import deque
from statistics import median
from time import monotonic
from threading import Condition, Event, Thread

import numpy as np


def fragment(reading, previous_width, region_width):
    """Uma faixa muito menor e deslocada pode ser parte da animação final."""
    width = reading["bar_r"] - reading["bar_l"] + 1
    return (width < min(previous_width*.30, region_width*.085)
            and (abs(reading["bar_c"] - region_width*.5) > region_width*.075
                 or abs(reading["fish_x"] - reading["bar_c"]) > 2*width)
            and not any(reading.get(key) for key in ("geometry", "style", "wishkeeper", "alert")))


class ReelHistory:
    """Histórico temporário de uma sessão, sem alterar os ajustes da vara."""
    def __init__(self):
        self.width = 0
        self.shakes = deque(maxlen=4)

    def budget(self, mode, fails):
        # Uma tentativa periódica com o prazo inteiro acomoda iscas lentas.
        if fails and fails % 3 == 0:
            return None
        if not self.shakes:
            return 8. if mode == "time" else None
        if mode == "time":
            # Uma demora isolada não deve atrasar todos os próximos lançamentos.
            typical = median(self.shakes)
            floor = (1.25, 2., 3.)[min(fails, 2)]
            return max(floor, 1.45*typical + .15)
        floor = (2.5, 5., 8.)[min(fails, 2)]
        return max(floor, 2*max(self.shakes) + .5)

    def retry_hold(self, cfg, misses):
        hold = cfg["cast_hold"]
        if (self.shakes and misses and cfg["cast_mode"] == "time"
                and cfg["infinite"] and cfg["shake_mode"] == "until_reel"):
            return max(hold, min(cfg["cast_hold_max"], .4 if misses == 1 else .55))
        return hold


def locate(image, screen_height):
    """Localiza o topo verde e confirma as duas bordas e o preenchimento."""
    # O fundo pode ser tão escuro quanto a moldura. Partir do topo evita
    # combinar centenas de pares de colunas escuras a cada quadro.
    sample = image[::3]
    g = sample[:, :, 1]
    other = np.maximum(sample[:, :, 0], sample[:, :, 2])
    green = (g > 76) & (g > other) & (g - other > 12)
    if not green.any():
        return None
    # Cada par de transições delimita um trecho verde na mesma linha.
    rows, edges = np.nonzero(np.diff(green, axis=1, prepend=False, append=False))
    lefts, rights = edges[::2], edges[1::2] - 1
    widths = rights - lefts
    valid = (widths >= max(4, screen_height * .004)) & (widths <= screen_height * .06)
    # Confirme as laterais em várias alturas proporcionais à largura.
    # Assim, cantos arredondados e detalhes verdes do cenário são filtrados.
    ys, ls, rs = rows[::2][valid] * 3, lefts[valid], rights[valid]
    if not len(ys):
        return None
    hits = np.zeros(len(ys), dtype=np.int8)
    for distance in (4, 7, 11, 15):
        y = ys + distance * (rs - ls)
        inside = y < len(image)
        y = np.minimum(y, len(image) - 1)
        hits += inside & (image[y, ls, 1] < 42) & (image[y, rs, 1] < 42)

    deadline = monotonic() + .008
    best, score = None, 0
    seen = {}
    for i in np.flatnonzero(hits >= 2):
        left, right, y = int(ls[i]), int(rs[i]), int(ys[i])
        width = right - left
        if y <= seen.get((left, right), -1):
            continue
        seen[left, right] = y + width
        if monotonic() > deadline:
            break
        start = max(0, y - width)
        cap = image[start:y + width, left + 1:right]
        r, g, b = cap.astype(np.int16).transpose(2, 0, 1)
        green_rows = np.flatnonzero(((g > r + 19) & (g > b + 12) & (g > 76)).mean(axis=1) > .48)
        if len(green_rows) < 2:
            continue
        top = start + int(green_rows[0])
        bottom = _base(image, left + 1, top, right)
        if bottom is None:
            continue
        height = bottom - top
        if height < max(36, screen_height * .065, 5 * width) or height > 65 * width:
            continue
        # Tolere o ponteiro sobre uma das bordas por um trecho curto.
        sides = image[top + 2 * width:bottom, [left, right], 1]
        support = (sides < 42).all(axis=1).mean()
        if support < .65:
            continue
        candidate = (left + 1, top, right, bottom)
        quality = support * height * min(1, len(green_rows) / 3)
        if quality > score and fill(image, candidate) is not None:
            best, score = candidate, quality
    return best


def _base(image, x, top, right):
    """Mede até a base branca, mesmo quando o ponteiro cobre uma borda."""
    width = right - x + 1
    start = top + 4 * width
    area = image[start:top + 65 * width + 1, x - 1:right + 1]
    if not len(area):
        return None
    rail = (area[:, 0, 1] < 42) | (area[:, -1, 1] < 42)
    inner = area[:, 1:-1]
    low = inner.min(axis=2)
    bright = (low >= 175) & (inner.max(axis=2) - low <= 55)
    rows = np.flatnonzero(rail & (bright.mean(axis=1) >= .48))
    if rows.size < 3:
        return None
    groups = np.split(rows, np.flatnonzero(np.diff(rows) > 3) + 1)
    block = max(groups, key=len)
    bottom = start + int(block[-1]) + 1
    # Uma barra cortada pelo recorte local exige nova busca no quadro todo.
    if len(block) < 3 or bottom >= len(image):
        return None
    return bottom


def track(image, screen_height, previous):
    if previous is None:
        return locate(image, screen_height)
    # A câmera pode se mover durante o lançamento. Reencontre as bordas
    # numa faixa pequena e mantenha a posição anterior se o topo sumir.
    x, y, right, bottom = previous
    pad = max(12, 3 * (right - x))
    x0, y0 = max(0, x - pad), max(0, y - pad)
    local = locate(image[y0:bottom + pad, x0:right + pad], screen_height)
    if local is not None:
        l, t, r, b = local
        # Um zoom rápido pode cortar a base no limite do recorte local.
        if b < bottom + pad - 2:
            return (x0 + l, y0 + t, x0 + r, y0 + b)
    # Se a câmera deslocar a barra para fora da janela de rastreamento,
    # procure na área inteira no mesmo quadro. Só reutilize uma leitura
    # antiga quando ainda houver uma barra visível entre as duas bordas.
    found = locate(image, screen_height)
    if found is not None:
        return found
    sides = image[y:bottom, [x - 1, right], 1]
    if (sides < 42).all(axis=1).mean() > .65 and fill(image, previous) is not None:
        return previous
    return None


def fill(image, rect):
    x, top, right, bottom = rect
    strip = image[top:bottom, x:right]
    if min(strip.shape[:2]) < 2:
        return None
    brightness = strip.min(axis=2)
    white = (brightness >= 175) & (strip.max(axis=2) - brightness <= 55)
    bright = white.mean(axis=1) >= .48
    rows = np.flatnonzero(bright)
    if rows.size < 3 or rows[-1] < .87 * len(strip):
        return None
    breaks = np.flatnonzero(np.diff(rows) > 3)
    first = rows[breaks[-1] + 1] if breaks.size else rows[0]
    # A sombra do aviso reduz o brilho, mas preserva o degradê horizontal
    # da barra. Só estenda o trecho claro já confirmado, sem atravessar lacunas.
    if first and strip.shape[1] >= 4:
        g = strip[:first, :, 1].astype(np.int16)
        n = max(1, g.shape[1] // 4)
        left = g[:, :n].mean(axis=1)
        right_side = g[:, -n:].mean(axis=1)
        neutral = (strip[:first].max(axis=2) - brightness[:first] <= 24).mean(axis=1)
        shaded = ((left >= 65) & (right_side >= 1.12 * left) &
                  (right_side <= 1.65 * left) & (neutral >= .70))
        gaps = np.flatnonzero(~shaded)
        first = int(gaps[-1] + 1) if gaps.size else 0
    # No máximo, a faixa verde cobre os últimos pixels brancos.
    # A parte preenchida sob o degradê verde fica mais luminosa.
    if first <= .06 * len(strip):
        cap = strip[:max(2, round(.04 * len(strip)))]
        if (cap[:, :, 1] >= 190).mean() >= .35:
            return 1.0
    return 1 - float(first) / len(strip)


class Peak:
    """Estima o instante de soltura com amostras recentes da subida."""
    def __init__(self, target, advance):
        self.target = target
        self.advance = advance
        self.samples = deque(maxlen=9)
        self.forecasts = deque(maxlen=5)
        self.high = 0.0

    def remaining(self, now):
        if len(self.forecasts) >= 3:
            return median(self.forecasts) - now
        return None

    def delay(self, stamp, level, now):
        if self.samples and level < self.samples[-1][1] - .12:
            self.samples.clear()
        self.samples.append((stamp, level))
        if len(self.samples) < 3:
            return None
        speeds = [(level - y) / (stamp - t) for t, y in self.samples
                  if .025 <= stamp - t <= .18]
        if not speeds:
            return None
        speed = median(speeds)
        if speed <= .03:
            return None
        delay = (self.target - level) / speed - self.advance - (now - stamp)
        # Preserve a previsão da subida quando o aviso encobre o topo.
        # Quadros parados ou em queda não podem adiar a soltura.
        if level > self.high:
            self.high = level
            if level >= .68 and 0 < delay <= .40:
                self.forecasts.append(now + delay)
        # Um reflexo pode adiantar a leitura por um quadro perto do topo.
        # Se as últimas previsões concordam, não antecipe toda a soltura
        # por causa desse salto isolado. O alvo visto diretamente tem prioridade.
        if delay <= .027 and len(self.forecasts) >= 3:
            recent = list(self.forecasts)[-3:]
            expected = median(recent) - now
            if 0 < expected <= .060 and expected > delay + .012:
                if sum(abs(t - now - expected) < .010 for t in recent) >= 2:
                    return expected
        return delay


HUD_REGION = (.39, .875, .61, .125)


def hud_signals(image):
    """Quadrados centrais e duas linhas de texto à direita, sem ler dígitos."""
    h, w = image.shape[:2]
    center = round(w * .11 / .61)
    scale = min(h / 135, w / 1171)
    if scale < .25:
        return False, False
    r, g, b = image[:, -round(255*scale):, :3].astype(np.int16).transpose(2, 0, 1)
    level = ((r > 185) & (r-g > 14) & (g > 144) & (g-b > 28)).sum(axis=1)
    money = ((r > 204) & (g > 195) & (b > 135) & (r-b > 9) & (abs(r-g) < 28)).sum(axis=1)
    lines = np.flatnonzero(level > 8*scale)
    cash = np.flatnonzero(money > 10*scale)
    text = False
    if len(lines) >= 7*scale and len(cash) >= 7*scale:
        y = np.median(lines)
        text = np.count_nonzero((cash-y > 20*scale) & (cash-y < 65*scale)) >= 7*scale

    # Bordas verticais longas e uma travessa horizontal da mesma largura.
    gray = image[:, :2*center, 1].astype(np.int16)
    edges = np.abs(np.diff(gray, axis=1)) > 18
    columns = np.flatnonzero(edges.sum(axis=0) >= 26*scale)
    if len(columns) > 100:
        columns = np.sort(np.argpartition(edges.sum(axis=0), -100)[-100:])
    rows = np.abs(np.diff(gray, axis=0)) > 18
    for x in columns:
        if x > center + 5*scale:
            break
        for end in columns[(columns-x >= 41*scale) & (columns-x <= 99*scale)]:
            size = end-x
            if min(abs((end+x)/2-center), abs(x-center), abs(end-center)) > 5*scale:
                continue
            pair = edges[:, x] & edges[:, end]
            if pair.sum() < .53*size:
                continue
            caps = np.flatnonzero(rows[:, x+1:end].sum(axis=1) > .53*size)
            for top in caps:
                if top+size <= h+4*scale and pair[top:top+size].sum() >= .5*size:
                    return True, text
    return False, text


class PhaseHUD:
    def __init__(self):
        self.next_check = 0
        self.previous = (False, False)
        self.absent = False
        self.seen = False

    def sample(self, screen, now, missing=False):
        if now < self.next_check or not hasattr(screen, "grab_screen"):
            return False
        return self.update(hud_signals(screen.grab_region(HUD_REGION)), now, missing)

    def update(self, signals, now, missing=False):
        repeated = any(a and b for a, b in zip(signals, self.previous))
        self.previous = signals
        self.absent |= not any(signals)
        self.seen |= any(signals)
        self.next_check = now + (.048 if any(signals) or missing else .145)
        return repeated and (missing or (self.absent and all(signals)))


class ReelCapture:
    """Canal de um quadro por Reel. No Windows a tarefa cuida somente do HUD."""
    def __init__(self, factory, region=None, interval=.004):
        self.factory, self.region = factory, region
        self.interval = max(.002, interval)
        self.stats = dict(discarded=0, samples=0)
        self.lock = Condition()
        self.stop = Event()
        self.slot = self.error = self.ended = None
        self.missing = False
        self.worker = Thread(target=self.run, daemon=True, name="Fisch reel")
        self.worker.start()

    def close(self, wait=.08):
        self.stop.set()
        self.worker.join(wait)

    def next(self):
        with self.lock:
            if self.slot is not None and monotonic()-self.slot[1] > .050:
                self.slot = None
                self.stats["discarded"] += 1
            self.lock.wait_for(lambda: self.slot is not None or self.error is not None, .055)
            packet, self.slot = self.slot, None
            if packet is not None and monotonic()-packet[1] > .050:
                self.stats["discarded"] += 1
                return None
            return packet

    def poll(self, missing):
        with self.lock:
            self.missing = missing
            return self.ended is not None and monotonic()-self.ended <= .15

    def run(self):
        peer = None
        try:
            peer = self.factory()
            hud = PhaseHUD()
            while not self.stop.is_set():
                start = monotonic()
                panel = None
                if self.region is None:
                    panel = peer.grab_region(HUD_REGION)
                else:
                    if start >= hud.next_check:
                        image, panel = peer.grab_with_hud(self.region)
                    else:
                        image = peer.grab_region(self.region)
                    stamp = (start+monotonic())*.5
                    with self.lock:
                        if self.slot is not None:
                            self.stats["discarded"] += 1
                        self.slot = image, stamp
                        self.lock.notify()
                if panel is not None:
                    signals = hud_signals(panel)
                    with self.lock:
                        self.stats["samples"] += 1
                        if hud.update(signals, start, self.missing):
                            self.ended = start
                        else:
                            self.ended = None
                due = hud.next_check if self.region is None else start+self.interval
                self.stop.wait(max(.001, due-monotonic()))
        except Exception as exc:
            with self.lock:
                self.error = str(exc)[:160]
                self.lock.notify()
        finally:
            if peer is not None:
                peer.close()

#!/usr/bin/python3
"""Fisch para KDE Wayland. Abra o HUD ou use run, watch, shot, test, probe, keytest e burst."""
from pathlib import Path
import hotbar
import json
import lancamento
import skins
from idioma import tr
import os
import select
import sys
import threading
import time

from collections import deque

import numpy as np

# =====================================================================
# CONFIGURACAO
# =====================================================================
CFG = dict(
    # ---------- atalhos (nomes do evdev) ----------
    key_toggle="KEY_F8",
    key_quit="KEY_F10",
    theme="blue",
    language="pt_BR",
    precision=False,
    rod="normal",
    presets={},
    infinite=True,
    cycle_limit=10,
    hotbar=hotbar.defaults(),
    hotbar_presets={},
    hotbar_profile="",

    # ---------- lancamento ----------
    cast_mode="auto",
    cast_hold=0.9,          # tempo fixo ou reserva caso o medidor não apareça
    # Do centro para a direita, quase toda a altura, sem capturar o monitor inteiro.
    cast_region=(.45, .04, .41, .96),
    cast_rgb=(241, 241, 241),
    cast_target=1.0,
    cast_advance=.008,
    start_delay=3.0,
    cast_tol=12,
    cast_min_px=30,
    cast_hold_max=1.5,

    # ---------- shake ----------
    shake_mode="until_reel",     # "count" = N Enters | "until_reel" = spamma ate o minigame
    shake_start_delay=0.5,  # espera depois de lancar antes do 1o Enter
    shake_presses=30,       # <<< QUANTAS VEZES APERTA ENTER (modo count)
    shake_interval=0.1,    # segundos entre os Enters
    nav_key_once=False,     # aperta "\\" (navegacao de UI) UMA vez ao iniciar. So use se os
                            # Enters forem enviados (veja os logs) mas nao clicarem o shake
    shake_timeout=30,       # limite do modo until_reel
    reel_wait_timeout=10.0, # apos os Enters, quanto espera o minigame aparecer

    # ---------- minigame (calibrado no seu print 1920x1080) ----------
    reel_region=(0.29, 0.795, 0.42, 0.075),  # (x, y, w, h) fracao da tela
    # barra branca = pixels claros e neutros (no seu print: 241,241,241)
    bar_min_value=215,
    bar_max_spread=16,
    bar_min_col_px=20,      # colunas com >= isso de pixels brancos fazem parte da barra
    bar_gap_px=12,          # lacunas (linha do peixe/setas) toleradas
    bar_min_width=80,
    # linha do peixe (no seu print: 67,75,91)
    fish_rgb=(67, 75, 91),
    fish_tol=14,
    fish_min_col_px=30,

    hold_moves_right=True,  # segurar o clique move a barra para a DIREITA? (se for o
                            # contrario no seu jogo, mude para False)
    lead=0.22,              # antecipacao (s) usando a velocidade da barra
    deadband_px=8,
    deadband_frac=0.05,     # zona morta minima = 5% da largura da barra
    vel_window=0.08,        # janela (s) pra estimar a velocidade da barra
    loop_sleep=0.004,       # pausa entre capturas no minigame (evita spin e ruido)
    gap_keep=0.3,           # se a barra some por menos que isso, mantem o clique
    reel_end_grace=0.35,     # s sem ver a barra = pescaria terminou
    reel_timeout=90,

    after_catch_wait=0.1,   # espera depois de pegar o peixe
    max_fails=5,            # falhas seguidas antes da pausa de segurança
    screen_offset=(0, 0),   # offset do monitor no espaco global do KWin
)


# =====================================================================
# Visao
# =====================================================================
SWAP_RB = [False]  # vira True sozinho se os canais R/B vierem trocados


def mask_rgb(img, rgb, tol):
    # Comparação por canal evita uma redução por pixel em cada quadro.
    red, green, blue = img.astype(np.int16).transpose(2, 0, 1)
    return ((np.abs(red-rgb[0]) <= tol) & (np.abs(green-rgb[1]) <= tol)
            & (np.abs(blue-rgb[2]) <= tol))


def mask_bar(img):
    """Pixels claros e neutros (a barra branca)."""
    r, g, b = img.transpose(2, 0, 1)
    dark = np.minimum(np.minimum(r, g), b)
    bright = np.maximum(np.maximum(r, g), b)
    return (dark >= CFG["bar_min_value"]) & (bright-dark <= CFG["bar_max_spread"])



def _runs(idx, gap):
    """Agrupa indices ordenados em trechos, tolerando lacunas <= gap."""
    if len(idx) == 0:
        return []
    runs, start, prev = [], int(idx[0]), int(idx[0])
    for i in idx[1:]:
        i = int(i)
        if i - prev > gap + 1:
            runs.append((start, prev))
            start = i
        prev = i
    runs.append((start, prev))
    return runs


def find_fish(img, *, tracking=False):
    """x (px) da linha do peixe no recorte, ou None."""
    fc = mask_rgb(img, CFG["fish_rgb"], CFG["fish_tol"]).sum(axis=0)
    if fc.max() < CFG["fish_min_col_px"]:
        return None
    m = int(fc.argmax())
    if tracking:
        # O máximo pode ser o primeiro pixel da linha. Use os dois limites.
        lo = hi = m
        while lo > 0 and m - lo < 12 and fc[lo - 1] >= .5 * fc[m]:
            lo -= 1
        while hi + 1 < len(fc) and hi - m < 12 and fc[hi + 1] >= .5 * fc[m]:
            hi += 1
        return (lo + hi) / 2
    lo, hi = max(0, m - 6), m + 7
    idx = np.flatnonzero(fc[lo:hi] >= 0.5 * fc[m]) + lo
    return float(idx.mean())


def mask_preset(strip, preset):
    start, end, tol = preset["rgb"], preset["end"], preset["tol"]
    if end is None or end == start:
        return mask_rgb(strip, start, tol)
    # Cada canal limita a fração t da transição RGB. Os três intervalos
    # precisam compartilhar ao menos um t entre a cor inicial e a final.
    lo = np.zeros(strip.shape[:2], dtype=np.float32)
    hi = np.ones_like(lo)
    for channel, (a, b) in enumerate(zip(start, end)):
        diff = strip[:, :, channel].astype(np.float32) - a
        if a == b:
            hi[np.abs(diff) > tol] = -1
            continue
        if b < a:
            diff = -diff
        span = abs(b - a)
        np.maximum(lo, (diff - tol) / span, out=lo)
        np.minimum(hi, (diff + tol) / span, out=hi)
    return lo <= hi


def mask_merlin(strip):
    r, g, b = strip.astype(np.int16).transpose(2, 0, 1)
    # O fundo translúcido muda o brilho. A diferença entre canais
    # preserva a tonalidade mesmo quando o verde cai abaixo de 180.
    red, blue = r - g, b - g
    pink = ((r >= 155) & (g >= 65) & (red >= 5) & (red <= 130)
            & (2 * blue >= red) & (blue <= red + 5))
    white = (g >= 195) & (np.abs(red) <= 10) & (np.abs(blue) <= 10)
    return pink | white


def detect_merlin(img):
    return detect_colored(img, mask_merlin)


def detect_colored(img, color_mask, preset=None):
    """Mede a largura atual da barra usando a linha do peixe como referência."""
    # Use a cor da linha do peixe para isolar a faixa do jogo
    # e excluir as asas, reflexos e outros objetos claros acima e abaixo.
    preset = preset or {}
    rgb = preset.get("fish_rgb", CFG["fish_rgb"])
    tolerance = preset.get("fish_tol", min(8, CFG["fish_tol"]))
    for frame in (img, img[:, :, ::-1]):
        marker = mask_rgb(frame, rgb, tolerance)
        counts = marker.sum(axis=0)
        peak = int(counts.argmax())
        if counts[peak] < CFG["fish_min_col_px"]:
            continue
        vertical = _runs(np.flatnonzero(marker[:, peak]), 1)
        top, bottom = max(vertical, key=lambda run: run[1] - run[0])
        height = bottom - top + 1
        if height < CFG["fish_min_col_px"]:
            continue
        left = right = peak
        while left and counts[left - 1] >= height * .65:
            left -= 1
        while right + 1 < len(counts) and counts[right + 1] >= height * .65:
            right += 1
        if not 2 <= right - left + 1 <= height * .45:
            continue
        fish = (left + right) / 2
        pad = height // 5
        strip = frame[top + pad:bottom + 1 - pad]
        matches = color_mask(strip)
        cols = np.flatnonzero(matches.mean(axis=0) >= .45)
        # Una os lados quando o marcador cobre o meio da barra pequena.
        gap = max(CFG["bar_gap_px"], right - left + 5)
        runs = _runs(cols, gap)
        if not runs:
            continue
        l, end = max(runs, key=lambda run: run[1] - run[0])
        if end - l + 1 >= max(10, round(height * .20)):
            return dict(bar_l=l, bar_r=end, bar_c=(l + end) / 2, fish_x=fish)
    return None


def detect_preset(img, preset):
    # Um perfil antigo permanece estritamente por cor até o usuário optar pelas skins.
    if preset.get("shapes"):
        result = skins.detect(img)
        if result is not None:
            return result
    return detect_colored(img, lambda strip: mask_preset(strip, preset), preset)


def detect(img, *, tracking=False):
    """img = recorte RGB da regiao do minigame.
    Retorna dict(bar_l, bar_r, bar_c, fish_x) ou None se nao ha minigame."""
    if CFG["rod"].startswith("custom:"):
        preset = CFG["presets"][CFG["rod"]]
        return detect_preset(img, preset)
    if CFG["rod"] in ("merlin", "general"):
        # Preserve a leitura rápida das barras clássicas e da Merlin.
        result = detect_merlin(img)
        if result is not None or CFG["rod"] == "merlin":
            return result
        result = skins.detect(img)
        if result is not None:
            return result
    return detect_normal(img, tracking=tracking)


def detect_normal(img, *, tracking=False):
    white = mask_bar(img)
    cols = np.flatnonzero(white.sum(axis=0) >= CFG["bar_min_col_px"])
    runs = _runs(cols, CFG["bar_gap_px"])
    # Só relaxe a largura mínima durante um recolhimento já confirmado.
    minimum = CFG["bar_min_width"]
    if tracking:
        minimum = min(minimum, max(18, round(img.shape[1] * .03)))
    for l, r in sorted(runs, key=lambda t: t[1] - t[0], reverse=True):
        if r - l + 1 < minimum:
            return None
        # A barra tem ao menos uma borda horizontal reta. Reflexos e areia
        # também podem ser claros, mas costumam variar de altura aos poucos.
        rows = white[:, l:r + 1].mean(axis=1)
        if rows.min() >= .55 or np.any(np.abs(np.diff(rows)) >= .35):
            break
    else:
        return None

    fish = find_fish(img, tracking=tracking)
    if fish is None:
        alt = find_fish(img[:, :, ::-1], tracking=tracking)          # e se R/B estiverem trocados?
        if alt is not None:
            SWAP_RB[0] = not SWAP_RB[0]
            log(tr("Canais de cor corrigidos automaticamente."))
            fish = alt
    if r - l + 1 < CFG["bar_min_width"] and fish is None:
        return None
    return dict(bar_l=l, bar_r=r, bar_c=(l + r) / 2.0, fish_x=fish)


def crop_region(full, region):
    H, W = full.shape[:2]
    fx, fy, fw, fh = region
    x0, y0 = int(fx * W), int(fy * H)
    return full[y0:y0 + max(1, int(fh * H)), x0:x0 + max(1, int(fw * W))]


# =====================================================================
# Controle da barra
# =====================================================================
class Controller:
    def __init__(self):
        self.hist = deque()
        self.hold = False

    def velocity(self, now, c):
        """Velocidade da barra (px/s) por inclinacao numa janela curta."""
        self.hist.append((now, c))
        while self.hist and now - self.hist[0][0] > CFG["vel_window"]:
            self.hist.popleft()
        t0, c0 = self.hist[0]
        dt = now - t0
        return (c - c0) / dt if dt >= 0.02 else 0.0

    def step(self, bar_c, fish_x, bar_w, now):
        v = self.velocity(now, bar_c)
        err = fish_x - bar_c                       # >0: peixe a direita da barra
        err_pred = err - v * CFG["lead"]           # considera a velocidade atual
        db = max(CFG["deadband_px"], CFG["deadband_frac"] * bar_w)

        if err_pred > db:
            want_right = True
        elif err_pred < -db:
            want_right = False
        else:
            want_right = None                      # dentro da zona morta: mantem
        if want_right is not None:
            self.hold = want_right if CFG["hold_moves_right"] else (not want_right)
        return self.hold


class PrecisionController:
    """Prevê o erro relativo usando as velocidades do peixe e da barra."""
    def __init__(self):
        self.samples = deque()
        self.hold = False

    def step(self, bar_c, fish_x, bar_w, now):
        samples = self.samples
        while samples and now - samples[0][0] > .085:
            samples.popleft()
        samples.append((now, bar_c, fish_x))
        bar_v = fish_v = 0.0
        # Use intervalos em segundos para tolerar variações na taxa de captura.
        if now - samples[0][0] >= .012:
            t, b, f = samples[0]
            bar_v = (bar_c - b) / (now - t)
            fish_v = (fish_x - f) / (now - t)
            # Dê prioridade às últimas leituras quando o peixe freia ou vira.
            for t, b, f in reversed(samples):
                if now - t >= .026:
                    bar_v = .7 * (bar_c - b) / (now - t) + .3 * bar_v
                    recent = (fish_x - f) / (now - t)
                    if recent * fish_v <= 0 or abs(recent) < .5 * abs(fish_v):
                        fish_v = recent
                    else:
                        fish_v = .7 * recent + .3 * fish_v
                    break

        # A barra só recebe segurar/soltar. Antecipe a frenagem e limite
        # a previsão do peixe para não perseguir saltos isolados da imagem.
        horizon = min(.14, .085 + bar_w * .00032)
        cap = max(20, min(90, bar_w * .65))
        forecast = max(-cap, min(cap, fish_v * horizon))
        error = fish_x - bar_c + forecast - bar_v * horizon
        margin = max(1.5, min(5, bar_w * .025))
        if abs(error) > margin:
            self.hold = (error > 0) == CFG["hold_moves_right"]
        return self.hold


# =====================================================================
# Captura de tela (KWin ScreenShot2)
# =====================================================================
class CaptureError(RuntimeError):
    """Falha de leitura que permite verificar a tela antes de retomar."""


class Screen:
    def __init__(self):
        import dbus

        self.dbus = dbus
        bus = dbus.SessionBus(private=True)
        obj = bus.get_object("org.kde.KWin", "/org/kde/KWin/ScreenShot2")
        self.iface = dbus.Interface(obj, "org.kde.KWin.ScreenShot2")
        img = self.grab_screen()
        self.h, self.w = img.shape[:2]

    def _grab(self, method, *args):
        dbus = self.dbus
        r, w = os.pipe()
        chunks = []

        def reader():
            with os.fdopen(r, "rb", buffering=0) as f:
                end = time.monotonic() + 3
                while (remaining := end - time.monotonic()) > 0:
                    if not select.select([f], [], [], remaining)[0]:
                        break
                    b = f.read(1 << 20)
                    if not b:
                        break
                    chunks.append(b)

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        fd = dbus.types.UnixFd(w)    # UnixFd duplica o descritor
        os.close(w)
        opts = dbus.Dictionary(
            {"include-cursor": dbus.Boolean(False, variant_level=1)}, signature="sv"
        )
        try:
            meta = method(*args, opts, fd, timeout=2.0)
        finally:
            os.close(fd.take())       # fecha nossa ponta -> leitor recebe EOF
            t.join(timeout=1)
        if t.is_alive():
            raise CaptureError(tr("O KWin demorou demais para enviar a captura."))

        try:
            width, height, stride = int(meta["width"]), int(meta["height"]), int(meta["stride"])
        except (KeyError, ValueError, TypeError) as exc:
            raise CaptureError(tr("Captura incompleta do KWin.")) from exc
        try:
            fmt = int(meta["format"])
        except Exception:
            fmt = 6
        self.fmt = fmt
        buf = b"".join(chunks)
        if width <= 0 or height <= 0 or stride < width * 4 or stride % 4 or len(buf) != height * stride:
            raise CaptureError(tr("Captura incompleta do KWin."))
        a = np.frombuffer(buf, np.uint8).reshape(height, stride // 4, 4)[:, :width, :]
        # QImage::Format: 4/5/6 = BGRA na memoria; 16/17/18 = RGBA na memoria
        rgb = a[:, :, :3] if fmt in (16, 17, 18) else a[:, :, 2::-1]
        return rgb[:, :, ::-1] if SWAP_RB[0] else rgb

    def grab_screen(self):
        return self._grab(self.iface.CaptureActiveScreen)

    def grab_region(self, region):
        fx, fy, fw, fh = region
        ox, oy = CFG["screen_offset"]
        x, y = ox + int(fx * self.w), oy + int(fy * self.h)
        w, h = max(1, int(fw * self.w)), max(1, int(fh * self.h))
        try:
            return self._grab(self.iface.CaptureArea, x, y, w, h)
        except self.dbus.exceptions.DBusException as exc:
            raise CaptureError(str(exc)) from exc


# =====================================================================
# Input virtual (uinput)
# =====================================================================
class Input:
    def __init__(self):
        from evdev import UInput, ecodes as e

        self.e = e
        # teclado "completo" pra ser reconhecido como teclado de verdade pelo sistema
        self.kb = UInput({e.EV_KEY: list(range(1, 249))}, name="fisch-kb")
        self.ms = UInput(
            {e.EV_KEY: [e.BTN_LEFT], e.EV_REL: [e.REL_X, e.REL_Y]}, name="fisch-mouse"
        )
        self.holding = False
        time.sleep(1.0)  # deixa o compositor reconhecer os dispositivos

    def hold(self, down):
        if down == self.holding:
            return
        self.holding = down
        self.ms.write(self.e.EV_KEY, self.e.BTN_LEFT, 1 if down else 0)
        self.ms.syn()

    def tap(self, key, delay=0.02):
        self.kb.write(self.e.EV_KEY, key, 1)
        self.kb.syn()
        time.sleep(delay)
        self.kb.write(self.e.EV_KEY, key, 0)
        self.kb.syn()

    def close(self):
        try:
            self.hold(False)
        finally:
            self.kb.close()
            self.ms.close()


# =====================================================================
# A fila da interface recebe mensagens sem tocar nos widgets a partir do motor.
DEFAULTS = CFG.copy()
SETTINGS = Path(__file__).with_name("ajustes.json")
report = None


def write_settings(values):
    temporary = SETTINGS.with_suffix(".tmp")
    temporary.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(SETTINGS)


def log(msg):
    if report:
        report("log", msg)
    else:
        print(time.strftime("[%H:%M:%S] ") + msg, flush=True)


def phase(name):
    if report:
        report("phase", name)
    log(name)


# A soltura sem medidor visível ainda pode ter sido aceita pelo jogo.
CAST_UNCONFIRMED = object()
CAST_NO_RISE = object()


def cast(inp, scr, stop):
    phase(tr("Lançamento"))
    mode = CFG["cast_mode"]
    region = CFG["cast_region"]
    if mode == "manual" and region[2] * scr.w > region[3] * scr.h / 3:
        log(tr("Área larga demais para uma barra marcada. Usando busca automática."))
        mode = "auto"
    peak = lancamento.Peak(CFG["cast_target"], CFG["cast_advance"])
    rect = None
    # Uma faixa imóvel ou uma única leitura não comprovam um lançamento.
    lowest = 1.
    rising = False
    reached = mode == "time"
    reason = tr("tempo fixo")
    started = time.monotonic()
    limit = started + CFG["cast_hold_max"]
    fallback = started + CFG["cast_hold"]
    inp.hold(True)
    try:
        if mode == "time":
            stop.wait(CFG["cast_hold"])
        else:
            reason = tr("limite de segurança")
            while not stop.is_set():
                before = time.monotonic()
                if before >= limit:
                    break
                remaining = peak.remaining(before)
                if remaining is not None and remaining <= .024:
                    stop.wait(max(0, min(remaining, limit - before)))
                    reached = before + remaining <= limit
                    reason = tr("pico previsto pela subida • maior leitura {:.1%}").format(peak.high)
                    break
                if (before >= fallback and
                        ((mode == "auto" and not rising) or (mode == "manual" and not peak.samples))):
                    reason = tr("tempo reserva • sem subida detectada")
                    break
                image = scr.grab_region(region)
                stamp = (before + time.monotonic()) / 2
                if mode == "color":
                    count = mask_rgb(image, CFG["cast_rgb"], CFG["cast_tol"]).sum()
                    if count >= CFG["cast_min_px"]:
                        reached = True
                        reason = tr("cor detectada")
                        break
                else:
                    if mode == "manual":
                        rect = (0, 0, image.shape[1], image.shape[0])
                    else:
                        rect = lancamento.track(image, scr.h, rect)
                    if rect is not None:
                        level = lancamento.fill(image, rect)
                        if level is None and mode == "auto":
                            rect = None
                        if level is not None:
                            lowest = min(lowest, level)
                            rising = rising or level - lowest >= .04
                            if level >= CFG["cast_target"]:
                                reached = True
                                reason = tr("alvo atingido • {:.1%}").format(level)
                                break
                            delay = peak.delay(stamp, level, time.monotonic())
                            if delay is not None and delay <= .027:
                                available = limit - time.monotonic()
                                reached = delay <= available
                                stop.wait(max(0, min(delay, available)))
                                reason = tr("pico previsto • última leitura {:.1%}").format(level)
                                break
                stop.wait(.002)
    finally:
        inp.hold(False)
    if not stop.is_set():
        log(tr("Soltei em {:.3f} s • {}").format(time.monotonic() - started, reason))
    if stop.is_set():
        return False
    if mode == "auto" and not rising and not reached:
        return CAST_NO_RISE
    if not reached or (mode == "auto" and not rising):
        return CAST_UNCONFIRMED
    return True


def reel_region():
    """Shake e recolhimento precisam observar a mesma faixa horizontal."""
    preset = CFG["presets"].get(CFG["rod"], {})
    return preset.get("reel_region", CFG["reel_region"])


def capture_region():
    # A borda de baixo pode ficar fora da faixa original em tela cheia.
    # Não amplie uma seleção do usuário nem altere Normal e Merlin.
    preset = CFG["presets"].get(CFG["rod"], {})
    return preset_region(preset, general=CFG["rod"] == "general")


def preset_region(preset, general=False):
    area = preset.get("reel_region", CFG["reel_region"])
    if ((general or preset.get("shapes")) and "reel_region" not in preset
            and tuple(area) == tuple(DEFAULTS["reel_region"])):
        x, y, width, height = area
        return (x, y, width, height + .024)
    return area


def shake(inp, scr, stop, unconfirmed=False):
    phase(tr("Verificando lançamento") if unconfirmed else "Shake")
    start = time.monotonic() + CFG["shake_start_delay"]
    next_press = start
    sent = 0
    until_reel = CFG["shake_mode"] == "until_reel"
    deadline = start + CFG["shake_timeout"] if until_reel else None
    if unconfirmed:
        deadline = min(deadline if deadline is not None else float("inf"), start + 2.5)
        log(tr("Lançamento incerto. Verificação de até {:g} s.").format(deadline - start))
    while not stop.is_set():
        d = detect(scr.grab_region(capture_region()))
        if d and d["fish_x"] is not None:
            log(tr("Minigame detectado após {} Enter.").format(sent))
            return True
        now = time.monotonic()
        if deadline is not None and now >= deadline:
            log(tr("Tempo esgotado após {} Enter.").format(sent))
            return False
        if now >= next_press and (until_reel or sent < CFG["shake_presses"]):
            if stop.is_set():
                return False
            inp.tap(inp.e.KEY_ENTER)
            sent += 1
            next_press = time.monotonic() + CFG["shake_interval"]
            if not until_reel and sent >= CFG["shake_presses"]:
                after_presses = time.monotonic() + CFG["reel_wait_timeout"]
                deadline = min(deadline, after_presses) if unconfirmed else after_presses
                log(tr("{} Enter enviados. Aguardando a barra.").format(sent))
        stop.wait(.015)
    return False


def reel(inp, scr, stop):
    phase(tr("Recolhimento"))
    if CFG["rod"] == "merlin":
        log(tr("Merlin’s Staff • acompanhando a barra branca ou rosa."))
    elif CFG["rod"] == "general":
        log(tr("Geral • detecção por cores e contornos da barra e do peixe."))
    precise = CFG["precision"]
    ctl = PrecisionController() if precise else Controller()
    if precise:
        log(tr("Precisão máxima • acompanhando a velocidade do peixe e da barra."))
    start = last_seen = last_motion = time.monotonic()
    position = None
    try:
        while not stop.is_set():
            d = detect(scr.grab_region(capture_region()), tracking=precise)
            now = time.monotonic()
            if stop.is_set():
                return False
            if now - start >= CFG["reel_timeout"]:
                log(tr("Tempo de recolhimento esgotado."))
                return False
            if d is None or d["fish_x"] is None:
                # Um reflexo claro pode sobreviver à saída do minigame.
                # Somente o par barra + marcador renova o tempo de atividade.
                if d is not None and not precise and position is not None and now - last_seen < .4:
                    inp.hold(ctl.step(d["bar_c"], position[0], d["bar_r"] - d["bar_l"], now))
                elif now - last_seen > (min(.085, CFG["gap_keep"]) if precise else CFG["gap_keep"]):
                    inp.hold(False)
                grace = CFG["reel_end_grace"]
                if d is not None:
                    grace = max(grace, .65)
                if now - last_seen >= grace:
                    return True
            else:
                last_seen = now
                current = (d["fish_x"], d["bar_l"], d["bar_r"])
                if position is None or any(abs(a - b) >= 2 for a, b in zip(current, position)):
                    position, last_motion = current, now
                elif now - last_motion >= 8:
                    log(tr("Peixe e barra imóveis por 8 s."))
                    return False
                width = d["bar_r"] - d["bar_l"] + int(precise)
                inp.hold(ctl.step(d["bar_c"], d["fish_x"], width, now))
            stop.wait(CFG["loop_sleep"])
    finally:
        inp.hold(False)
    return False


def use_items(inp, stop, schedule):
    """Consome no máximo uma dose por slot e reequipa a vara uma vez."""
    from evdev import ecodes

    config = schedule.config
    handled = set()
    while not stop.is_set():
        key = schedule.next_due(time.monotonic(), handled)
        if key is None:
            break
        if not handled:
            phase(tr("Usando itens"))
        handled.add(key)
        item = config["slots"][key]
        inp.tap(ecodes.ecodes["KEY_" + key], .05)
        if stop.wait(config["equip_ms"] / 1000):
            break
        inp.hold(True)
        try:
            stop.wait(.09)
        finally:
            inp.hold(False)
        schedule.record(key, time.monotonic())
        write_settings(CFG)
        log(tr("Slot {} • clique de uso enviado • {}/{}").format(
            key, item["used"], item["limit"] or "∞"))
        if stop.wait(config["use_ms"] / 1000):
            break

    if handled:
        if stop.is_set():
            log(tr("Uso interrompido. Confira a vara antes de reiniciar."))
            return
        inp.tap(ecodes.ecodes["KEY_" + config["rod"]], .05)
        log(tr("Tecla da vara enviada • slot {}").format(config["rod"]))
        stop.wait(.4)  # Tempo da vara, independente da espera antes de usar itens.


def session(stop, navigate):
    from evdev import ecodes
    schedule = hotbar.Schedule(hotbar.selected(CFG), time.monotonic())
    scr = Screen()
    log(f"KWin • {scr.w} × {scr.h}")
    inp = Input()
    fails = 0
    completed = 0
    limit = None if CFG["infinite"] else CFG["cycle_limit"]
    try:
        if stop.is_set():
            return
        if schedule.config["immediate"]:
            use_items(inp, stop, schedule)
            if stop.is_set():
                return
        if CFG["nav_key_once"] and not navigate.is_set():
            inp.tap(ecodes.KEY_BACKSLASH)
            navigate.set()
            log(tr("Tecla de navegação enviada."))
        while not stop.is_set():
            try:
                # Após uma falha, confira se a pesca apareceu tarde ou ainda
                # está em curso antes de enviar outro clique de lançamento.
                active = None
                if fails:
                    active = detect(scr.grab_region(capture_region()), tracking=CFG["precision"])
                    if stop.is_set():
                        return
                if active is not None and active["fish_x"] is not None:
                    log(tr("Minigame encontrado. Retomando sem lançar."))
                    ready = True
                else:
                    result = cast(inp, scr, stop)
                    if not result or stop.is_set():
                        return
                    if result is CAST_NO_RISE and completed and not fails:
                        # O clique pode ter chegado durante a animação da captura.
                        # Só a primeira repetição é rápida. A próxima iteração
                        # verifica se o minigame já apareceu antes de clicar.
                        log(tr("Sem subida após a pesca. Vou verificar a tela e tentar de novo."))
                        ready = False
                    else:
                        ready = shake(inp, scr, stop, result in (CAST_NO_RISE, CAST_UNCONFIRMED))
                if stop.is_set():
                    return
                finished = ready and reel(inp, scr, stop)
            except CaptureError as exc:
                # Nunca repetir cliques da hotbar em caso de erro de captura.
                inp.hold(False)
                log(tr("Falha na captura: {}").format(exc))
                finished = False
            if stop.is_set():
                return
            if not finished:
                fails += 1
                if fails >= CFG["max_fails"]:
                    log(tr("Limite de falhas. Confira a área e a navegação do Roblox."))
                    return
                phase(tr("Recuperando pesca • falha {}/{}").format(fails, CFG["max_fails"]))
                if stop.wait(min(.45 * fails, 2.)):
                    return
                continue
            fails = 0
            phase(tr("Fim do ciclo"))
            completed += 1
            report("cycle", 1)
            if limit is not None and completed >= limit:
                log(tr("Limite de ciclos atingido • {}/{}").format(completed, limit))
                return
            if stop.wait(CFG["after_catch_wait"]):
                return
            use_items(inp, stop, schedule)
    finally:
        inp.close()


# Ferramentas
# =====================================================================
def _fmt(d):
    if d is None:
        return "sem minigame"
    f = "  -  " if d["fish_x"] is None else f"{d['fish_x']:6.1f}"
    err = "  -  " if d["fish_x"] is None else f"{d['fish_x'] - d['bar_c']:+6.1f}"
    return (f"barra {d['bar_l']:4d}..{d['bar_r']:4d} (c={d['bar_c']:6.1f}, "
            f"larg={d['bar_r'] - d['bar_l'] + 1})  peixe x={f}  erro={err}")


def cmd_watch():
    scr = Screen()
    print("Ctrl+C para sair. Posicoes em px relativos a regiao do minigame.")
    print(f"formato de pixel do KWin: {getattr(scr, 'fmt', '?')}")
    try:
        while True:
            t = time.monotonic()
            img = scr.grab_region(capture_region())
            ms = (time.monotonic() - t) * 1000
            print(f"[{ms:3.0f} ms] " + _fmt(detect(img)))
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass


def cmd_shot():
    from PIL import Image

    delay = float(sys.argv[2]) if len(sys.argv) > 2 else 5.0
    scr = Screen()
    print(f"Capturando em {delay:.0f}s... va para o jogo.")
    time.sleep(delay)
    img = scr.grab_screen()
    path = os.path.expanduser("~/fisch_shot.png")
    Image.fromarray(np.ascontiguousarray(img)).save(path)
    print(f"Salvo em {path} ({scr.w}x{scr.h})")


def cmd_test():
    from PIL import Image, ImageDraw

    full = np.array(Image.open(sys.argv[2]).convert("RGB"))
    crop = crop_region(full, capture_region())
    d = detect(crop)
    print("recorte:", crop.shape[1], "x", crop.shape[0])
    print(_fmt(d))
    im = Image.fromarray(np.ascontiguousarray(crop))
    if d:
        dr = ImageDraw.Draw(im)
        dr.line([(d["bar_l"], 0), (d["bar_l"], crop.shape[0])], fill=(0, 255, 0))
        dr.line([(d["bar_r"], 0), (d["bar_r"], crop.shape[0])], fill=(0, 255, 0))
        if d["fish_x"] is not None:
            dr.line([(d["fish_x"], 0), (d["fish_x"], crop.shape[0])], fill=(255, 0, 255))
    out = os.path.expanduser("~/fisch_debug.png")
    im.save(out)
    print("debug salvo em", out)


def cmd_probe():
    """Com o minigame aberto: lista as cores que NAO sao a barra branca dentro dela
    (a linha do peixe deve aparecer no topo da lista)."""
    scr = Screen()
    print("Abra o minigame; capturando em 4s...")
    time.sleep(4)
    img = scr.grab_region(capture_region())
    d = detect(img)
    if d is None:
        print("minigame nao detectado")
        return
    sub = img[:, d["bar_l"] + 5: d["bar_r"] - 5]
    flat = sub.reshape(-1, 3)
    flat = flat[~mask_bar(sub).reshape(-1)]
    cols, counts = np.unique(flat, axis=0, return_counts=True)
    order = np.argsort(-counts)[:10]
    print(f"formato KWin={getattr(scr, 'fmt', '?')}  fish_rgb configurado={CFG['fish_rgb']}")
    print("cores (R,G,B) mais comuns dentro da barra, fora o branco:")
    for i in order:
        print("  ", tuple(int(c) for c in cols[i]), counts[i])


def cmd_keytest():
    """Testa se o teclado virtual funciona: abra um editor de texto (Kate) e clique nele."""
    from evdev import ecodes as e

    inp = Input()
    print("Clique dentro de um editor de texto. Enter x5 em 5s...")
    time.sleep(5)
    for _ in range(5):
        inp.tap(e.KEY_ENTER)
        time.sleep(0.4)
    inp.close()
    print("fim: apareceram 5 linhas novas no editor?")


def cmd_burst():
    """Salva uma rajada de prints em ~/fisch_burst/ (pra calibrar o lancamento)."""
    from PIL import Image

    n = int(sys.argv[2]) if len(sys.argv) > 2 else 14
    gap = float(sys.argv[3]) if len(sys.argv) > 3 else 0.15
    scr = Screen()
    outdir = os.path.expanduser("~/fisch_burst")
    os.makedirs(outdir, exist_ok=True)
    print("Comeco em 4s... va pro jogo e segure o clique pra lancar quando a rajada iniciar.")
    time.sleep(4)
    print("CAPTURANDO!")
    frames, t0 = [], time.monotonic()
    for _ in range(n):
        frames.append((time.monotonic() - t0, np.ascontiguousarray(scr.grab_screen())))
        time.sleep(gap)
    for i, (t, img) in enumerate(frames):
        Image.fromarray(img).save(f"{outdir}/{i:02d}_{t:.2f}s.png", compress_level=1)
    print(f"{n} prints salvos em {outdir}")


if __name__ == "__main__":
    import hud
    mode = sys.argv[1] if len(sys.argv) > 1 else "run"
    hud.load_settings(sys.modules[__name__])
    if mode in ("run", "hud"):
        hud.launch(sys.modules[__name__])
    else:
        {"watch": cmd_watch, "shot": cmd_shot, "test": cmd_test,
         "probe": cmd_probe, "keytest": cmd_keytest, "burst": cmd_burst}[mode]()

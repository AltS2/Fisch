#!/usr/bin/python3
"""Fisch para KDE Wayland. Abra o HUD ou use run, watch, shot, test, probe, keytest e burst."""
from pathlib import Path
import fisica
import hotbar
import json
from datetime import datetime, timezone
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
    predictive=True,
    # Física de referência. Atualizações não substituem uma medição do usuário.
    physics=dict(right=663.0803890848186, left=622.927131211095, drag=0.,
                 delay=.055, score=.8186721335378463, screen=1920,
                 peak_right=180.15349169188175, peak_left=164.68858493356856),
    use_physics=True,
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
    key_navigation="KEY_BACKSLASH",
    nav_key_once=False,     # nome legado, alterna a navegação em cada Shake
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
    deadband_frac=0.05,     # margem central de 5% da largura da barra
    vel_window=0.08,        # janela (s) pra estimar a velocidade da barra
    loop_sleep=0.004,       # pausa entre capturas no minigame (evita spin e ruido)
    gap_keep=0.3,           # se a barra some por menos que isso, mantem o clique
    reel_end_grace=0.35,     # s sem ver a barra = pescaria terminou
    reel_timeout=90,

    after_catch_wait=0.1,   # espera depois de pegar o peixe
    max_fails=5,            # reinicia a captura no infinito ou pausa no modo limitado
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


def bar_runs(cols, gap, fish):
    """A seta e o marcador sobrepostos podem ocultar mais que a lacuna comum."""
    runs = _runs(cols, gap)
    if fish is not None:
        for i in range(1, len(runs)):
            a, b = runs[i-1]
            c, d = runs[i]
            if b < fish < c and c - b - 1 <= gap + 8 and min(b-a, d-c) >= 4:
                runs[i-1:i+1] = [(a, d)]
                break
    return runs


def marker_peak(frame, marker, counts, rgb):
    """Desempate entre linhas verticais pela proximidade da cor configurada."""
    peak = int(counts.argmax())
    if counts[peak] < CFG["fish_min_col_px"]:
        return peak
    strong = np.flatnonzero(counts >= max(CFG["fish_min_col_px"], counts[peak] * .93))
    if len(strong) < 2 or strong[-1]-strong[0] < 12 or len(strong) > 100:
        return peak
    # Compare apenas as colunas concorrentes, ignorando o fundo da faixa.
    err = np.abs(frame[:, strong].astype(np.int16)-np.asarray(rgb, dtype=np.int16)).sum(2)
    score = (err*marker[:, strong]).sum(0)/counts[strong] + (counts[peak]-counts[strong])*.5
    return int(strong[score.argmin()])


def find_fish(img, *, tracking=False):
    """x (px) da linha do peixe no recorte, ou None."""
    marker = mask_rgb(img, CFG["fish_rgb"], CFG["fish_tol"])
    fc = marker.sum(axis=0)
    if fc.max() < CFG["fish_min_col_px"]:
        return None
    m = marker_peak(img, marker, fc, CFG["fish_rgb"])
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


def mask_alert(strip):
    """Faixa de erro translúcida. O fundo altera o brilho e a saturação."""
    r, g, b = strip.astype(np.int16).transpose(2, 0, 1)
    return ((r >= 62) & (r <= 140) & (g >= 22) & (g <= 82) & (b >= 20) & (b <= 84)
            & (r-g >= 26) & (r-g <= 84) & (np.abs(g-b) <= 15))


def wishkeeper_bar(band, fish, gap):
    """Separe a barra vermelha da Wishmas e da Wishkeeper do trilho e do cenário."""
    h, w = band.shape[:2]
    mid = h // 2
    r, g, b = band[mid, ::3].astype(np.int16).T
    if np.count_nonzero((r-g >= 85) & (g <= 80) & (b <= 95)) < 5:
        return None
    # A faixa pode inclinar durante a animação. Meça o miolo e confirme
    # o degradê vertical em várias colunas, sem depender das setas ou do halo.
    r, g, b = band[::2].astype(np.int16).transpose(2, 0, 1)
    red = (r >= 94) & (r-g >= 85) & (g <= 80) & (b <= 95) & (np.abs(g-b) < 42)
    # O efeito alaranjado também colore as margens do trilho. Delimite a
    # barra pelo vermelho escuro do miolo, não pelos reflexos das margens.
    core = red & (g < 54) & (r < 220)
    quarter = len(r)//4
    cols = np.flatnonzero(core[quarter:-quarter].mean(axis=0) >= .20)
    if len(cols) < max(16, h//2):
        return None
    split = len(r)//2
    upper = np.where(red[:split], r[:split], 0).max(0)
    lower = np.where(red[split:], r[split:], 255).min(0)
    evidence = (upper >= 165) & (lower <= 195) & (upper-lower >= 32)
    # Considere a inclinação do degradê dentro do trilho, e não apenas
    # o contraste com o fundo que aparece acima e abaixo dele.
    inner = r[quarter:split].mean(0) - r[split:-quarter].mean(0)
    evidence &= (inner > 12) | (red.mean(0) >= .65)
    # Descarte pontos isolados do cenário, preservando o relevo das pontas.
    evidence &= np.convolve(evidence.astype(np.int16), [1, 1, 1, 1, 1], "same") >= 3
    runs = bar_runs(cols, max(gap, h//3), fish)
    for left, right in sorted(runs, key=lambda pair: pair[0]-pair[1]):
        anchors = np.flatnonzero(evidence[left:right+1]) + left
        if len(anchors) < max(10, h//5):
            continue
        # Preserve as pontas arredondadas, sem incluir o cenário contíguo.
        margin_l, margin_r = int(anchors[0])-left, right-int(anchors[-1])
        # A própria linha do peixe interrompe o degradê ao cruzar uma ponta.
        limit_l = h*.45 if left <= fish <= anchors[0] else h//4
        limit_r = h*.45 if anchors[-1] <= fish <= right else h//4
        if margin_l > limit_l:
            left = int(anchors[0])-min(margin_r, h//6)
        if margin_r > limit_r:
            right = int(anchors[-1])+min(margin_l, h//6)
        width = right-left+1
        if max(16, h//2) <= width <= .92*w and len(anchors) >= .4*width:
            return dict(bar_l=left, bar_r=right, bar_c=(left+right)/2, fish_x=fish,
                        wishkeeper=True)
    return None


def alert_bar(band, fish, gap):
    # A linha vertical ultrapassa a barra. Exija preenchimento no meio
    # e contraste com o cenário acima e abaixo para não seguir o fundo.
    h, w = band.shape[:2]
    mid = band[h//4:h-h//4]
    score = mask_alert(mid).mean(axis=0)
    cols = np.flatnonzero(score >= .55)
    minimum = max(10, h//5)
    if len(cols) < minimum:
        return None
    # Uma barra clara envolvendo o peixe tem prioridade sobre o cenário vermelho.
    light = np.flatnonzero(mask_merlin(mid).mean(axis=0) >= .55)
    if any(a < fish < b and b-a+1 >= minimum for a, b in bar_runs(light, gap, fish)):
        return None
    rim = max(1, h//12)
    for l, r in sorted(bar_runs(cols, gap, fish), key=lambda pair: pair[0]-pair[1]):
        # A faixa de alerta só aparece com o peixe fora ou sobre uma ponta.
        if l+gap < fish < r-gap:
            continue
        if not minimum <= r-l+1 <= .92*w or score[l:r+1].mean() < .60:
            continue
        span = slice(l, r+1)
        fill = mid[:, span].mean(axis=0)
        if all((np.abs(edge[:, span].mean(axis=0)-fill).max(axis=1) >= 12).mean() >= .55
               for edge in (band[:rim], band[-rim:])):
            return dict(bar_l=l, bar_r=r, bar_c=(l+r)/2, fish_x=fish, alert=True)
    return None


def detect_merlin(img):
    return detect_colored(img, mask_merlin, alert=True)


def detect_colored(img, color_mask, preset=None, *, alert=False, recovery=None):
    """Mede a largura atual da barra usando a linha do peixe como referência."""
    # Use a cor da linha do peixe para isolar a faixa do jogo
    # e excluir as asas, reflexos e outros objetos claros acima e abaixo.
    preset = preset or {}
    rgb = preset.get("fish_rgb", CFG["fish_rgb"])
    tolerance = preset.get("fish_tol", min(8, CFG["fish_tol"]))
    for frame in (img, img[:, :, ::-1]):
        marker = mask_rgb(frame, rgb, tolerance)
        counts = marker.sum(axis=0)
        peak = marker_peak(frame, marker, counts, rgb)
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
        if recovery is not None:
            return skins.recolored(frame[top:bottom+1], left, right, *recovery)
        fish = (left + right) / 2
        pad = height // 5
        strip = frame[top + pad:bottom + 1 - pad]
        gap = max(CFG["bar_gap_px"], right - left + 5)
        if alert:
            band = frame[top:bottom+1]
            result = wishkeeper_bar(band, fish, gap) or alert_bar(band, fish, gap)
            if result is not None:
                return result
        if color_mask is None:
            continue
        matches = color_mask(strip)
        cols = np.flatnonzero(matches.mean(axis=0) >= .45)
        # Una os lados quando o marcador cobre o meio da barra pequena.
        runs = bar_runs(cols, gap, fish)
        if not runs:
            continue
        l, end = max(runs, key=lambda run: run[1] - run[0])
        if end - l + 1 >= max(10, round(height * .20)):
            return dict(bar_l=l, bar_r=end, bar_c=(l + end) / 2, fish_x=fish)
    return None


def detect_preset(img, preset):
    # Um perfil antigo permanece estritamente por cor até o usuário optar pelas skins.
    if preset.get("shapes"):
        result = skins.styled(img) or detect_colored(img, None, preset, alert=True) or skins.detect(img)
        if result is not None:
            return result
    return detect_colored(img, lambda strip: mask_preset(strip, preset), preset)


def detect(img, *, tracking=False):
    """img = recorte RGB da regiao do minigame.
    Retorna dict(bar_l, bar_r, bar_c, fish_x) ou None se nao ha minigame."""
    if CFG["rod"].startswith("custom:"):
        preset = CFG["presets"][CFG["rod"]]
        return detect_preset(img, preset)
    special = skins.styled(img)
    if special:
        return special
    if CFG["rod"] in ("merlin", "general"):
        # Preserve a leitura rápida das barras clássicas e da Merlin.
        result = detect_merlin(img)
        if result is not None:
            return result
        if CFG["rod"] == "merlin":
            return skins.detect(img)
        result = skins.detect(img)
        if result is not None:
            return result
    elif CFG["rod"] == "normal":
        result = detect_colored(img, None, alert=True)
        if result is not None:
            return result
    normal = detect_normal(img, tracking=tracking)
    if CFG["rod"] == "normal" and not (normal and normal["fish_x"] is not None):
        return skins.detect(img) or normal
    return normal


def detect_normal(img, *, tracking=False):
    white = mask_bar(img)
    cols = np.flatnonzero(white.sum(axis=0) >= CFG["bar_min_col_px"])
    if not len(cols):
        return None
    fish = find_fish(img, tracking=tracking)
    runs = bar_runs(cols, CFG["bar_gap_px"], fish)
    # Só relaxe a largura mínima durante um recolhimento já confirmado.
    minimum = CFG["bar_min_width"]
    if tracking:
        minimum = min(minimum, max(12, round(img.shape[1] * .015)))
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
class _PulseControl:
    """Dosagem do clique pelo tempo entre leituras, sem bloquear a captura."""
    def __init__(self):
        self.hold = False
        self.last = None
        self.balance = 0.
        self.pulsing = False
        self.model = {}
        self.screen = None
        self.commands = deque()
        self.tracker = fisica.BarTracker()

    @staticmethod
    def fast_target(samples, speed):
        """Nas arrancadas e viradas, descarte a direção antiga sem amplificar tremores."""
        now, _, fish = samples[-1]
        for t, _, old in reversed(samples):
            dt = now-t
            if dt < .012:
                continue
            delta = fish-old
            if dt <= .040 and abs(delta) >= 3:
                recent = delta/dt
                if abs(recent) >= 120 and (recent*speed <= 0 or abs(recent-speed) >= 75):
                    return recent
            break
        return speed

    def correction(self, offset, speed, fish_v, horizon, now, window):
        """Projete até a próxima resposta visível e freie pela velocidade relativa."""
        # Uma arrancada não costuma manter o pico de velocidade por todo o
        # tempo de frenagem. Preserve a direção e limite a extrapolação.
        if self.model and abs(fish_v) > 60:
            fish_v *= max(.65, 60/abs(fish_v))
        self.bar_v, self.fish_v = speed, fish_v
        self.relative = speed - fish_v
        self.projection = horizon
        if not self.model or not horizon:
            return offset + (fish_v - speed) * horizon
        delay = self.model["delay"]
        scale = self.screen / self.model["screen"]
        # A velocidade observada representa o meio da janela. Reproduza os
        # comandos que ainda não tiveram efeito nessa leitura, sem duplicá-los.
        if self.last is None or now - self.last > .085:
            self.commands.clear()
        start = now - delay - min(window, .085) / 2
        while len(self.commands) > 1 and self.commands[1][0] <= start:
            self.commands.popleft()
        future = speed / scale
        for i, (stamp, right) in enumerate(self.commands):
            end = self.commands[i+1][0] if i+1 < len(self.commands) else now
            _, future = fisica.advance(self.model, future, right, end - max(start, stamp))
        future *= scale
        self.relative = relative = future - fish_v
        # O atraso já entra no deslocamento abaixo. Use só a parte da
        # distância de frenagem posterior à resposta do comando.
        lead = horizon
        if relative:
            brake = fisica.braking(self.model, relative, self.screen) / relative - delay
            lead = max(.9 * horizon, min(1.5 * horizon, brake))
        self.projection = delay + lead
        return offset + (fish_v - .5 * (speed + future)) * delay - relative * lead

    def drive(self, offset, predicted, width, now, margin, horizon, fish_v=0.):
        # PD: o erro projetado combina distância e velocidade relativa.
        # Dose a frenagem mesmo com o peixe rápido quando ainda há espaço.
        self.predicted = predicted
        braking = self.relative * predicted < 0
        chasing = abs(offset) >= min(18, width * .25) and offset * predicted > 0
        gain = 75 if self.model else 180
        band = margin + horizon * max(0., gain - 1.5 * abs(fish_v))
        # Sem uma medição de atraso, preserve a resposta rápida nas viradas.
        moderate = abs(self.relative) < 100 and abs(fish_v) < 160
        if braking and not chasing and (self.model or moderate):
            room = min((.20 if self.model else .12) * width, 75 * horizon)
            band = max(band, margin + room * 100 / max(100., abs(self.relative)))
        band = max(1., band)
        self.pulsing = not chasing and abs(predicted) < band
        self.reason = ("brake_pwm" if braking else "track_pwm") if self.pulsing else (
            "brake" if braking else "chase")
        demand = 1. if predicted > 0 else -1.
        if not self.pulsing or self.last is None or now - self.last > .085:
            self.balance = 0.
            self.hold = (predicted > 0) == CFG["hold_moves_right"]
        else:
            # A diferença acumulada controla a duração dos pulsos sem esperas.
            direction = 1 if self.hold == CFG["hold_moves_right"] else -1
            demand = predicted / band
            if self.model:
                left, right = self.model["left"], self.model["right"]
                bias = max(-.25, min(.25, (left-right)/(left+right)))
                demand += bias * (1 - abs(demand))
            self.balance += (now - self.last) * (demand - direction)
            threshold = .007 if self.model and abs(self.relative) > 25 else .010
            if self.balance * direction <= -threshold:
                self.hold = not self.hold
        self.demand = demand
        if self.model and horizon:
            right = self.hold == CFG["hold_moves_right"]
            if not self.commands or self.commands[-1][1] != right:
                self.commands.append((now, right))
        self.last = now
        return self.hold

    def decision(self, stamp, fish):
        target = fish + self.fish_v * self.projection
        return dict(t=stamp, reason=self.reason, down=bool(self.hold),
                    center=self.tracker.center, width=self.tracker.width, fish=fish,
                    bar_v=self.bar_v, fish_v=self.fish_v, relative_v=self.relative,
                    predicted_error=self.predicted, predicted_bar=target-self.predicted,
                    predicted_fish=target, horizon=self.projection, demand=self.demand)


class Controller(_PulseControl):
    def __init__(self):
        super().__init__()
        self.hist = deque()

    def step(self, bar_c, fish_x, bar_w, now):
        bar_c, bar_w = self.tracker.update(now, bar_c, bar_w, fish_x)
        self.hist.append((now, bar_c, fish_x))
        while now - self.hist[0][0] > CFG["vel_window"]:
            self.hist.popleft()
        t, b, fish = self.hist[0]
        dt = now - t
        v = fish_v = 0.
        if dt >= .02:
            v = (bar_c - b) / dt
            fish_v = max(-350., min(350., (fish_x - fish) / dt))
        fish_v = max(-350., min(350., self.fast_target(self.hist, fish_v)))
        err = fish_x - bar_c
        predicted = self.correction(err, v, fish_v, CFG["lead"], now, dt)
        db = max(CFG["deadband_px"], CFG["deadband_frac"] * bar_w)
        return self.drive(err, predicted, bar_w, now, db, CFG["lead"], fish_v)


class PrecisionController(_PulseControl):
    """Prevê o erro relativo usando as velocidades do peixe e da barra."""
    def __init__(self):
        super().__init__()
        self.samples = deque()

    def step(self, bar_c, fish_x, bar_w, now):
        bar_c, bar_w = self.tracker.update(now, bar_c, bar_w, fish_x)
        samples = self.samples
        while samples and now - samples[0][0] > .085:
            samples.popleft()
        samples.append((now, bar_c, fish_x))
        bar_v = fish_v = 0.0
        window = now - samples[0][0]
        # Use intervalos em segundos para tolerar variações na taxa de captura.
        if now - samples[0][0] >= .012:
            t, b, f = samples[0]
            bar_v = (bar_c - b) / (now - t)
            fish_v = (fish_x - f) / (now - t)
            # Dê prioridade às últimas leituras quando o peixe freia ou vira.
            for t, b, f in reversed(samples):
                if now - t >= .020:
                    window = .7 * (now - t) + .3 * window
                    bar_v = .7 * (bar_c - b) / (now - t) + .3 * bar_v
                    recent = (fish_x - f) / (now - t)
                    if recent * fish_v <= 0 or abs(recent) < .5 * abs(fish_v):
                        fish_v = recent
                    else:
                        fish_v = .7 * recent + .3 * fish_v
                    break

        # A barra só recebe segurar/soltar. Antecipe a frenagem e limite
        # a previsão do peixe para não perseguir saltos isolados da imagem.
        horizon = .19 if self.model else min(.14, .125 + bar_w * .00015)
        fish_v = self.fast_target(samples, fish_v)
        cap = max(55, min(90, bar_w * .65))
        target_v = max(-cap / horizon, min(cap / horizon, fish_v))
        error = self.correction(fish_x - bar_c, bar_v, target_v, horizon, now, window)
        margin = max(1.5, min(5, bar_w * .025))
        return self.drive(fish_x - bar_c, error, bar_w, now, margin, horizon, fish_v)


# =====================================================================
# Captura de tela (KWin ScreenShot2)
# =====================================================================
class CaptureError(RuntimeError):
    """Falha de leitura que permite verificar a tela antes de retomar."""


class Screen:
    def __init__(self, dimensions=None):
        import dbus

        self.dbus = dbus
        self.bus = None
        try:
            self.bus = dbus.SessionBus(private=True)
            obj = self.bus.get_object("org.kde.KWin", "/org/kde/KWin/ScreenShot2")
            self.iface = dbus.Interface(obj, "org.kde.KWin.ScreenShot2")
            if dimensions is None:
                self.h, self.w = self.grab_screen().shape[:2]
            else:
                self.h, self.w = dimensions
        except dbus.exceptions.DBusException as exc:
            self.close()
            raise CaptureError(str(exc)) from exc
        except Exception:
            self.close()
            raise

    def close(self):
        if self.bus is not None:
            try:
                self.bus.close()
            except self.dbus.exceptions.DBusException:
                pass  # A conexão privada pode já ter sido encerrada pelo KWin.
            self.bus = None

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

    def capture_peer(self):
        # A conexão privada é criada e fechada pela própria tarefa.
        return Screen((self.h, self.w))

    def _rect(self, region):
        fx, fy, fw, fh = region
        ox, oy = CFG["screen_offset"]
        x, y = ox + int(fx * self.w), oy + int(fy * self.h)
        w, h = max(1, int(fw * self.w)), max(1, int(fh * self.h))
        return x, y, w, h

    def grab_region(self, region):
        return self._area(*self._rect(region))

    def grab_with_hud(self, region):
        # Um único pedido ao KWin evita duas esperas pelo compositor.
        x, y, w, h = self._rect(region)
        u, v, a, b = self._rect(lancamento.HUD_REGION)
        left, top = min(x, u), min(y, v)
        frame = self._area(left, top, max(x+w, u+a)-left, max(y+h, v+b)-top)
        return (frame[y-top:y-top+h, x-left:x-left+w],
                frame[v-top:v-top+b, u-left:u-left+a])

    def _area(self, x, y, w, h):
        try:
            return self._grab(self.iface.CaptureArea, x, y, w, h)
        except self.dbus.exceptions.DBusException as exc:
            raise CaptureError(str(exc)) from exc


# =====================================================================
# Input virtual (uinput)
# =====================================================================
# Só a HUD prepara os dispositivos antecipadamente. O compositor ainda
# recebe o intervalo de reconhecimento, sem enviar teclas nem cliques.
_input_pool = _prepared = None


def prepare_input():
    global _prepared
    if _input_pool is not None and _prepared is None:
        _prepared = _input_pool.submit(Input)


def session_input():
    global _prepared
    pending, _prepared = _prepared, None
    return pending.result() if pending is not None else Input()


def warmup():
    from concurrent.futures import ThreadPoolExecutor
    global _input_pool
    _input_pool = ThreadPoolExecutor(max_workers=1)
    prepare_input()


def cooldown():
    global _input_pool, _prepared
    if _input_pool is not None:
        _input_pool.shutdown(wait=True)
        _input_pool = None
    if _prepared is not None:
        pending, _prepared = _prepared, None
        if pending.exception() is None:
            pending.result().close()


class Input:
    def __init__(self):
        from evdev import UInput, UInputError, ecodes as e

        self.e = e
        # teclado "completo" pra ser reconhecido como teclado de verdade pelo sistema
        try:
            self.kb = UInput({e.EV_KEY: list(range(1, 249))}, name="fisch-kb")
            try:
                self.ms = UInput(
                    {e.EV_KEY: [e.BTN_LEFT], e.EV_REL: [e.REL_X, e.REL_Y]}, name="fisch-mouse"
                )
            except Exception:
                self.kb.close()
                raise
        except UInputError as exc:
            raise OSError(str(exc)) from exc
        self.holding = False
        time.sleep(1.0)  # deixa o compositor reconhecer os dispositivos

    def hold(self, down):
        if down == self.holding:
            return
        self.ms.write(self.e.EV_KEY, self.e.BTN_LEFT, 1 if down else 0)
        self.ms.syn()
        self.holding = down

    def tap(self, key, delay=0.02):
        self.kb.write(self.e.EV_KEY, key, 1)
        try:
            self.kb.syn()
            time.sleep(delay)
        finally:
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
DEFAULTS = dict(CFG, physics=CFG["physics"].copy())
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


def cast(inp, scr, stop, timed_hold=None):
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
            stop.wait(CFG["cast_hold"] if timed_hold is None else timed_hold)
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


def confirm_reel(scr, stop, first, *, tracking=False, observe=None, history=None):
    """Confirme a abertura em pelo menos três capturas antes de sair do shake."""
    if not first or first["fish_x"] is None:
        return False
    # Uma faixa pequena longe do marcador também pode ser um detalhe do cenário.
    width = first["bar_r"] - first["bar_l"] + 1
    distant = abs(first["fish_x"] - first["bar_c"]) > 2 * width
    previous = first
    suspect = moved = False
    checks = 6 if distant else 2
    index = 0
    while index < checks:
        index += 1
        if stop.wait(.015):
            return False
        image = scr.grab_region(capture_region())
        current = detect(image, tracking=tracking)
        if observe:
            observe("shake", image, current)
        if not current or current["fish_x"] is None:
            return False
        # A barra tem inércia mesmo quando o peixe salta para longe.
        if abs(current["bar_c"] - previous["bar_c"]) > image.shape[1] * .15:
            return False
        if history is not None and history.width:
            # Depois da captura, pequenos reflexos podem sobreviver a
            # várias imagens. Exija movimento coerente antes de clicar.
            if index == 1:
                suspect = lancamento.fragment(first, history.width, image.shape[1])
                if suspect:
                    checks = 6
            if suspect:
                if not lancamento.fragment(current, history.width, image.shape[1]):
                    return False
                delta = abs(current["bar_c"]-first["bar_c"])
                if delta > image.shape[1]*.08:
                    return False
                moved |= delta >= 3 or abs(current["fish_x"]-first["fish_x"]) >= 3
        previous = current
    if stop.is_set() or (suspect and not moved):
        return False
    # Um par falso pode persistir sobre o cenário durante o Shake.
    if hasattr(scr, "grab_screen") and all(lancamento.hud_signals(
            scr.grab_region(lancamento.HUD_REGION))):
        return False
    if history is not None:
        history.width = width
    return True


def shake(inp, scr, stop, unconfirmed=False, *, observe=None, quick=False, budget=None, history=None):
    phase(tr("Verificando lançamento") if unconfirmed else "Shake")
    start = time.monotonic() + CFG["shake_start_delay"]
    hud = lancamento.PhaseHUD()
    next_press = start
    sent = 0
    until_reel = CFG["shake_mode"] == "until_reel"
    deadline = start + CFG["shake_timeout"] if until_reel else None
    if budget is not None and until_reel:
        deadline = min(deadline, start + budget)
    if unconfirmed:
        cutoff = start + (.30 if quick else 2.5)
        deadline = min(deadline, cutoff) if until_reel else cutoff
        log(tr("Lançamento incerto. Verificação de até {:g} s.").format(deadline - start))
    from evdev import ecodes
    navigation = ecodes.ecodes[CFG["key_navigation"]] if CFG["nav_key_once"] else None
    opened = False
    try:
        while not stop.is_set():
            image = scr.grab_region(capture_region())
            visible = any(hud.previous)
            hud.sample(scr, time.monotonic())
            if visible and not any(hud.previous):
                next_press = max(next_press, time.monotonic() + .1)
            tracking = observe is not None or (hud.seen and not any(hud.previous))
            d = detect(image, tracking=tracking)
            if observe:
                observe("shake", image, d)
            if confirm_reel(scr, stop, d, tracking=tracking, observe=observe, history=history):
                log(tr("Minigame detectado após {} Enter.").format(sent))
                return True
            now = time.monotonic()
            if deadline is not None and now >= deadline:
                log(tr("Tempo esgotado após {} Enter.").format(sent))
                return False
            if now >= next_press and (until_reel or sent < CFG["shake_presses"]):
                if stop.is_set():
                    return False
                if navigation is not None and not opened:
                    inp.tap(navigation, .035)
                    opened = True
                    # Verifique a tela de novo antes do primeiro Enter.
                    stop.wait(.025)
                    continue
                inp.tap(inp.e.KEY_ENTER)
                sent += 1
                next_press = time.monotonic() + CFG["shake_interval"]
                if not until_reel and sent >= CFG["shake_presses"]:
                    after_presses = time.monotonic() + CFG["reel_wait_timeout"]
                    deadline = min(deadline, after_presses) if unconfirmed else after_presses
                    log(tr("{} Enter enviados. Aguardando a barra.").format(sent))
            stop.wait(.015)
        return False
    finally:
        if opened:
            inp.tap(navigation, .035)


def reel_reader(ctl):
    """Isole a memória visual entre pescas e respeite perfis estritos de cor."""
    def locate(image):
        return detect(image, tracking=True)

    preset = CFG["presets"].get(CFG["rod"], {})
    shapes = CFG["rod"] == "general" or preset.get("shapes", False)
    tracker = skins.Tracker(ctl.model, ctl.screen, shapes)

    def recover(image, *prediction):
        return detect_colored(image, None, preset, recovery=prediction)

    fallback = recover if shapes or CFG["rod"] in ("normal", "merlin") else None
    # Se a cor conhecida identifica barra e linha, a memória de brilho
    # não deve fixar uma decoração deixada para trás por uma virada rápida.
    primary = None
    if CFG["rod"] == "general":
        primary = detect_merlin
    elif shapes:
        def primary(image):
            return detect_colored(image, lambda a: mask_preset(a, preset), preset, alert=True)
    return lambda image, stamp: tracker.read(image, stamp, locate, fallback, primary)


def save_reel(ctl, start, inputs, decisions, status):
    """Grave apenas depois de soltar o mouse. Uma falha de disco não para a sessão."""
    try:
        directory = SETTINGS.parent / "auditoria"
        directory.mkdir(exist_ok=True)
        path = directory / datetime.now(timezone.utc).strftime("reel-%Y%m%dT%H%M%S.%fZ.json")
        record = dict(version=1, status=status, rod=CFG["rod"], precision=CFG["precision"],
                      screen=ctl.screen, capture=getattr(ctl, "capture", None),
                      model=ctl.model, hold_right=CFG["hold_moves_right"],
                      duration=time.monotonic()-start, inputs=list(inputs), decisions=list(decisions))
        fisica.write_record(path, record)
        for old in sorted(directory.glob("reel-????????T??????.??????Z.json"))[:-20]:
            old.unlink()
    except (OSError, ValueError, TypeError) as exc:
        log(f"Auditoria do reel: {exc}")


def reel(inp, scr, stop):
    phase(tr("Recolhimento"))
    if CFG["rod"] == "merlin":
        log(tr("Merlin’s Staff • acompanhando a barra branca ou rosa."))
    elif CFG["rod"] == "general":
        log(tr("Geral • detecção por cores e contornos da barra e do peixe."))
    precise = CFG["precision"]
    model = fisica.selected(CFG)
    adaptive = precise and CFG["predictive"] and fisica.valid(model)
    if adaptive:
        ctl = fisica.Predictive(model, scr.w, CFG["hold_moves_right"], external_clock=True)
    else:
        ctl = PrecisionController() if precise else Controller()
        ctl.model = model
    ctl.screen = scr.w
    ctl.capture = dict(width=scr.w, height=getattr(scr, "h", None), region=capture_region())
    read = reel_reader(ctl)
    recovery = fisica.HoldRecovery(scr.w, model, CFG["hold_moves_right"])
    if precise:
        log(tr("Precisão máxima • acompanhando a velocidade do peixe e da barra."))
    start = last_seen = last_motion = time.monotonic()
    position = None
    hud = lancamento.PhaseHUD()
    fragment_since = None
    status = "interrupted"
    decisions = deque(maxlen=30000)
    inputs = deque(maxlen=30000)

    ctl.capture["stale"] = 0
    pump = None
    if hasattr(scr, "capture_peer"):
        pump = lancamento.ReelCapture(scr.capture_peer, capture_region(), CFG["loop_sleep"])
        ctl.capture["auxiliary"] = pump.stats

    def send(down):
        inp.hold(down)
        if not inputs or inputs[-1][1] != down:
            stamp = time.monotonic()
            inputs.append([stamp-start, bool(down)])
            if adaptive:
                ctl.command(stamp, down)

    try:
        while not stop.is_set():
            waiting = time.monotonic()
            packet = pump.next() if pump is not None else None
            if packet is not None:
                image, stamp = packet
            else:
                if pump is not None:
                    ctl.capture["fallback"] = pump.error or "timeout"
                    pump.close(wait=0)
                    pump = None
                before = time.monotonic()
                image = scr.grab_region(capture_region())
                stamp = (before+time.monotonic())*.5
            captured = time.monotonic()
            # Um quadro vencido não deve contaminar a memória visual.
            d = read(image, stamp) if captured-stamp <= .060 else None
            now = time.monotonic()
            if stop.is_set():
                return False
            if now - start >= CFG["reel_timeout"]:
                status = "timeout"
                log(tr("Tempo de recolhimento esgotado."))
                return False
            if now-stamp > .060:
                ctl.capture["stale"] += 1
                d = None
            missing = d is None or d["fish_x"] is None
            ended = pump.poll(missing) if pump is not None else hud.sample(scr, now, missing)
            if ended and position is not None:
                decisions.append(dict(t=now-start, reason="hud_returned", down=False))
                status = "ended"
                return True
            if stop.is_set():
                return False
            now = time.monotonic()
            if now-stamp > .060:
                d = None
            if (position is not None and d and d["fish_x"] is not None
                    and lancamento.fragment(d, position[2]-position[1]+1, image.shape[1])):
                # Um ornamento no fim do reel não deve provocar pulsos.
                # Se o encolhimento persistir, aceite a nova largura.
                if fragment_since is None:
                    fragment_since = now
                if now-fragment_since < min(.075, CFG["reel_end_grace"]*.5):
                    d = None
            else:
                fragment_since = None
            if d is None or d["fish_x"] is None:
                # Um reflexo claro pode sobreviver à saída do minigame.
                # Somente o par barra + marcador renova o tempo de atividade.
                recovery.reset_samples()
                fallback = None
                if recovery.pending:
                    send(False)
                elif (adaptive and ctl.previous is not None and not ctl.pulsing
                        and now-ctl.previous < min(.045, CFG["gap_keep"])):
                    send(ctl.choose(now, ctl.tracker.width))
                    fallback = ctl.decision(now-start, ctl.fish.x)
                    fallback["reason"] = "predicted_gap"
                elif ctl.pulsing:
                    # Sem o alvo, não transforme um pulso em clique longo.
                    if now - last_seen >= min(.035, CFG["gap_keep"]):
                        send(False)
                        ctl.last = None
                elif d is not None and not precise and position is not None and now - last_seen < .4:
                    send(ctl.step(d["bar_c"], position[0], d["bar_r"] - d["bar_l"] + 1, now))
                    fallback = ctl.decision(now-start, position[0])
                    fallback["reused_fish"] = True
                elif now - last_seen > (min(.085, CFG["gap_keep"]) if precise else CFG["gap_keep"]):
                    send(False)
                decisions.append(fallback or dict(t=now-start, reason="lost",
                                                  down=inputs[-1][1] if inputs else False))
                grace = CFG["reel_end_grace"]
                if d is not None:
                    grace = max(grace, .4)
                if now - last_seen >= grace:
                    status = "ended" if position is not None else "unconfirmed"
                    return position is not None
            else:
                last_seen = now
                current = (d["fish_x"], d["bar_l"], d["bar_r"])
                if position is None or any(abs(a - b) >= 2 for a, b in zip(current, position)):
                    position, last_motion = current, now
                elif now - last_motion >= 4:
                    status = "frozen"
                    log(tr("Peixe e barra imóveis por 4 s."))
                    return None
                width = d["bar_r"] - d["bar_l"] + 1
                if adaptive:
                    command = ctl.step(d["bar_c"], d["fish_x"], width, now,
                                       now-stamp, d.get("source") == "partial")
                else:
                    command = ctl.step(d["bar_c"], d["fish_x"], width, now)
                actual, action = recovery.update(
                    now, command, d["bar_c"], d["fish_x"], width, image.shape[1],
                    d.get("source") != "partial" and now-stamp <= .060)
                send(actual)
                if not adaptive and actual != command and ctl.commands:
                    # O controle clássico registra a intenção em drive().
                    # Corrija o histórico usado na compensação de atraso.
                    if ctl.commands[-1][0] == now:
                        ctl.commands.pop()
                    right = actual == CFG["hold_moves_right"]
                    if not ctl.commands or ctl.commands[-1][1] != right:
                        ctl.commands.append((now, right))
                decision = ctl.decision(now-start, d["fish_x"])
                if action:
                    decision.update(recovery=action, requested=bool(command), down=bool(actual))
                decision.update(raw_center=d["bar_c"], raw_width=width, source=d.get("source", "detector"))
                if "confidence" in d:
                    decision.update(confidence=d["confidence"], marker_width=d["marker_width"],
                                    icon_only=d["icon_only"])
                decision.update(frame_age=now-stamp, capture_wait=captured-waiting,
                                detection=now-captured,
                                processing=time.monotonic()-now)
                decisions.append(decision)
            if pump is None:
                stop.wait(CFG["loop_sleep"])
    finally:
        try:
            send(False)
        finally:
            if pump is not None:
                pump.close()
        save_reel(ctl, start, inputs, decisions, status)
    return False


def measure_reel(inp, scr, stop, trial, observe=None):
    """Alterna comandos de durações variadas. Retorna True se o reel terminou."""
    phase(tr("Medindo a física da barra"))
    log(tr("Precisão máxima • acompanhando a velocidade do peixe e da barra."))
    ctl = PrecisionController()
    ctl.model = fisica.selected(CFG)
    ctl.screen = scr.w
    read = reel_reader(ctl)
    decisions = trial["decisions"] = []
    trial["control_model"] = ctl.model
    tracking = trial["tracking"] = dict(frames=0, inside=0, intervals=[])
    following = False
    motion_start = None
    start = last_seen = time.monotonic()
    frames, inputs = trial["frames"], trial["inputs"]
    durations = (.06, .06, .12, .12, .20, .20, .09, .09, .16, .16, .25, .25)
    step = 0
    switch = 0.
    right = False
    stable = 0

    def send(down):
        if not inputs or inputs[-1][1] != down:
            inp.hold(down)
            inputs.append([time.monotonic() - start, down])

    try:
        while not stop.is_set():
            before = time.monotonic()
            image = scr.grab_region(capture_region())
            stamp = (before + time.monotonic()) / 2 - start
            d = read(image, stamp)
            if observe:
                observe("reel", image, d)
            now = time.monotonic()
            if (stop.is_set() or now - start >= min(9., CFG["reel_timeout"])
                    or (motion_start is not None and stamp - motion_start >= 6.)):
                return False
            if d is None or d["fish_x"] is None:
                send(False)
                decisions.append(dict(t=stamp, reason="lost", down=False))
                following = False
                stable = 0
                if now - last_seen >= max(.45, CFG["reel_end_grace"]):
                    return True
            else:
                stable += 1
                last_seen = now
                width = d["bar_r"] - d["bar_l"] + 1
                center = d["bar_c"]
                frames.append([stamp, center, width, d["fish_x"]])
                # Uma batida na borda altera a velocidade sem relação com o clique.
                span = image.shape[1]
                margin = min(d["bar_l"], span - 1 - d["bar_r"])
                if margin < .045 * span or stable < 3 or d.get("source") == "partial":
                    trial["excluded"].append(len(frames)-1)
                # Intercale rastreamento real e pulsos de duração conhecida.
                # Reinicie a estimativa após cada bloco de estímulos.
                # A abertura pode manter a barra imóvel por vários segundos.
                # Envie pulsos desde o início, mas conte apenas a parte ativa.
                if motion_start is None and stable >= 3 and abs(center - frames[0][1]) >= 3:
                    motion_start = trial["motion_start"] = stamp
                elapsed = stamp - motion_start if motion_start is not None else 0.
                follow = motion_start is not None and (elapsed % 2 < .65 or elapsed >= 5.4)
                if follow and stable >= 3:
                    if not following:
                        ctl.last = None
                        ctl.samples.clear()
                        tracking["intervals"].append([stamp, stamp])
                    tracking["intervals"][-1][1] = stamp
                    tracking["frames"] += 1
                    tracking["inside"] += int(d["bar_l"] <= d["fish_x"] <= d["bar_r"])
                    send(ctl.step(center, d["fish_x"], width, now))
                    decisions.append(ctl.decision(stamp, d["fish_x"]))
                elif stable >= 3:
                    inward = center < span / 2
                    if margin < .09 * span and right != inward:
                        right = inward
                        switch = now + .1
                    elif now >= switch and margin >= .09 * span:
                        right = inward if step % 2 == 0 else not right
                        switch = now + durations[step % len(durations)]
                        step += 1
                    send(right == CFG["hold_moves_right"])
                    decisions.append(dict(t=stamp, reason="probe", down=inputs[-1][1]))
                else:
                    decisions.append(dict(t=stamp, reason="acquire", down=inputs[-1][1] if inputs else False))
                decisions[-1]["source"] = d.get("source", "detector")
                following = follow and stable >= 3
            stop.wait(CFG["loop_sleep"])
    finally:
        send(False)
    return False


def calibrate_physics(stop, navigate, target, label):
    """Sessão limitada, com diagnóstico mesmo se o reel não for detectado."""
    record = dict(version=3, rod=CFG["rod"], label=label, target=target,
                  stage="screen", status="started", precision=True,
                  region=capture_region(), hold_right=CFG["hold_moves_right"],
                  trials=[], attempts=[], reference=CFG["physics"], model=None)
    path = fisica.archive(SETTINGS, record)
    log(tr("Registro da calibração em {}").format(path))
    shots = []
    started = time.monotonic()
    inp = None
    try:
        scr = Screen()
        record["screen"] = [scr.w, scr.h]
        record["stage"] = "input"
        inp = Input()
        for attempt in range(3):
            if stop.is_set():
                break
            phase(tr("Calibrando física • tentativa {}/3").format(attempt+1))
            info = dict(attempt=attempt+1)
            record["attempts"].append(info)
            last = {}

            def observe(stage, image, d):
                # Copiar só o recorte já lido. A compressão espera o fim dos cliques.
                if image is None or stop.is_set():
                    return
                elapsed = time.monotonic() - started
                interval = 2. if stage == "shake" else .4
                if elapsed - last.get(stage, -10.) < interval or len(shots) >= 60:
                    return
                last[stage] = elapsed
                meta = dict(attempt=attempt+1, stage=stage, time=elapsed, detection=d)
                shots.append((meta, image.copy()))

            record["stage"] = "check"
            image = scr.grab_region(capture_region())
            active = detect(image, tracking=True)
            observe("check", image, active)
            if stop.is_set():
                break
            ready = active is not None and active["fish_x"] is not None
            if not ready:
                record["stage"] = "cast"
                if stop.is_set():
                    break
                result = cast(inp, scr, stop)
                if not result or stop.is_set():
                    break
                info["cast"] = ("confirmed" if result is True else
                                "no_rise" if result is CAST_NO_RISE else "uncertain")
                record["stage"] = "shake"
                ready = shake(inp, scr, stop, result is not True, observe=observe)
            info["reel"] = ready
            if stop.is_set():
                break
            if ready:
                record["stage"] = "reel"
                trial = dict(frames=[], inputs=[], excluded=[], attempt=attempt+1)
                record["trials"].append(trial)
                ended = measure_reel(inp, scr, stop, trial, observe)
                if stop.is_set():
                    break
                record["stage"] = "fit"
                record["model"] = fisica.fit(record["trials"], scr.w, CFG["hold_moves_right"])
                if record["model"] or not ended:
                    break
            if attempt == 2 or stop.wait(max(.75, CFG["after_catch_wait"])):
                break
        record["status"] = ("valid" if record["model"] else
                            "insufficient" if record["trials"] else "no_reel")
    except Exception as exc:
        record.update(status="error", error=str(exc))
        raise
    finally:
        try:
            if inp is not None:
                inp.close()
        finally:
            record["cancelled"] = stop.is_set()
            if stop.is_set():
                record["status"] = "cancelled"
            fisica.finish_archive(path, record, shots)
            log(tr("Medições salvas em {}").format(path))
    if not stop.is_set():
        if record["model"]:
            report("physics", (target, record["model"]))
        elif not record["trials"]:
            log(tr("A barra de pesca não apareceu. Confira o jogo e os recortes salvos."))
        else:
            log(tr("Dados insuficientes ou inconsistentes. Física anterior mantida."))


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
    schedule = hotbar.Schedule(hotbar.selected(CFG), time.monotonic())
    scr = None
    inp = None
    fails = 0
    completed = 0
    history = lancamento.ReelHistory()
    misses = 0
    limit = None if CFG["infinite"] else CFG["cycle_limit"]
    try:
        if stop.is_set():
            return
        check_items = schedule.config["immediate"]
        frozen_reel = False
        while not stop.is_set():
            retry_started = None
            shake_elapsed = None
            try:
                if inp is None:
                    inp = session_input()
                    if stop.is_set():
                        return
                inp.hold(False)
                if scr is None:
                    scr = Screen()
                    log(f"KWin • {scr.w} × {scr.h}")
                if check_items:
                    check_items = False
                    use_items(inp, stop, schedule)
                    if stop.is_set():
                        return
                # Após uma falha, confira se a pesca apareceu tarde ou ainda
                # está em curso antes de enviar outro clique de lançamento.
                active = None
                if fails:
                    active = detect(scr.grab_region(capture_region()), tracking=CFG["precision"])
                    if stop.is_set():
                        return
                resumed = confirm_reel(scr, stop, active, tracking=CFG["precision"], history=history)
                if stop.is_set():
                    return
                if resumed and frozen_reel:
                    # Não retome indefinidamente a mesma imagem congelada.
                    if stop.wait(.12):
                        return
                    check = detect(scr.grab_region(capture_region()), tracking=CFG["precision"])
                    resumed = bool(check and check["fish_x"] is not None and any(
                        abs(check[k]-active[k]) >= 2 for k in ("bar_l", "bar_r", "fish_x")))
                    if stop.is_set():
                        return
                if resumed:
                    log(tr("Minigame encontrado. Retomando sem lançar."))
                    ready = True
                else:
                    hold = history.retry_hold(CFG, misses)
                    result = cast(inp, scr, stop, hold)
                    if not result or stop.is_set():
                        return
                    # A animação pode esconder a subida mesmo com a vara lançada.
                    # Aproveite a espera da primeira repetição para enviar Enter.
                    quick = result is CAST_NO_RISE and completed > 0 and not fails
                    if quick:
                        retry_started = time.monotonic()
                    budget = None
                    if limit is None and CFG["shake_mode"] == "until_reel":
                        budget = history.budget(CFG["cast_mode"], fails)
                    shake_start = time.monotonic()
                    ready = shake(inp, scr, stop, result in (CAST_NO_RISE, CAST_UNCONFIRMED),
                                  quick=quick, budget=budget, history=history)
                    if ready:
                        shake_elapsed = time.monotonic() - shake_start
                        retry_started = None
                if stop.is_set():
                    return
                misses = 0 if ready else misses + 1
                finished = ready and reel(inp, scr, stop)
                frozen_reel = finished is None
            except (CaptureError, OSError) as exc:
                # Nunca repetir cliques da hotbar em caso de erro de captura.
                if inp is not None:
                    try:
                        inp.hold(False)
                    except OSError as release_error:
                        log(str(release_error))
                if isinstance(exc, OSError) and inp is not None:
                    try:
                        inp.close()
                    except OSError:
                        pass
                    inp = None
                if scr is not None:
                    scr.close()
                    scr = None
                log(tr("Falha na captura: {}").format(exc) if isinstance(exc, CaptureError) else str(exc))
                finished = False
            if stop.is_set():
                return
            if not finished:
                fails += 1
                if limit is not None and fails >= CFG["max_fails"]:
                    log(tr("Limite de falhas. Confira a área e a navegação do Roblox."))
                    return
                count = (fails-1) % CFG["max_fails"] + 1
                phase(tr("Recuperando pesca • falha {}/{}").format(count, CFG["max_fails"]))
                if count == CFG["max_fails"] and scr is not None:
                    scr.close()
                    scr = None
                delay = min(.15 * fails, .75) if limit is None else min(.45 * fails, 2.)
                if retry_started is not None:
                    delay = max(0., delay - (time.monotonic() - retry_started))
                if stop.wait(delay):
                    return
                continue
            if shake_elapsed is not None:
                history.shakes.append(shake_elapsed)
            fails = 0
            phase(tr("Fim do ciclo"))
            completed += 1
            report("cycle", 1)
            if limit is not None and completed >= limit:
                log(tr("Limite de ciclos atingido • {}/{}").format(completed, limit))
                return
            if stop.wait(CFG["after_catch_wait"]):
                return
            # Processe a hotbar dentro da proteção de erros do próximo ciclo.
            check_items = True
    finally:
        if scr is not None:
            scr.close()
        if inp is not None:
            try:
                inp.close()
            finally:
                prepare_input()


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

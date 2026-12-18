"""Controle do reel com relógio e movimento simulados, sem dispositivos."""
from copy import deepcopy
from random import Random
from statistics import mean
import unittest
from unittest.mock import patch

import fisch as f


class Controle(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(f, "CFG", deepcopy(f.DEFAULTS)))

    def test_frenagem_quando_peixe_para_apos_450ms(self):
        for controller in (f.Controller, f.PrecisionController):
            with self.subTest(controller=controller):
                ctl = controller()
                ctl.model = dict(screen=1920, right=700, left=700, delay=.05, drag=0)
                ctl.screen = 1920
                bar, speed = 400., 0.
                pending = [False]*5
                errors = []
                for i in range(300):
                    fish = 400 + min(90, i*2)
                    pending.append(ctl.step(round(bar), fish, 80, i*.01))
                    errors.append(bar-fish)
                    dx, speed = f.fisica.advance(ctl.model, speed, pending.pop(0), .01)
                    bar += dx
                self.assertLess(max(errors), 28)
                self.assertLess(max(errors[150:])-min(errors[150:]), 8)

    def test_pulsos_curtos_equilibrados_no_centro(self):
        for controller in (f.Controller, f.PrecisionController):
            for width in (24, 240):
                with self.subTest(controller=controller, width=width):
                    ctl = controller()
                    states = [ctl.step(400, 400, width, i * .005) for i in range(200)]
                    changes = [i for i in range(1, len(states)) if states[i] != states[i-1]]
                    self.assertAlmostEqual(mean(states), .5, delta=.05)
                    self.assertGreater(len(changes), 20)
                    self.assertLess(len(changes), 80)

    def test_arrancada_interrompe_pulso_nos_dois_sentidos(self):
        for controller in (f.Controller, f.PrecisionController):
            for right in (True, False):
                f.CFG["hold_moves_right"] = right
                for width in (24, 240):
                    ctl = controller()
                    for i in range(21):
                        held = ctl.step(400, 400, width, i * .005)
                    # Inverta o sentido no meio do pulso e mantenha a correção.
                    jump = -70 if held == right else 70
                    for i in range(10):
                        self.assertEqual(ctl.step(400, 400+jump, width, .102+i*.01), not held)
                    self.assertEqual(ctl.step(400, 400-jump, width, .204), held)

    def test_oscilacao_com_inercia_e_atraso_de_um_quadro(self):
        # Modelo sintético, com leituras arredondadas e intervalos irregulares.
        for controller in (f.Controller, f.PrecisionController):
            for width in (24, 240):
                with self.subTest(controller=controller, width=width):
                    ctl = controller()
                    rng = Random(1)
                    x = v = now = previous = 0.
                    errors = []
                    while now < 6:
                        held = ctl.step(previous, 0, width, now)
                        previous = round(x)
                        if now > 1:
                            errors.append(abs(x))
                        dt = (1 + rng.uniform(-.15, .15)) / 60
                        dv = ((5200 if held else -5200) - 3*v) * dt
                        x += (v + dv/2) * dt
                        v += dv
                        now += dt
                    self.assertLess(mean(errors), 4)
                    self.assertLess(mean(e > width/2 for e in errors), .05)

    def test_borda_oculta_nao_dispara_frenagem(self):
        tracker = f.fisica.BarTracker()
        for i in range(6):
            tracker.update(i*.01, 380+i*2, 232, 302)
        # Desaparecem 40 px na esquerda quando o peixe cruza a seta.
        for i in range(6, 10):
            center, width = tracker.update(i*.01, 400+i*2, 192, 302)
            self.assertAlmostEqual(center, 380+i*2, delta=1)
            self.assertEqual(width, 232)
        self.assertEqual(tracker.update(.1, 400, 232, 302), (400, 232))
        # Encolhimento simétrico e interrupção da captura são legítimos.
        self.assertEqual(tracker.update(.11, 402, 192, 302), (402, 192))
        self.assertEqual(tracker.update(.4, 420, 156, 330), (420, 156))

    def test_frenagem_com_atraso_e_comandos_pendentes(self):
        for controller in (f.Controller, f.PrecisionController):
            ctl = controller()
            ctl.screen = 1920
            ctl.model = dict(screen=1920, right=900, left=900, delay=.06, drag=0)
            # Já se aproxima a 300 px/s e ainda há força para a direita em trânsito.
            for i in range(10):
                ctl.step(3*i, 200, 232, i*.01)
            self.assertFalse(ctl.step(30, 100, 232, .1))

    def test_freia_em_pulsos_com_peixe_em_movimento(self):
        for controller in (f.Controller, f.PrecisionController):
            for sign in (-1, 1):
                ctl = controller()
                states = []
                for i in range(31):
                    # Peixe a 140 px/s, barra a 220 px/s, aproximando-se.
                    t = i*.005
                    states.append(ctl.step(400+sign*220*t, 400+sign*(17+140*t), 160, t))
                self.assertTrue(ctl.pulsing)
                self.assertEqual(ctl.reason, "brake_pwm")
                self.assertEqual(set(states[-16:]), {True, False})
                self.assertLess(ctl.demand*sign, 0)

    def test_virada_rapida_supera_direcao_anterior(self):
        for controller in (f.Controller, f.PrecisionController):
            for sign in (-1, 1):
                with self.subTest(controller=controller, sign=sign):
                    ctl = controller()
                    ctl.screen = 1920
                    ctl.model = dict(screen=1920, right=700, left=700, delay=.055, drag=0)
                    for i in range(11):
                        ctl.step(400, 400+sign*(i-10)*3, 60, i*.008)
                    ctl.step(400, 400-sign*2, 60, .088)
                    held = ctl.step(400, 400-sign*4, 60, .096)
                    self.assertEqual(held, sign < 0)
                    self.assertLess(ctl.fish_v*sign, 0)

    def test_tremor_de_um_pixel_nao_dispara_arrancada(self):
        for controller in (f.Controller, f.PrecisionController):
            ctl = controller()
            for i in range(20):
                ctl.step(400, 400+i%2, 80, i*.008)
            self.assertLess(abs(ctl.fish_v), 80)

    def test_viradas_com_inercia_e_atraso_de_50ms(self):
        # Barra de 60 px, capturas a 100 Hz e mudanças de direção a cada 400 ms.
        for controller in (f.Controller, f.PrecisionController):
            for sign in (-1, 1):
                with self.subTest(controller=controller, sign=sign):
                    ctl = controller()
                    ctl.model = dict(screen=1920, right=650, left=650, delay=.05, drag=0)
                    ctl.screen = 1920
                    bar = fish = 400.
                    speed = 0.
                    pending = [False]*5
                    errors = []
                    for i in range(600):
                        direction = (0, 1, -1, 0, -1, 1)[(i//40) % 6]
                        fish += sign * 125 * .01 * direction
                        pending.append(ctl.step(round(bar), round(fish), 60, i*.01))
                        errors.append(abs(bar-fish))
                        dx, speed = f.fisica.advance(ctl.model, speed, pending.pop(0), .01)
                        bar += dx
                    self.assertLess(mean(errors), 27)
                    self.assertLess(mean(error > 30 for error in errors), .40)

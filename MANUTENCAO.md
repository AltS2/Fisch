# Fisch — guia de manutenção

Macro local de pesca para Roblox no Linux com KDE Plasma e Wayland. O programa lê imagens do jogo, estima onde estão a barra e o peixe e envia comandos de teclado e mouse. A interface PyQt6 reúne controles, perfis de varas e itens, calibragem, registro de eventos e métricas. Este guia acompanha a versão independente desta pasta. A integração no WayClick tem seu próprio código.

## Onde começar

Para iniciar, use `/usr/bin/python3 fisch.py` na pasta do projeto. O bloco `__main__` carrega os ajustes e chama `hud.launch`. Importar `fisch` em um teste deixa os padrões em memória até que o teste carregue ou substitua a configuração.

| Quero investigar | Onde procurar |
| --- | --- |
| Iniciar, pausar, atalhos, mensagens e tempo ativo | `hud.py` → `Window.toggle`, `worker`, `poll`, `process_messages`, `refresh_stats` |
| Ordem das etapas, repetições e limite por sessão | `fisch.py` → `session`, `cast`, `shake`, `reel`, `use_items` |
| Lançamento Perfect com distância ou ângulo diferentes | `lancamento.py` → `locate`, `track`, `fill`, `Peak` e o momento da soltura em `fisch.cast` |
| Barra horizontal e marcador | `fisch.py` → `capture_region`, `detect` e variantes. Para contornos e reflexos, veja `skins.py` |
| Barra detectada corretamente, mas movimento atrasado ou oscilando | `fisch.py` → `reel`, `Controller.step` e `PrecisionController.step` |
| Criar, editar e testar varas | `hud.py` → `PresetEditor`, `SkinPreview`, `validate_presets` e métodos de `Window` |
| Itens, intervalos e limites | `hud.HotbarDialog` edita, `hotbar.Schedule` agenda e `fisch.use_items` envia os comandos |
| Aparência, idioma e ajuda (?) | `hud.py` → `apply_theme`, `GROUPS`, `Settings`. Traduções em `idioma.py` e dicas bilíngues em `ajuda.TIPS` |

## Como uma sessão funciona

1. A janela inicia uma tarefa em segundo plano. O motor envia eventos por `report`. A interface consome a fila na tarefa principal. Preserve essa separação ao adicionar mensagens ou métricas.
2. `session` cria a agenda, a captura e os dispositivos virtuais. Pode usar itens imediatamente e enviar a tecla de navegação. `cast` segura o clique e decide quando soltar. A barra vertical do lançamento e a faixa horizontal da pesca têm calibrações independentes.
3. `shake` envia Enter enquanto procura o minigame. `reel` acompanha o marcador e controla o clique. As duas fases precisam observar a mesma área. Uma perda breve de imagem pode acontecer durante a pesca.
4. Após um recolhimento considerado concluído, o motor registra um ciclo, verifica o limite, espera `after_catch_wait`, atende os itens vencidos e volta ao lançamento. O contador representa ciclos inferidos pela imagem. O programa não lê a recompensa do jogo.
5. Se o lançamento foi ignorado, investigue `CAST_NO_RISE` e `CAST_UNCONFIRMED`. Na recuperação, o motor procura um minigame tardio antes de lançar de novo. Há espera interrompível e limite de falhas consecutivas em `max_fails`. Preserve a liberação do clique em erros e no encerramento.

O limite de ciclos recomeça a cada sessão. A HUD acumula os ciclos e o tempo ativo entre pausas até o usuário zerar as métricas. A média usa ciclos × 60 / segundos ativos. O relógio usa tempo monotônico.

**Foco e segurança.** `Window.poll` solicita pausa ao voltar à janela do próprio macro. Isso não garante que o Roblox esteja em foco. `Screen` usa a interface D-Bus ScreenShot2 do KWin. `Input` usa evdev e UInput para gerar eventos reais. Verifique captura, detecção e envio de comandos separadamente ao investigar atrasos.

## Como diagnosticar uma nova skin

A entrada de `detect` é um recorte NumPy RGB de altura × largura × 3. As regiões são frações da tela na ordem x, y, largura, altura. As posições devolvidas são pixels relativos ao recorte. O resultado pode ser `None`, ou um dicionário com extremos inclusivos `bar_l` e `bar_r`, centro `bar_c` e marcador `fish_x`. O marcador pode estar ausente mesmo quando há barra.

- **Normal** procura a faixa branca e o marcador. **Merlin** aceita a mudança de branco para rosa e mede a largura atual.
- **Geral** tenta Merlin, depois a geometria em `skins.detect` e por último Normal. A primeira leitura aceita vence. Se houver uma leitura incorreta, identifique qual etapa a devolveu.
- **Personalizado** usa o perfil selecionado em `presets`. Com `shapes` ativo tenta a geometria antes das cores. Perfis antigos sem essa chave continuam usando cores. `rgb`, `end` e `tol` descrevem a faixa. `fish_rgb` e `fish_tol` permitem ajustar o marcador separadamente. O motor não percorre todos os perfis salvos.

Em `skins.py`, `_metallic` procura reflexos quando a base se mistura ao fundo. `_rails` e `_boxes` procuram bordas horizontais alinhadas. `_marker` procura traços verticais que ultrapassam a faixa. Teste também com o peixe fora da barra, nas pontas, com a barra estreita e sem marcador. Uma imagem com ambos centralizados pode esconder um erro de rastreamento.

Use **Testar imagem** no editor de presets para conferir um recorte. Para uma captura de tela inteira, confira `capture_region` e `preset_region`. A área padrão do Geral e dos perfis com contornos ganha espaço inferior para tela cheia. Uma área personalizada tem prioridade. Antes de alterar o controle de movimento, compare as coordenadas detectadas com as reais em vários quadros.

## Ajustes e dados locais

`fisch.CFG` mantém o estado ativo. `DEFAULTS` é uma cópia superficial feita na inicialização. Use `deepcopy` em testes que alteram dicionários aninhados. `hud.load_settings` lê `ajustes.json` ao lado do programa e completa chaves principais ausentes com os padrões. `hud.save_settings` valida antes de gravar. `fisch.write_settings` usa um arquivo temporário. Evite publicar configurações, contadores ou capturas pessoais.

Ao adicionar uma opção, confira o padrão, a validação, o controle na HUD, os textos nos dois idiomas, a dica e a leitura de ajustes antigos. Teste salvar e reabrir com dados temporários.

Na hotbar, `hotbar.selected` aponta para a lista manual ou para o perfil ativo. O campo `rod` dentro da lista é a tecla da vara. Na raiz de `CFG`, `rod` identifica o modo de detecção. O slot da vara fica reservado. Intervalos usam segundos, `equip_ms` e `use_ms` usam milissegundos e limite zero significa uso ilimitado. A agenda é recriada por sessão. Os usos são persistidos após o clique enviado, sem confirmação do inventário. O motor atende cada slot vencido uma vez por rodada e reequipa a vara ao final.

## Verificação local

Na pasta do projeto, execute a suíte sem abrir o jogo ou iniciar o macro.

```sh
QT_QPA_PLATFORM=offscreen /usr/bin/python3 -B -m unittest discover -s tests -v
```

- `tests/test_recuperacao.py` cobre lançamentos ignorados, minigame tardio, falhas de captura e pausa.
- `tests/test_metricas.py` cobre tempo ativo, média e reinício dos contadores.
- `tests/test_skins.py` cobre cenários sintéticos, contornos, cores e perfis.

Para diagnóstico opcional, `python3 fisch.py test /caminho/tela.png` usa o perfil salvo, recorta a tela inteira e sobrescreve `~/fisch_debug.png`. `watch` observa a tela ao vivo e informa o tempo de captura. `probe` inspeciona cores. `shot` e `burst` gravam capturas pessoais. `keytest` envia cinco Enters reais ao aplicativo em foco.

Ao comparar desempenho, use os mesmos quadros, recortes e modos. Meça captura e detecção separadamente. Registre também erros de posição e falsos positivos. Testes estáticos não comprovam o tempo de reação no jogo.

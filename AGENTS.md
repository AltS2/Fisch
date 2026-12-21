# Fisch — instruções para continuar o desenvolvimento

## Antes da primeira alteração

Leia o [README](README.md) e o [guia de manutenção](MANUTENCAO.md) antes de editar. Esta árvore é a distribuição Linux. O arquivo `ajustes.json` versionado contém apenas padrões públicos.

Confira a versão em `atualizacao.VERSION`, o estado dos arquivos e a diferença para a última release. Preserve alterações locais. Uma versão instalada pode conter correções ainda sem tag. Registre qual comportamento vai reproduzir e qual resultado espera medir.

- Preserve `ajustes.json`, perfis, cores, regiões, atalhos, contadores, agendas, calibrações e auditorias. Nos testes que salvam dados, redirecione `fisch.SETTINGS` para um diretório temporário. Use uma cópia isolada para testar o atualizador.
- F7, F8, o motor e `keytest` podem enviar comandos reais à janela em foco. Use imagens fornecidas, relógios simulados e dispositivos falsos. Só interaja com o jogo se houver autorização explícita. Em Wine, isole o prefixo e o display e desative Wayland no processo de teste.
- Não distribua capturas privadas, dados de usuário, tokens ou arquivos de teste locais. Só publique quando solicitado. Não substitua a configuração pública por uma cópia de uma instalação pessoal.

## Localize o problema

| Sintoma | Ponto de entrada | Teste ou evidência |
| --- | --- | --- |
| F8 perdido, pausa ou sessão duplicada | `hud.Window.toggle`, `poll`, `process_messages`, entrada da plataforma | `test_metricas.py`, `test_recuperacao.py` |
| Lançamento falha ou relançamento demora | `fisch.session`, `cast`, `lancamento.Peak`, `ReelHistory.budget`, `retry_hold` | Conte tentativas, meça o tempo até o próximo lançamento e confira o modo limitado |
| Enter após o Shake ou Reel que não termina | `shake`, `confirm_reel`, `reel`, `lancamento.hud_signals`, `PhaseHUD` | Simule dois sinais do HUD, um sinal, um flash e uma barra falsa persistente |
| Marcador falso, corte ou mudança RGB | `fisch.detect`, `reel_reader`, `skins.Tracker.read`, `_strokes`, `Silhouette`, `Landmark` | `test_geometria.py`, `test_skins.py`, `--interference` e `--extreme` |
| Posição correta com atraso, oscilação ou queda à esquerda | `fisica.Predictive.step`, `choose`, `plan`, `probe`, `HoldRecovery`, `fisch.reel` | `test_preditivo.py`, `test_controle.py`, `--zigzag`, `--boss`, `--extremo` |
| F7 ou perfil usa física incorreta | `fisica.selected`, `fit`, `measure_reel`, `calibrate_physics`, `hud.PresetEditor` | `test_fisica.py`, comparação do perfil e do modelo global |
| Itens, métricas, preferências e traduções | `hotbar.Schedule`, `use_items`, `hud.py`, `idioma.py`, `ajuda.py` | `test_metricas.py`, `test_recuperacao.py`, prévia nos dois idiomas |
| Atualização ou reinício | `atualizacao.py`, botões em `hud.Settings` | `test_atualizacao.py` e atualização de uma cópia anterior |

## Contratos a preservar

1. **Captura.** As regiões usam frações da tela ou da área cliente. Os detectores recebem recortes RGB e devolvem posições horizontais em pixels do recorte. A largura é `bar_r - bar_l + 1`. Registre tempos em segundos no relógio monotônico. Preserve a idade do quadro e aplique o atraso de entrada uma vez.
2. **Fases.** Cast → Shake → Reel → fim → itens e novo lançamento. É possível entrar direto no Reel. A hotbar visual e os textos de nível e dinheiro são pistas de fase. A agenda de itens é independente. Um ciclo concluído não comprova que houve recompensa.
3. **Visão.** Crie o rastreador por Reel. O centro desempata marcadores na abertura. Em movimento, considere também o efeito rival. Teste um salto verdadeiro com rastro, sobreposição, mudança de paleta e desaparecimento total. Evite aprender o efeito durante a fusão das linhas. O ícone superior sozinho não inicia uma pesca.
4. **Perfis.** Respeite `shapes`, `reel_region`, `fish_rgb`, `fish_tol` e `own_physics`. Perfis estritos devem continuar estritos. Precisão, física calibrada e MPC têm controles próprios. Mantenha os controladores anteriores disponíveis e exclua reconstruções parciais das medições físicas.
5. **Sessão.** Preserve pausa, fechamento, liberação de botão e teclas em falhas e o limite de ciclos. Separe a tarefa do motor da thread da interface. Mantenha o histórico de adaptação do controle restrito à pesca atual.

## Validar a mudança

No Linux, execute na raiz do projeto com as dependências do README.

```bash
QT_QPA_PLATFORM=offscreen /usr/bin/python3 -B -m unittest discover -s tests -v
/usr/bin/python3 -B simulador_visual.py --interference
/usr/bin/python3 -B simulador_visual.py --extreme
/usr/bin/python3 -B simulador.py --extremo
```

Use a mesma sequência e semente antes e depois. Registre perdas, erros acima de 5 px no peixe e na barra, mediana e p95 em milissegundos. Compare também erro médio do controle, ultrapassagem e tempo fora da barra. Um detector preciso ainda pode receber imagens atrasadas ou enfrentar uma vara lenta. Para alterações visuais, repita com `--rod general`, `normal`, `merlin` e `custom:A`. Verifique separadamente o perfil estrito. Inclua uma regressão automatizada reproduzível sem imagens pessoais.

## Sincronização e distribuição

A branch `main` contém o Linux. A fonte do Windows fica em `Fisch-Windows-fonte.zip` na release correspondente. Compare os módulos compartilhados e os testes antes de copiar. Mescle separadamente `fisch.py`, `hud.py`, os adaptadores de entrada e captura, os padrões e os guias de cada plataforma. Confira o diff nos dois sentidos. Os arquivos de código-fonte automáticos do GitHub refletem a branch.

Ao publicar, alinhe `VERSION` nos dois motores com a tag numérica prefixada por `v`. Mantenha os nomes e diretórios dos pacotes indicados no README. O atualizador por fonte instala apenas `FILES`. Para introduzir outro módulo, planeje compatibilidade com a lista da versão instalada. Compile o executável da mesma fonte enviada, gere os SHA-256, confira os arquivos do rascunho e valide a atualização e o reinício com dados de teste após publicar. Documente a diferença entre simulação, Wine e Windows nativo.

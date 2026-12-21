# Fisch — guia de manutenção

Macro local de pesca para Roblox no Linux com KDE Plasma e Wayland. O programa lê imagens do jogo, estima onde estão a barra e o peixe e envia comandos de teclado e mouse. A interface PyQt6 reúne controles, perfis de varas e itens, calibragem, registro de eventos e métricas. Este guia acompanha a versão independente desta pasta. A integração no WayClick tem seu próprio código.

## Roteiro de diagnóstico

Leia primeiro [AGENTS.md](AGENTS.md) para localizar módulos e testes. Compare o mesmo conjunto de quadros e a mesma física antes e depois da alteração.

| Se o sintoma for… | Verifique primeiro | Como separar as causas |
| --- | --- | --- |
| O macro continua clicando após o fim | `lancamento.PhaseHUD.update`, `ReelCapture.poll`, decisão `hud_returned` | Confira se a hotbar e os textos voltaram. Depois separe a tolerância de fim, `after_catch_wait`, itens vencidos e tentativas de lançamento. |
| O alvo salta para uma decoração | `skins._strokes`, `_nearest_tip`, `Tracker.read`, `Silhouette.learn` | Compare o marcador com o traço rival antes, durante e depois do cruzamento. Uma captura única não testa a continuidade. |
| A barra encolhe e o motor persegue a ponta errada | `bar_l`, `bar_r`, `fish_x`, `source`, `raw_width` | Compare as extremidades separadamente. Uma ponta encoberta ou um corte assimétrico pode alterar o centro sem acelerar a barra. |
| A leitura está certa, mas o clique atrasa | `capture_wait`, `frame_age`, `detection`, `processing` | Compare percentis com o mesmo recorte. Verifique descartes em `capture.stale` e a tarefa em `capture.auxiliary`. |
| O comando chega e a barra responde pouco | `inputs`, `bar_v`, `fish_v`, `mobility`, `predicted_error` | Confira empurrões, resposta à pressão sustentada e a física selecionada. Investigue `HoldRecovery` se o comando não produziu movimento. |

### Como reproduzir sem jogar

O simulador visual usa imagens geradas com posições conhecidas. O simulador físico recebe coordenadas. Os testes de recuperação exercitam a sessão com relógio e dispositivos simulados. Compare as três camadas separadamente.

| Comando após o interpretador Python | Caso exercitado |
| --- | --- |
| `-B simulador_visual.py --seed 19` e `--seed 271` | Paletas, larguras e controle em malha fechada |
| `-B simulador_visual.py --rgb` e `--boss`, separadamente | Degradês, pouco contraste, mudanças de tamanho, recortes e golpes |
| `-B simulador_visual.py --extreme` | Transparência, inclinação, cantos arredondados, símbolo e oclusão |
| `-B simulador_visual.py --interference` | Abertura central, cor antiga, cortes, linhas concorrentes e viradas |
| `-B simulador.py --rapido`, `--zigzag`, `--boss` e `--extremo`, separadamente | Imprecisão, ultrapassagem, inversões, empurrões, quedas de FPS e lentidão |
| `-B simulador.py --auditoria` | Reprodução das posições gravadas quando houver histórico local |

Em `--interference`, examine `lost`, `wrong_fish` e `wrong_bar` separadamente. Um quadro perdido não entra na contagem de leituras erradas. A mesma imagem pode ter erro nos dois centros. Nas simulações físicas, `outside_pct` mede o tempo fora da barra. Ele não é a porcentagem de peixes perdidos no Roblox.

## Atualizações pelo GitHub

A distribuição inclui `Fisch.exe`, `Fisch-Windows-11-x64.zip`, `Fisch-Windows-fonte.zip`, `Fisch-Linux-KDE-Wayland.zip` e `SHA256SUMS.txt`. O executável baixa o novo EXE. A instalação por fonte usa o ZIP da plataforma. Os guias e os testes vêm nos pacotes completos. Atualizações automáticas por fonte substituem apenas os arquivos de `atualizacao.FILES`.

Na janela de ajustes, clique em **Verificar atualização** (*Check update*). Se houver um release estável mais recente do AltS2/Fisch, clique em **Atualizar** (*Update*). O Fisch baixa o pacote para uma pasta temporária ao lado do programa e verifica o tamanho e o SHA-256 informado pela API do GitHub. **Reiniciar agora** (*Restart now*) conclui a substituição e reabre a HUD. Você pode fechar os ajustes e voltar durante a mesma sessão. Sair do programa sem pedir o reinício descarta a atualização preparada. Salve alterações de configuração antes de atualizar.

A verificação só ocorre a pedido. A instalação exige permissão de gravação na pasta do Fisch e preserva `ajustes.json`, perfis, calibrações e auditorias. O SHA-256 detecta um arquivo diferente do indicado pelo GitHub. Não é uma assinatura digital.

Para publicar uma nova versão, ajuste `VERSION` em `atualizacao.py` nas duas plataformas e use a mesma tag numérica com prefixo v, por exemplo `v2026.12.17.2`. Mantenha os nomes `Fisch.exe`, `Fisch-Windows-fonte.zip` (arquivos na raiz) e `Fisch-Linux-KDE-Wayland.zip` (pasta `Fisch-Linux/`). Os ZIPs devem incluir os módulos de `FILES`, inclusive `atualizacao.py`. Atualize essa lista antes de introduzir dependências novas em outro release. O programa só oferece versões posteriores à instalada.

## Onde começar

O atalho abre `/usr/bin/python3 fisch.py` com o caminho completo do arquivo. O bloco `__main__` carrega os ajustes e chama `hud.launch`. Importar `fisch` em um teste deixa os padrões em memória até que o teste carregue ou substitua a configuração.

| Quero investigar | Onde procurar |
| --- | --- |
| Iniciar, pausar, atalhos, mensagens e tempo ativo | `hud.py` → `Window.toggle`, `worker`, `poll`, `process_messages`, `refresh_stats` |
| Ordem das etapas, repetições e limite por sessão | `fisch.py` → `session`, `cast`, `shake`, `reel`, `use_items` |
| Lançamento Perfect com distância ou ângulo diferentes | `lancamento.py` → `locate`, `track`, `fill`, `Peak` e o momento da soltura em `fisch.cast` |
| Barra horizontal e marcador | `fisch.py` → `capture_region`, `detect` e variantes. Para contornos e reflexos, veja `skins.py` |
| Barra detectada corretamente, mas movimento atrasado ou oscilando | `fisica.Predictive.step`, `fisch.py` → `reel`, `Controller.step`, `PrecisionController.step` e `_PulseControl.drive` |
| Criar, editar e testar varas | `hud.py` → `PresetEditor`, `SkinPreview`, `validate_presets` e métodos de `Window` |
| Itens, intervalos e limites | `hud.HotbarDialog` edita, `hotbar.Schedule` agenda e `fisch.use_items` envia os comandos |
| Aparência, idioma e ajuda (?) | `hud.py` → `apply_theme`, `GROUPS`, `Settings`. Traduções em `idioma.py` e dicas bilíngues em `ajuda.TIPS` |

## Início e recuperação de ciclos

Com o jogo em foco, F8 inicia sem a contagem do botão **Iniciar**. Pressionar F8 durante a pesca pede pausa. Se outro F8 chegar enquanto a sessão anterior ainda libera os comandos, a HUD aguarda a finalização antes de retomar. Um terceiro toque cancela a retomada. F10 encerra. Mantenha o jogo em foco enquanto o macro estiver ativo.

No modo **Infinito**, falhas temporárias de entrada e captura não encerram a sessão. A espera progressiva entre tentativas vai de 150 a 750 ms, descontando o tempo de uma verificação rápida. Ao atingir o limite de falhas, a captura é recriada. Com **limite de ciclos**, o motor ainda pausa ao atingir o limite de falhas. Após 4 s de imobilidade simultânea do marcador e da barra, o motor só retoma o mesmo reel se houver movimento. Antes de relançar após uma falha, ele verifica se o reel apareceu tarde.

No Shake contínuo em modo Infinito, o motor acompanha até quatro pescas concluídas. Em Tempo fixo, começa com até 8 s sem histórico. Depois usa 1,45 vezes a mediana das esperas recentes mais 0,15 s, com mínimo inicial de 1,25 s. Se o Reel não aparecer, confere a tela antes de relançar. A primeira repetição tenta segurar por pelo menos 0,40 s e as seguintes por 0,55 s, sem ultrapassar o limite de segurança ao prolongar o clique. A duração escolhida volta ao normal assim que o Reel é confirmado. Os ajustes do perfil permanecem intactos.

Nos demais modos de lançamento, o prazo inicial continua sendo o dobro da maior espera recente mais 0,5 s, com mínimo de 2,5 s. Em todos os casos o prazo respeita o limite configurado e aumenta nas repetições. A cada três falhas consecutivas o motor volta a permitir o prazo inteiro. Lançamentos incertos mantêm a verificação curta. O modo de quantidade fixa de Enter mantém sua contagem.

Uma faixa muito mais estreita que a barra anterior, deslocada do centro ou distante do peixe, pode ser um resto da animação. O motor filtra essas leituras breves no fim da pesca e procura movimento antes de aceitar uma faixa suspeita como outra pesca.

Ajuste **Pausa extra antes do lançamento (s)** para zero se quiser eliminar a espera adicional entre ciclos. O macro ainda confirma o desaparecimento da barra, libera o clique e usa os itens agendados. Sem confirmação pelo HUD, uma leitura de barra sem marcador usa uma tolerância de pelo menos 0,4 s. Os tempos configurados pelo usuário continuam válidos.

No Linux, a HUD prepara os dispositivos virtuais em segundo plano ao abrir e após uma pausa. Se F8 chegar antes de o compositor reconhecê-los, o motor aguarda a preparação. A desconexão do último teclado ainda pede pausa. A HUD procura o teclado novamente a cada dois segundos enquanto estiver ociosa.

## Como uma sessão funciona

1. A janela inicia uma tarefa em segundo plano. O motor envia eventos por `report`. A interface consome a fila na tarefa principal. Preserve essa separação ao adicionar mensagens ou métricas.
2. `session` cria a agenda, a captura e os dispositivos virtuais. Pode usar itens imediatamente. `cast` segura o clique e decide quando soltar. A barra vertical do lançamento e a faixa horizontal da pesca têm calibrações independentes.
3. `shake` repete Enter no intervalo configurado até confirmar o reel ou atingir o limite do modo escolhido. Ao ver barra e peixe juntos, suspende os Enters por duas novas capturas com pausas de 15 ms. Se a distância entre o peixe e o centro exceder duas larguras da barra, exige seis novas capturas. Se o par sumir ou a barra saltar mais de 15% da região entre imagens, retoma os Enters sem reiniciar a contagem nem o prazo. `reel` acompanha o marcador e controla o clique. As duas fases precisam observar a mesma área. Uma perda breve de imagem pode acontecer durante a pesca.
4. Após um recolhimento considerado concluído, o motor registra um ciclo, verifica o limite, espera `after_catch_wait`, atende os itens vencidos e volta ao lançamento. O contador representa ciclos inferidos pela imagem. O programa não lê a recompensa do jogo.
5. Se o lançamento foi ignorado, investigue `CAST_NO_RISE` e `CAST_UNCONFIRMED`. Um lançamento incerto permite até 2,5 s de shake. Na primeira tentativa sem subida logo após um ciclo, o motor aproveita a espera de recuperação para tentar o shake por até 0,3 s após o atraso inicial. Antes de relançar, confirma se um reel apareceu tarde. Um reel sem nenhuma leitura válida recebe o status `unconfirmed` e não soma um ciclo. Há espera interrompível e limite de falhas consecutivas em `max_fails`. Preserve a liberação do clique em erros e no encerramento.

Em **Ajustes → Shake**, marque **Alternar navegação da interface a cada Shake** para habilitar **Tecla de navegação**. Escolha uma tecla simples que corresponda à do Roblox. O padrão é a barra invertida (`\`). Comece com a navegação do jogo desligada. Desmarcar a opção mantém os Enters e desativa o envio da tecla de navegação. Ajustes antigos preservam a escolha da caixa `nav_key_once`.

O macro verifica a barra antes de abrir a navegação e novamente antes do primeiro Enter. Se o reel já estiver confirmado, o macro pula o Shake. Se a barra aparecer entre essas duas verificações, ele fecha a navegação sem enviar Enter. Sempre que abrir a navegação, o macro envia a mesma tecla ao sair do Shake, inclusive por pausa, erro de captura ou tempo esgotado. Isso também vale durante a calibração de física.

O limite de ciclos recomeça a cada sessão. A HUD acumula os ciclos e o tempo ativo entre pausas até o usuário zerar as métricas. A média usa ciclos × 60 / segundos ativos. O relógio usa tempo monotônico.

**Foco e segurança.** `Window.poll` solicita pausa ao voltar à janela do próprio macro. Isso não garante que o Roblox esteja em foco. `Screen` usa a interface D-Bus ScreenShot2 do KWin. `Input` usa evdev e UInput para gerar eventos reais. Verifique captura, detecção e envio de comandos separadamente ao investigar atrasos.

## Controle durante o reel

### Controle preditivo local

O controle preditivo atende Geral, Merlin, Normal e presets personalizados. Em viradas rápidas sucessivas, ele suspende por instantes a extrapolação da velocidade do peixe. Quando o marcador encobre uma ponta, o rastreamento por forma confere a ponta oposta e o centro previsto. Ele aceita expansão e encolhimento. Com uma referência visual recente, o símbolo superior pode ajudar a localizar temporariamente o marcador. A leitura por cor distingue marcadores de brilho parecido pela proximidade à cor configurada.

Em **Ajustes → Controle**, ative **Precisão máxima**, **Usar física calibrada** e **Controle preditivo (MPC)**. Sem uma física válida, o motor usa o controlador anterior. Desmarcar apenas o MPC também restaura o controlador anterior. Vale para todos os perfis de vara. A calibração continua usando a rotina de referência para evitar que a adaptação afete a própria medição.

Durante a pesca, `fisica.Predictive` usa filtros de Kalman independentes, considera o tempo da imagem e integra os comandos enviados que ainda não apareceram na tela. Para um peixe em movimento, compara 18 sequências de pressão, soltura e força média por pulsos. Executa a primeira decisão e repete o cálculo na próxima imagem. Penaliza sair da barra, ajusta o horizonte à largura e à velocidade e reage à inversão de direção. Com o alvo quase parado, usa frenagem e pulsos curtos para evitar oscilações por arredondamento.

O ajuste de atraso compara até nove hipóteses próximas da calibração. Forças e resistência só mudam em memória. O limite observado depende de movimento sustentado, sem assumir que um pico isolado seja a velocidade máxima da vara. Mudanças de largura ou bordas inferidas interrompem a janela de aprendizagem. Sem imagem, a projeção dura até 45 ms fora dos pulsos. Leituras antigas não prolongam o reel. A auditoria registra os motivos `mpc`, `turn`, `settle` e `predicted_gap`, os tempos em segundos e a física estimada para aquela pesca.

### Simulador offline

Execute `python3 -B simulador.py` na pasta do código com as dependências do macro. Use `--zigzag` para comparar inversões a cada 80–450 ms, a 60 e 120 FPS, com três larguras de barra. O modo `--rapido` compara apenas o controle anterior e o perfil ativo do MPC. O modo completo ordena sete pares de horizonte e antecipação e o controlador anterior por uma pontuação de erro, saída da barra, ultrapassagem, oscilação e falhas de recuperação. Quanto menor a pontuação, melhor. O simulador lê os ensaios em `calibracoes/`, acrescenta viradas e paradas sintéticas a 60 e 120 Hz e varia largura, latência e perda de quadros. Usa a física global como referência. Nenhum comando é enviado ao jogo e os ajustes não são alterados.

O modo `--auditoria` compara os dois controles separadamente com as posições de peixe, larguras e horários de até 20 pescas concluídas da auditoria. Parte do centro inicial medido, simula a barra com a física global e usa apenas leituras válidas. O histórico não entra na escolha dos parâmetros. Não reproduz imagens, colisões nas extremidades ou interação com o jogo.

O JSON contém médias por cenário. `reaction_ms` mede o intervalo entre a inversão simulada e o primeiro comando observado no novo sentido, incluindo a idade simulada da imagem. A resposta visível no jogo inclui outros atrasos. `unrecovered` conta cenários que terminam sem uma leitura dentro da barra após uma lacuna. O simulador numérico recebe coordenadas e deve ser complementado com testes de imagem.

### Controladores anteriores

Para a **Wishmas Rod** e a **Santa’s Wishkeeper**, use **Geral**. Em cenários alaranjados, o leitor mede o miolo vermelho da barra e verifica se o degradê ocupa várias colunas vizinhas para excluir reflexos e enfeites. A detecção verifica o degradê vermelho da barra antes de considerar o trilho rosado como alerta. A abertura exige a linha do peixe. Normal, Merlin e perfis com detecção por forma também reconhecem essa barra. Perfis de cor estrita mantêm a paleta escolhida.

Normal, Merlin, Geral e Personalizado usam o mesmo controle de clique depois da detecção. Perto do centro, `_PulseControl.drive` alterna pressionar e soltar. Com o peixe e a barra parados, cada fase dura em torno de 20 ms, conforme o intervalo entre capturas. O controle usa o tempo decorrido para dosar os pulsos. A cada leitura, pode interromper a cadência para perseguir o peixe ou frear a barra. Quando a barra encolhe, a correção contínua entra mais perto do centro.

Se o marcador e a seta encobrirem parte da barra, a detecção tenta unir os dois lados. Por até 85 ms, o controle pode estimar uma borda oculta pela posição da outra. Se os dois lados encolhem juntos, aceita a nova largura imediatamente.

Os dois controles estimam a velocidade relativa entre peixe e barra e reduzem a faixa dos pulsos quando o peixe acelera. O padrão usa a antecipação e as margens manuais. **Precisão máxima** dá mais peso aos movimentos recentes nas viradas. Com física calibrada, parte de 190 ms de antecipação e ajusta a frenagem pela velocidade relativa. Sem modelo usa de 125 a 140 ms conforme a largura. A largura limita o deslocamento previsto do peixe nos dois casos. Se a imagem ou o marcador sumir durante os pulsos, o controle solta o clique na primeira leitura após 35 ms ou antes, conforme `gap_keep`.

Durante o reel, os dois controles usam `tracking=True`. Assim, a detecção Normal aceita uma faixa mais estreita acompanhada do marcador. No Shake, a ausência do HUD depois de uma leitura visível também permite buscar uma barra estreita. A confirmação continua exigindo várias capturas.

Nos dois controles, uma virada ou arrancada pode substituir a velocidade média pela mais recente. A janela curta usa de 12 a 40 ms e exige pelo menos 3 px de movimento a 120 px/s ou mais. A troca ocorre se o sentido mudou ou se a diferença de velocidade atingiu 75 px/s. Com física calibrada, a projeção reduz a contribuição das velocidades acima de 60 px/s em até 35% para evitar ultrapassar o peixe depois de um pico. Em Precisão máxima, o teto de antecipação do peixe varia de 55 a 90 px conforme a largura, antes do ajuste pela física.

### Frenagem progressiva e auditoria

A correção proporcional e derivativa (PD) combina o erro de posição com a diferença de velocidade. Quando a barra se aproxima rápido demais, o controlador pode dosar a frenagem por pulsos (PWM), mesmo se o peixe estiver em movimento. A largura disponível e a velocidade relativa limitam essa suavização. Sem calibração, a extensão da faixa de pulsos só entra abaixo de 100 px/s de velocidade relativa e 160 px/s de velocidade do peixe. Com calibração, os pulsos podem ficar mais curtos durante a aproximação. Quando a correção necessária é grande, o comando passa a ser contínuo.

Cada reel de pesca normal grava um JSON local em `auditoria/` após soltar o botão. A pasta mantém os 20 registros automáticos mais recentes, com até 30 mil decisões e 30 mil estados do botão por reel. Os arquivos não incluem imagens. `inputs` contém o primeiro estado enviado e as mudanças seguintes, com tempo em segundos desde o início do reel. `status` distingue fim detectado, interrupção, tempo esgotado e imagem congelada. O fim detectado não confirma uma captura.

Em `decisions`, confira o tempo `t`, a posição medida e corrigida, as velocidades utilizadas em px/s, o horizonte em segundos, as posições projetadas e `predicted_error` (peixe menos barra, em pixels). `demand` varia de −1 para a esquerda a +1 para a direita. `down` é o estado do botão. `track_pwm` e `brake_pwm` indicam acompanhamento e frenagem por pulsos. `chase` e `brake` indicam força contínua. `lost` sinaliza perda de leitura e `reused_fish` indica uso da última posição conhecida.

As calibrações guardam as decisões em cada tentativa do próprio JSON de `calibracoes/`. Durante a aquisição inicial (`acquire`), a perda de leitura e os pulsos de medição (`probe`), não há previsão do controlador. A rotação da auditoria de pesca não afeta esses arquivos.

## Calibrar a física da vara

**Calibrar física**, abaixo da seleção da vara, mede o movimento horizontal. **Calibrar lançamento** marca a área vertical. **Calibrar pesca** no editor de perfil marca a região da imagem.

1. Selecione o modo ou perfil que reconhece a barra e clique em **Calibrar física · F7**. A janela minimiza. Com o jogo em foco, a vara equipada e o cursor sobre a água, pressione **F7** uma vez. Não clique durante a coleta. Para cancelar, use **F8** ou volte à janela do macro.
2. O atalho de calibração só funciona depois de preparar o teste e tirar o foco da HUD. No Wayland, o KWin pode deixar de indicar que a janela está minimizada mesmo com o jogo em foco. Ao aceitar o atalho, a HUD registra “F7 recebido. Iniciando calibração.” antes de abrir a captura. Se F7 já servir para iniciar, pausar ou sair, o botão mostra F6 ou F5. Em **Opções de física…** há também **Iniciar em 5 s**, inclusive sem teclado disponível.
3. O botão direto atualiza a física padrão, ou apenas a do perfil selecionado quando ele usa física própria. Em **Opções de física…** é possível escolher o destino, usar **Só comparar • não aplicar** ou informar o nome da vara para identificar o arquivo. O início direto usa o nome do modo ou perfil.
4. O macro reconhece um reel já aberto ou lança e faz o shake. Em até três tentativas, alterna pulsos de medição e trechos de rastreamento em **Precisão máxima** por até 6 segundos a partir do primeiro deslocamento de 3 px (`motion_start`). O limite total por reel é o menor entre 9 segundos e o tempo limite configurado. A abertura imóvel fica fora da contagem de rastreamento. A precisão da pesca normal continua como configurada. Pode perder peixes. Não usa itens nem incrementa as métricas.
5. Cada teste iniciado cria um JSON em `calibracoes/`, ao lado de `ajustes.json`. O nome contém data e hora UTC. Mesmo sem reel, confira `status`, `stage` e `attempts`. A pasta com o mesmo nome guarda até 60 PNGs da região horizontal durante a busca e a medição. O macro usa imagens já capturadas e grava os recortes depois de fechar os dispositivos. Mantenha o jogo em foco para não registrar outra janela. O registro `tracking` de cada tentativa conta leituras e acertos apenas durante os trechos de Precisão máxima. Só uma medição válida fora do modo de comparação substitui o modelo escolhido.

Para comparar varas, repita cada medição pelo menos três vezes mantendo resolução, taxa de quadros, isca e encantamentos estáveis. Alterne as varas para identificar mudanças de latência. Compare a variação entre repetições da mesma vara com as diferenças entre varas. Resultados semelhantes em poucas varas ainda não demonstram uma física universal.

A partir da v2026.12.17.3, Linux e Windows usam a mesma física de referência desde a primeira pesca. O modelo foi medido em 1920 px de largura com atraso de 55 ms. O macro ajusta as distâncias à resolução. O atraso real pode variar entre equipamentos.

Ao atualizar, a física padrão entra quando não existe medição global ou o campo estava vazio. Uma calibração global existente, as medições próprias dos perfis e a opção de desativar a física são preservadas. Novos perfis herdam o padrão. **Ajustes → Restaurar padrões → Salvar** recupera a referência e os demais ajustes de fábrica sem apagar as medições individuais.

**Perfis e reversão.** Perfis antigos ou novos sem personalização usam a física padrão. No editor, **Salvar e calibrar física…** salva e seleciona o perfil e abre a calibração individual. **Usar física própria neste perfil** alterna entre o modelo salvo e o padrão sem apagar os dados. Até existir um modelo próprio válido, vale o padrão. Em **Ajustes → Controle**, desmarque **Usar física calibrada** para suspender globalmente a aplicação dos modelos.

### Como interpretar as medições

- `fisch.calibrate_physics` coordena as tentativas e `measure_reel` registra, em cada `trial`, os `frames` no formato [tempo em segundos, centro da barra, largura, posição do peixe] e os `inputs` no formato [tempo em segundos, botão pressionado]. O tempo é relativo ao início de cada reel. `excluded` indica quadros sem estabilidade inicial ou perto das bordas. O arquivo inclui resolução, recorte, sentido do clique, modelo padrão de referência e resultado.
- `fisica.fit` estima a aceleração em cada sentido em px/s², o amortecimento proporcional à velocidade em 1/s e o atraso efetivo entre comando e movimento observado. Esse atraso inclui o efeito da captura. O amortecimento não equivale ao atributo Resilience do jogo. A velocidade observada usa percentis 2 e 98 das velocidades médias. Não comprova um limite de velocidade do jogo.
- O ajuste ignora o trecho inicial imóvel e janelas com grandes saltos ou falhas, inclusive na largura bruta. Calcula velocidades em intervalos de 100 ms para reduzir o efeito do arredondamento em pixels, ou 65 ms quando há menos de 2 segundos de movimento. Compara atrasos de 0 a 150 ms e reserva o trecho final para validação. Exige variação nos comandos e movimentos nos dois sentidos, com R² de pelo menos 0,55 na aceleração reservada. O indicador mede a qualidade do ajuste, não a taxa de captura de peixes.
- `fisica.advance` simula o deslocamento sob comando constante depois do atraso. `fisica.braking` estima a distância até inverter o movimento. Com a física ativada e antecipação positiva, os dois controles projetam o efeito dos comandos recentes durante o atraso medido e estimam quando frear pela velocidade relativa. O tempo de frenagem usado após o atraso fica entre 60% e 150% da antecipação base. Os pulsos compensam a diferença de força entre os sentidos. O modelo é aproximado e usa a largura da tela de referência para reescalar distâncias.

## Detecção por geometria

Use **Geral** para uma vara desconhecida. Normal e Merlin também tentam a leitura geométrica quando a leitura habitual falha. Em **Personalizado**, mantenha a detecção por contornos ligada para permitir outras paletas ou desligue-a para exigir as cores do preset. Os perfis e as calibrações salvos continuam disponíveis.

O leitor procura as duas extremidades do trilho, as pontas da barra e as duas laterais do marcador vertical. Compara os canais RGB separadamente, inclusive quando as cores têm brilho médio igual. Depois de confirmar a geometria, mede o quadro seguinte diretamente por essas bordas. Se uma ponta ficar oculta, pode reconstruí-la por até 150 ms com o marcador visível, uma ponta confirmada e o movimento previsto. Na perda de evidência, volta aos detectores do modo escolhido. Contraste insuficiente, oclusão completa e elementos decorativos sobrepostos ainda podem impedir uma leitura.

Execute `python3 -B simulador_visual.py --seed 19 --rod general` para testar 3.200 quadros sintéticos sem capturar a tela ou enviar comandos. Aceita também `normal`, `merlin` e `custom:A`. O teste varia cores, transparência, degradê e dimensões, com física simulada. `lost` conta pares ausentes e `wrong` conta erros acima de 5 px em pelo menos um centro. `inside_pct` mede a permanência sobre o peixe e `centered_px` mede a distância média entre os centros. Os tempos incluem somente a leitura visual.

### Barras RGB em movimento

No Geral, Normal, Merlin e nos perfis com contornos, a leitura geométrica compara médias verticais de cada canal e confere a altura das bordas candidatas. Isso reduz o efeito do ruído e separa o degradê interno das pontas. A largura é medida a cada imagem. Se o marcador cobrir uma ponta, a previsão do centro e a ponta visível permitem uma estimativa curta, registrada como `partial`. O limite de tempo impede que uma estimativa sustente o reel indefinidamente. Sem trilho visível, a recuperação durante a pesca também aceita pontas de cores independentes se o fundo logo fora delas for parecido. Os perfis estritos por cor continuam seguindo a paleta configurada.

O controle preditivo amplia o horizonte de frenagem quando a distância prevista passa de 60 px na escala de 1920 e o peixe está rápido. Em zigue-zague a extensão é menor. O efeito depende da física da vara, do atraso e da velocidade do alvo.

Acrescente `--rgb --seed 51` ao comando do simulador visual para testar quatro sequências de 360 imagens a 90 Hz simulados. A cor e a largura variam continuamente, com passagens do marcador pelas pontas, ruído e fundo ondulado. `max_error` informa os maiores erros em pixels no centro da barra, no peixe e na largura, nessa ordem. Esse ensaio mede a leitura de trajetórias conhecidas, sem simular decisões de clique. Use o ensaio padrão para avaliar o controle junto com a visão.


## Como diagnosticar uma nova skin

A entrada de `detect` é um recorte NumPy RGB de altura × largura × 3. As regiões são frações da tela na ordem x, y, largura, altura. As posições devolvidas são pixels relativos ao recorte. O resultado pode ser `None`, ou um dicionário com extremos inclusivos `bar_l` e `bar_r`, centro `bar_c` e marcador `fish_x`. O marcador pode estar ausente mesmo quando há barra.

- **Normal** procura a faixa branca e o marcador. **Merlin** aceita a mudança de branco para rosa e mede a largura atual.
- **Geral** tenta Merlin, depois a geometria em `skins.detect` e por último Normal. A primeira leitura aceita vence. Se houver uma leitura incorreta, identifique qual etapa a devolveu.
- **Personalizado** usa o perfil selecionado em `presets`. Com `shapes` ativo tenta a geometria antes das cores. Perfis antigos sem essa chave continuam usando cores. `rgb`, `end` e `tol` descrevem a faixa. `fish_rgb` e `fish_tol` permitem ajustar o marcador separadamente. O motor não percorre todos os perfis salvos.

Nos modos Normal, Merlin, Geral e nos perfis com `shapes`, o detector também procura a faixa marrom-avermelhada quando o peixe está fora da barra ou junto à ponta. Ele usa a altura do marcador e compara a faixa com o cenário acima e abaixo. Uma faixa branca ou rosa envolvendo o marcador tem prioridade. Perfis configurados apenas por cor mantêm as cores escolhidas.

### Acompanhamento entre quadros

Durante os 600 ms seguintes à leitura da faixa marrom, se o marcador encobrir uma ponta, o rastreador pode estimar o centro pela outra ponta e pela largura recente. Isso exige uma medição confirmada nos últimos 85 ms e uma estimativa mais próxima do movimento previsto.

`reel_reader` cria um `skins.Tracker` por reel, inclusive na calibração. Todos os modos verificam o deslocamento do centro com base na velocidade recente, no tempo entre imagens e na aceleração calibrada quando disponível. Uma mudança de resolução ou um intervalo de 120 ms sem leitura aceita reinicia a busca. O marcador pode virar rapidamente sem obedecer à física da barra.

No modo Geral e em perfis com contornos, o rastreador guarda em memória pequenas amostras das duas bordas e do marcador. Compara brilho e diferenças entre canais, tolera mudanças de paleta e procura cada elemento separadamente. Quando a aparência muda demais, volta ao detector do perfil. Perfis personalizados apenas por cor continuam restritos à sua paleta.

Durante um reel já identificado, Normal, Merlin, Geral e perfis com contornos podem recuperar uma barra que mudou de cor mesmo sem trilho visível. Para isso, `skins.recolored` precisa identificar as bordas pelo contraste em pelo menos um canal, perto da posição prevista, com a linha do peixe reconhecida pela cor configurada. A busca ignora o contorno imediato da linha e verifica o contraste acima e abaixo da faixa. Quando uma ponta fica atrás do marcador, esse método pode usar a largura confirmada por até 120 ms. Ele não inicia o reel nem altera os critérios do shake.

Com a física ativa, os dois controles antecipam a frenagem pela velocidade relativa e ajustam os pulsos ao se aproximar do alvo. Quando a cor e a largura mudam juntas, o detector procura duas bordas em torno do centro previsto com transições de cor opostas ou fundos externos compatíveis. A auditoria registra `resize` para esse novo par. Se o peixe encobrir uma ponta, uma única borda compatível pode sustentar uma leitura `partial` por até 120 ms após a última confirmação. Essa recuperação exige um marcador visível e uma leitura recente. Perfis estritos por cor continuam limitados à paleta escolhida.

A chave `source` pode indicar detecção completa (`detector`), geometria (`geometry`), silhueta (`silhouette`), correspondência de bordas (`edges`), mudança de largura (`resize`) ou reconstrução (`partial`). Cada método limita a idade da referência. Em `Tracker._locate`, a recuperação com uma ponta visível depende da posição do marcador e da largura recente. Consulte os limites dessa função ao modificar a memória. A calibração exclui leituras parciais. O botão de teste com imagem única não exercita a memória temporal.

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

- `tests/test_fisica.py` cobre medições sintéticas, atrasos, pausa, atalhos, comparação, presets e persistência em diretório temporário.
- `tests/test_controle.py` simula pulsos, arrancadas e oscilação com inércia e atraso de imagem. A física é aproximada.
- `tests/test_recuperacao.py` cobre lançamentos ignorados, minigame tardio, barra que encolhe, perda do marcador, falhas de captura e pausa.
- `tests/test_metricas.py` cobre tempo ativo, média e reinício dos contadores.
- `tests/test_skins.py` cobre cenários sintéticos, contornos, cores e perfis.

Para diagnóstico opcional, `python3 fisch.py test /caminho/tela.png` usa o perfil salvo, recorta a tela inteira e sobrescreve `~/fisch_debug.png`. `watch` observa a tela ao vivo e informa o tempo de captura. `probe` inspeciona cores. `shot` e `burst` gravam capturas pessoais. `keytest` envia cinco Enters reais ao aplicativo em foco.

Ao comparar desempenho, use os mesmos quadros, recortes e modos. Meça captura e detecção separadamente. Registre também erros de posição e falsos positivos. Testes estáticos não comprovam o tempo de reação no jogo.

### Efeitos de vara e marcadores com degradê

No Geral, Merlin, Normal e nos perfis com contornos, `skins.styled` verifica o conjunto de sinais da vara antes da leitura por cor. A Ruinous Oath usa os dois filetes do trilho escuro, as partes visíveis do marcador azul-acinzentado e o preenchimento branco, vermelho ou marrom. Na barra pastel, a linha passa de ciano para violeta. Na colher, a interrupção do trilho roxo delimita o corpo e o cabo mesmo quando há letras sobre a faixa. O detector estima as extremidades arredondada e triangular pela altura do trilho. Essas leituras dependem das cores e das formas visíveis.

O rastreador confere novamente o efeito a cada imagem. Na barra pastel, na colher e na faixa vermelha com halo, ele pode reconstruir uma ponta encoberta a partir da largura confirmada nos últimos 85 ms se a ponta oposta acompanhar o movimento. A auditoria marca a estimativa como `partial`. Em testes com cortes entre pescas, crie um novo leitor em cada cena, como o motor faz no início de cada reel. Um salto de posição entre cenas pode ser descartado pelo filtro de movimento.

### Barra sem resposta durante o Reel

Quando o controle pede para manter o botão pressionado e o peixe está distante nessa direção, o motor confere se a barra responde na imagem. Ele considera o atraso da física, compara dois intervalos de movimento e evita interferir quando a barra já está freando ou está no limite na direção pedida. Leituras parciais, lacunas e mudanças grandes de largura interrompem a medição.

Se a barra parar ou continuar se afastando sem frear, o motor solta o botão por pelo menos 35 ms. A captura continua durante esse intervalo. Para pressionar de novo, o controle precisa continuar pedindo o clique com uma leitura completa e atual. Há um intervalo de segurança entre tentativas. Essa recuperação vale também para os perfis personalizados e para o sentido de clique invertido.

Em `auditoria/`, o campo `recovery` registra `release` na soltura, `released` durante o intervalo e `retry` ao pressionar novamente. O campo `requested` indica a intenção do controle e `down` indica o comando enviado. Os registros não confirmam se o jogo recebeu o evento.

### Empurrões, lentidão e barra pastel

Na barra pastel, o detector procura o trilho lilás em toda a altura da captura e reconhece a linha pelo degradê vertical. Compara as cores dentro e fora do trilho para acompanhar as duas pontas, mesmo com o preenchimento RGB. Funciona no Geral, Normal, Merlin e nos perfis com contornos. Um perfil estrito continua exigindo suas cores. Se o recorte manual não incluir o trilho, o marcador e pelo menos uma das bordas horizontais externas, ajuste a área de pesca no editor.

O rastreador pode aceitar um deslocamento grande quando as evidências confirmam a nova posição. A mesma skin medida por completo admite até 15% da região e há um caso de retorno ao centro com expansão da barra. A leitura por silhueta tem seu próprio limite de 13% com confiança suficiente ou apoio do símbolo. Nos demais saltos, procura uma segunda leitura coerente em até 60 ms. Ao confirmar um empurrão, o MPC reinicia a estimativa de velocidade da barra e mantém a trajetória do peixe. Nas inversões sucessivas, o limite da correção em direção ao ponto médio é o maior entre 45% da largura e 95 px ajustados à escala de referência. A adaptação de força aparece como `mobility` e não altera o modelo salvo.

Para testar sem jogar, execute `python3 -B simulador_visual.py --boss` e `python3 -B simulador.py --boss`. O primeiro mede posições conhecidas em 1.200 imagens sintéticas com cortes, deslocamentos e mudanças de cor. O segundo simula 96 cenários de controle a 60 e 120 Hz, com empurrões, perda de largura e força reduzida até 25% do valor original. `outside_pct` mede o tempo fora da barra nesse ensaio. Uma leitura visual correta não garante que haja tempo ou força para chegar ao peixe.

### Transições pelo HUD do jogo

Durante o Shake, o desaparecimento da interface inferior adia Enter por 100 ms e permite reconhecer barras estreitas. A entrada ainda exige a barra e o peixe em várias capturas. Com hotbar e textos de nível e dinheiro juntos, a entrada é rejeitada. O detector procura bordas de quadrados centrais e duas linhas de texto no canto direito, sem ler os números ou identificar itens.

No Reel, duas observações seguidas da interface ajudam a confirmar o fim. Se a barra e o peixe ainda parecem visíveis, exige-se que os dois sinais voltem após uma leitura sem HUD. Sem esses sinais, continuam valendo os tempos de tolerância anteriores. A espera configurada após a pesca é preservada.

### Rastreamento do Reel com cores e bordas variáveis

Em Geral, Normal e Merlin, a busca por contornos complementa as cores. Nos perfis personalizados, marque **Reconhecer skins pelos contornos** para permitir leituras fora da paleta. O perfil com a opção desligada continua exigindo as cores escolhidas. A física selecionada e as opções de precisão e MPC são independentes dessa escolha.

O leitor compara luminosidade e diferenças entre canais em várias alturas. Ele acompanha separadamente as pontas e o marcador, mede a inclinação e a espessura da linha quando o trilho permite e compara blocos próximos da posição prevista com a memória visual. A busca pode voltar ao trilho inteiro. Um corte de um lado pode alterar o centro sem acelerar a barra. Em cenários com muitos contornos concorrentes, o leitor também procura a caixa completa da barra.

Quando há um símbolo isolado acima da linha no recorte, o leitor pode aprender seu deslocamento relativo e usá-lo por até 90 ms após a última observação conjunta. Essa leitura é parcial e não alimenta a aprendizagem da física. O símbolo sozinho não inicia um Reel. Se os contornos se confundirem com o cenário, a leitura pode falhar. A auditoria inclui a confiança visual, a espessura e o uso do símbolo nas leituras desse detector.

O MPC considera continuidade, frenagem, parada e inversão. Em zigue-zague usa o ponto médio das viradas recentes. Após comandos sustentados, estima a redução temporária da força, sem gravar mudanças na calibração. Deslocamentos abruptos e leituras parciais reiniciam a coleta de amostras para essa estimativa. A velocidade disponível ainda limita a recuperação.

A auditoria registra em segundos a espera pela captura em `capture_wait`, a idade estimada do quadro em `frame_age`, a duração da leitura em `detection` e o processamento posterior em `processing`. Uma imagem com mais de 60 ms ao chegar é descartada antes do rastreamento.

Para testar sem abrir o jogo, use `python -B simulador_visual.py --extreme` e `python -B simulador.py --extremo`. O primeiro mede perdas e erros visuais com paleta variável, pontas arredondadas, transparência, inclinação, cortes e oclusão. A opção `--rod custom:A` usa um perfil sintético com contornos. O segundo mede o controle em 108 cenários com quedas de FPS, empurrões, redução de largura de até 90% e de força de até 95%. Os resultados de simulação não representam uma taxa de sucesso no jogo.

No Linux, a captura do Reel usa uma conexão privada com o KWin e uma fila que mantém apenas a imagem mais nova. Nas verificações do HUD, uma captura combinada fornece os dois recortes. Se o produtor falhar ou atrasar além do limite, a pesca volta à captura síncrona.

### Efeitos verticais concorrentes

Quando há mais de um traço compatível com o peixe, o detector usa a posição central como desempate na abertura. Durante o Reel ele compara a trajetória do peixe e a do efeito. O centro não limita a perseguição após a abertura. Um traço curto isolado pode ser excluído da largura da barra se as outras bordas confirmarem o controle. Os perfis com contornos desligados conservam a paleta estrita.

Use `python -B simulador_visual.py --interference` para testar cortes e traços extras nos dois sentidos, com e sem mudanças de cor. O relatório separa perdas, erros do peixe e erros do centro do controle acima de 5 pixels. A sobreposição completa de dois traços ainda pode gerar ambiguidade.

"""Ajuda contextual por controle. Cada par contém português e inglês."""

TIPS = {
    "predictive": (
        "Com Precisão máxima e física válida, compara 18 sequências, filtra posições e adapta o atraso e as forças só nesta pesca. Desmarque para voltar ao controle anterior.",
        "With maximum precision and valid physics, compare 18 sequences, filter positions and adapt delay and forces for this reel only. Uncheck to restore previous control."),
    "physics": (
        "Clique e pressione a tecla indicada no jogo. Usa Precisão máxima, salva recortes da barra e atualiza a física padrão ou a do perfil com física própria. Para só comparar, abra Opções de física.",
        "Click and press the indicated key in game. Uses maximum precision, saves bar crops and updates the default or the preset’s own physics. Open Physics options to compare only."),
    "use_physics": (
        "Aplica a física medida na frenagem e nos cliques curtos. Desmarque para voltar ao controle original sem apagar medições.",
        "Uses measured physics for braking and short clicks. Uncheck to return to the original controls without deleting measurements."),
    "own_physics": (
        "Desmarcado, segue o padrão de todas as varas. Marque para usar a medição deste perfil. Até calibrar, ele segue o padrão.",
        "Leave unchecked to follow the default for all rods. Check to use this preset’s own measurement. Until calibrated, it follows the default."),
    "preset_region": (
        "Marque a faixa inteira onde o peixe se move, incluindo a altura da linha cinza. Use uma captura da tela inteira. Usar padrão volta à área de Visão.",
        "Mark the full track the fish moves along, including the height of the gray line. Use a full-screen screenshot. Use default restores the Vision area."),
    "cast_mode": (
        "Automática procura a barra mesmo com zoom. Barra marcada usa uma posição fixa. Cor procura o tom escolhido e Tempo fixo só usa o relógio.",
        "Automatic finds the meter as you zoom. Marked bar uses a fixed area. Color looks for your chosen shade. Fixed time uses a timer."),
    "cast_region": (
        "Onde procurar a barra de lançamento. Informe esquerda, topo, largura e altura como frações da tela. Por exemplo, 0.5 equivale à metade.",
        "Where to look for the casting meter. Enter left, top, width and height as fractions of the screen. For example, 0.5 means halfway."),
    "cast_target": (
        "Quanto a barra deve encher antes de soltar. Use 1 para o topo ou 0.95 para tentar soltar aos 95%.",
        "How full the meter should be at release. Use 1 for the top or 0.95 to aim for 95%."),
    "cast_advance": (
        "Compensa o atraso do clique. Se a barra já estiver descendo quando o clique soltar, aumente aos poucos. 0.01 s adianta 10 ms.",
        "Compensates for click delay. If the meter is already falling at release, increase this a little. 0.01 s means 10 ms earlier."),
    "cast_hold": (
        "Duração do clique no modo Tempo fixo. Com Infinito e Shake contínuo, uma repetição após falha pode segurar mais, até o limite de segurança. Na busca automática, é o limite sem subida da barra. No modo marcado, vale se não houver leitura.",
        "How long to hold in Fixed time mode. With Infinite and continuous Shake, a retry after a miss may hold longer, up to the safety limit. Also limits the wait for a rise in Automatic mode or a reading in Marked bar mode."),
    "cast_hold_max": (
        "Tempo máximo para segurar o clique enquanto procura o alvo. Evita ficar preso se a barra sumir.",
        "Longest time to hold the click while looking for the target. This prevents a stuck click if the meter disappears."),
    "cast_rgb": (
        "Cor que dispara a soltura no modo Cor. Digite vermelho, verde e azul de 0 a 255, separados por vírgulas. Branco puro é 255, 255, 255.",
        "The shade that triggers release in Color mode. Enter red, green and blue from 0 to 255, separated by commas. Pure white is 255, 255, 255."),
    "cast_tol": (
        "Quanto a cor do alvo pode variar. Aumente se o brilho muda muito. Reduza se o macro solta ao ver um reflexo.",
        "How far the target color may vary. Increase it for changing light. Lower it if a reflection triggers an early release."),
    "cast_min_px": (
        "Quantos pontos da imagem precisam ter a cor escolhida para soltar. Um valor maior ajuda a ignorar brilhos pequenos.",
        "How many pixels must match the target color before release. A higher value helps ignore small glints."),
    "shake_mode": (
        "Escolha entre repetir Enter até a barra de pesca aparecer ou enviar uma quantidade fixa. Nos dois casos, o macro para ao detectar o peixe e a barra.",
        "Press Enter until the fishing bar appears or send a fixed number of presses. Both stop early once the fish and bar are detected."),
    "nav_key_once": (
        "Ativa a navegação antes do primeiro Enter e desativa ao sair do Shake. Comece com a navegação do Roblox desligada.",
        "Enable navigation before the first Enter and disable it when leaving Shake. Start with Roblox navigation off."),
    "key_navigation": (
        "Escolha a tecla que abre e fecha a navegação da interface do Roblox. O padrão é a barra invertida.",
        "Choose the key that opens and closes Roblox UI navigation. The default is backslash."),
    "shake_start_delay": (
        "Tempo entre soltar a vara e o primeiro Enter. Aumente se o jogo ainda estiver mostrando a animação de lançamento.",
        "Time from casting to the first Enter press. Increase it if the casting animation is still playing."),
    "shake_interval": (
        "Pausa entre os Enters do Shake. Um número menor envia mais rápido. Aumente se o jogo estiver ignorando teclas.",
        "Pause between Enter presses during Shake. Smaller values press faster. Increase it if the game misses presses."),
    "shake_timeout": (
        "Limite do Shake contínuo. No modo infinito, a espera se adapta às últimas pescas e aumenta nas tentativas seguintes. Um lançamento incerto tem até 2,5 s de verificação.",
        "Continuous Shake limit. Infinite mode adapts the wait to recent catches and extends it on retries. An uncertain cast gets up to 2.5 s for verification."),
    "shake_presses": (
        "Máximo de Enters no modo de quantidade fixa. Se o minigame começar antes, o envio para na hora.",
        "Maximum Enter presses in fixed count mode. Presses stop sooner if the minigame starts."),
    "reel_wait_timeout": (
        "No modo de quantidade fixa, quanto esperar pela barra depois do último Enter antes de contar uma falha.",
        "In fixed count mode, how long to wait for the bar after the last Enter before counting a failed attempt."),
    "reel_region": (
        "Parte da tela que contém a barra horizontal e o peixe. Inclua as duas pontas da barra. Use o botão de marcar imagem para evitar calcular as medidas.",
        "Screen area containing the fish and horizontal bar. Include both ends of the track. Select it from a screenshot to avoid measuring it by hand."),
    "bar_min_value": (
        "Brilho necessário para reconhecer a barra branca. Diminua se uma sombra esconder a barra. Aumente se o cenário for confundido com ela.",
        "Brightness needed to recognize the white bar. Lower it for shadows. Raise it if the scenery is mistaken for the bar."),
    "bar_max_spread": (
        "Quanto a barra branca pode puxar para outra cor. Um valor baixo exige um branco mais puro. Para barras coloridas, use um perfil de vara.",
        "How much tint the white bar may have. Lower values require a more neutral white. For colored bars, use a rod preset."),
    "bar_min_col_px": (
        "Quantos pixels brancos devem aparecer na vertical para formar parte da barra. Aumente para ignorar linhas finas.",
        "How many white pixels in a vertical slice count as part of the bar. Increase it to ignore thin lines."),
    "bar_gap_px": (
        "Une trechos da barra separados pela seta ou pelo peixe. Aumente se a barra parecer dividida. Valores altos podem juntar objetos diferentes.",
        "Joins bar sections split by the arrow or fish. Increase it if the bar looks split. Large values may join unrelated objects."),
    "bar_min_width": (
        "Largura mínima para reconhecer a barra branca no início. Reduza se a sua vara começa com uma barra pequena.",
        "Minimum width for detecting the white bar at the start. Lower it if your rod starts with a narrow bar."),
    "fish_rgb": (
        "Cor da linha vertical que indica o peixe. Digite vermelho, verde e azul de 0 a 255, separados por vírgulas. A cor da sua barra fica no perfil da vara.",
        "Color of the vertical fish marker. Enter red, green and blue from 0 to 255, separated by commas. Set your own bar color in the rod preset."),
    "fish_tol": (
        "Quanto a cor da linha do peixe pode variar. Aumente se ela some da leitura. Reduza se o macro segue o fundo.",
        "How much the fish marker color may vary. Raise it if the marker is missed. Lower it if the macro follows the background."),
    "fish_min_col_px": (
        "Altura mínima da linha do peixe, em pixels. Aumente para ignorar pontos soltos ou diminua se a linha aparecer cortada.",
        "Minimum fish marker height in pixels. Raise it to ignore stray dots or lower it if the marker is partly cut off."),
    "screen_offset": (
        "Posição do canto superior esquerdo do monitor do jogo na área de trabalho. Em um único monitor, geralmente é 0, 0.",
        "Position of the game monitor’s top left corner on your desktop. With one monitor, this is usually 0, 0."),
    "precision": (
        "Estima a velocidade do peixe e da barra para frear antes de passar do alvo. Ajusta a margem quando a barra encolhe e desativa os ajustes manuais abaixo.",
        "Estimates fish and bar speeds to brake before overshooting. It adjusts the margin as the bar shrinks and disables the manual controls below."),
    "hold_moves_right": (
        "Deixe marcado se segurar o clique move a barra para a direita. Desmarque se a vara funcionar ao contrário.",
        "Keep this checked if holding the mouse moves the bar right. Uncheck it if your rod moves the other way."),
    "lead": (
        "No controle padrão, ajusta quanto antecipar o movimento do peixe e da barra. Aumente aos poucos se ela costuma passar do peixe antes de frear.",
        "In standard tracking, adjusts how far ahead to predict fish and bar movement. Increase it gradually if the bar often overshoots the fish."),
    "deadband_px": (
        "Margem em pixels para dosar os cliques curtos perto do centro. Aumente para suavizar as correções ou diminua se a barra demorar a reagir.",
        "Pixel margin for short clicks near the center. Raise it for gentler corrections or lower it if the bar reacts too slowly."),
    "deadband_frac": (
        "Margem que acompanha a largura da barra. 0.05 equivale a 5%. O controle padrão usa a maior entre esta margem e a de pixels.",
        "Margin based on bar width. 0.05 means 5%. Standard tracking uses the larger of this margin and the pixel margin."),
    "vel_window": (
        "Quanto do movimento recente usar para medir a velocidade. Um tempo curto reage mais rápido. Um tempo longo suaviza oscilações.",
        "How much recent movement to use for speed estimates. Shorter times react faster. Longer times smooth out small jumps."),
    "loop_sleep": (
        "Pausa entre leituras da pesca. Diminuir pode melhorar a reação e aumentar o uso do processador.",
        "Pause between readings while reeling. A shorter pause may improve reaction time and use more CPU."),
    "gap_keep": (
        "Quanto tempo manter o clique se a barra sumir por um instante. O limite é de 0,035 s durante os pulsos e de 0,085 s nas demais correções com precisão máxima.",
        "How long to keep holding when the bar briefly disappears. The limit is 0.035 s during short pulses and 0.085 s for other corrections in maximum precision mode."),
    "reel_timeout": (
        "Tempo máximo para uma única pesca. Ao atingir o limite, o macro solta o clique e verifica se deve retomar ou lançar de novo.",
        "Time limit for one catch. At the limit, the macro releases the mouse and checks whether to resume or recast."),
    "language": (
        "Muda o idioma dos menus, das dicas e das novas mensagens do registro ao salvar.",
        "Changes the language of menus, tips and new log messages when you save."),
    "theme": (
        "Escolha Azul, AMOLED com fundo preto ou Branco. A prévia aparece na hora. Cancele para voltar ao tema anterior.",
        "Choose Blue, pure black AMOLED or White. Preview changes immediately. Cancel to restore the previous theme."),
    "key_toggle": (
        "Atalho para iniciar ou pausar com o jogo em foco. Digite o nome da tecla, por exemplo KEY_F8.",
        "Shortcut to start or pause while the game is active. Enter a key name such as KEY_F8."),
    "key_quit": (
        "Fecha o macro, inclusive durante a pesca. Use uma tecla diferente da usada para pausar, por exemplo KEY_F10.",
        "Closes the macro even while fishing. Choose a different key from the pause shortcut, such as KEY_F10."),
    "start_delay": (
        "Tempo para voltar ao jogo após clicar em Iniciar. Ao usar o atalho dentro do jogo, o macro começa sem essa espera.",
        "Time to switch back to the game after clicking Start. Starting with the shortcut in the game skips this wait."),
    "reel_end_grace": (
        "Por quanto tempo a barra precisa ficar ausente para a pesca terminar. Aumente se o macro encerrar a pesca durante uma falha breve de leitura.",
        "How long the bar must stay missing before a catch ends. Increase it if a brief missed reading ends a catch too early."),
    "after_catch_wait": (
        "Pausa extra depois de confirmar o fim da pesca, antes de verificar os itens e lançar de novo. Use 0 para lançar assim que a pesca terminar e os itens pendentes forem usados.",
        "Extra pause after a catch ends, before checking items and casting again. Use 0 to cast as soon as the catch ends and any due items have been used."),
    "max_fails": (
        "No modo infinito, reinicia a captura após esse número de falhas seguidas. Com limite de ciclos, pausa.",
        "After this many consecutive failures, restart capture in infinite mode or pause in limited mode."),
    "mark_cast": (
        "Abra uma captura e arraste sobre o interior da barra vertical. Para detectar por cor, selecione somente a região do alvo.",
        "Open a screenshot and drag over the inside of the vertical meter. For color detection, select only the target area."),
    "mark_reel": (
        "Abra uma captura da pesca e selecione toda a faixa em que o peixe se move, de uma ponta à outra.",
        "Open a fishing screenshot and select the full track the fish moves along, from end to end."),
    "cycle_limit": (
        "Desmarque Infinito e digite quantos ciclos concluir antes de pausar. Cada início conta do zero, mesmo que o total já mostre outras pescas.",
        "Uncheck Infinite and enter how many cycles to finish before pausing. Each start counts from zero, regardless of the total shown."),
    "infinite": (
        "Continua pescando sem limite de ciclos. Você ainda pode pausar pelo atalho e os limites de segurança continuam valendo.",
        "Keeps fishing without a cycle limit. You can still pause with the shortcut and safety limits remain active."),
    "stats": (
        "A média divide os ciclos concluídos pelos minutos ativos, sem contar a espera inicial e as pausas. Um ciclo pode terminar mesmo se o peixe escapar.",
        "The average divides completed cycles by active minutes, excluding the start delay and pauses. A cycle can end even if the fish escapes."),
    "reset": (
        "Zera os ciclos exibidos, o tempo ativo e a média. O limite da sessão e os contadores de itens continuam iguais.",
        "Resets the displayed cycles, active time and average. The session limit and item counters stay unchanged."),
    "rod": (
        "Normal procura branco, Merlin aceita branco e rosa e Geral também reconhece skins pelos contornos da barra e do peixe.",
        "Normal looks for white, Merlin accepts white and pink, and General also recognizes skins by the shape of the bar and fish marker."),
    "presets": (
        "Crie um perfil com a cor da sua barra. No menu de perfis personalizados, você pode editar ou excluir as varas que criou.",
        "Create a preset for your bar color. Use the custom rod presets menu to edit or delete rods you created."),
    "items": (
        "Escolha quais itens usar entre pescas e com que frequência. A janela também guarda listas diferentes para cada ocasião.",
        "Choose which items to use between catches and how often. You can also save different lists for different situations."),
    "calibrate": (
        "Captura o jogo após alguns segundos para você marcar a barra de lançamento. A marcação fica fixa, então prefira Automática se mudar o zoom.",
        "Captures the game after a few seconds so you can mark the casting meter. This area stays fixed, so use Automatic if you change zoom."),
    "skin_shapes": (
        "Procura os limites da barra e o desenho vertical do peixe mesmo em degradês. Se não encontrar os dois, tenta as cores do perfil.",
        "Finds the bar edges and vertical fish marker even on gradients. If either is missing, it tries the preset colors."),
    "skin_marker": (
        "Escolha a cor da linha ou símbolo vertical do peixe para a busca por cor. Sem esta opção, vale a cor de Visão.",
        "Pick the vertical fish line or symbol color for color matching. Otherwise the Vision color is used."),
    "skin_tol": (
        "Aceita variações na cor do marcador, independentemente da barra. Aumente aos poucos para evitar confundir o cenário com o peixe.",
        "Allows marker color variations independently of the bar. Raise gradually to avoid matching scenery."),
    "skin_test": (
        "Teste uma captura da tela ou um recorte largo da faixa sem iniciar o macro. Clique na prévia para copiar cores. Salve o perfil para manter as mudanças.",
        "Test a screenshot or wide track crop without starting the macro. Click the preview to sample colors. Save the preset to keep changes."),
    "preset_name": (
        "Digite um nome único de até 40 caracteres. Ele aparecerá na lista de varas da janela principal.",
        "Give the preset a unique name of up to 40 characters. It will appear in the main rod list."),
    "preset_color": (
        "Escolha a cor da parte preenchida da sua barra no início da pesca ou cole um código como #F1F1F1. Evite a seta e a linha do peixe.",
        "Choose the filled bar color at the start of a catch or paste a code like #F1F1F1. Avoid the arrow and fish marker."),
    "gradient": (
        "Marque se a barra muda de cor enquanto você pesca. O macro também aceitará os tons entre a cor inicial e a final.",
        "Check this if the bar changes color while reeling. The macro will also accept shades between the starting and final colors."),
    "end_color": (
        "Escolha a cor da barra perto do fim da pesca. Por exemplo, se ela começa branca e termina rosa, selecione o rosa aqui.",
        "Choose the bar color near the end of a catch. For a bar that starts white and turns pink, select pink here."),
    "preset_tol": (
        "Quanto cada componente da cor pode variar. Com 0, a cor precisa ser exata. Aumente aos poucos se a iluminação fizer a barra sumir.",
        "How much each color component can vary. Zero requires an exact match. Increase gradually if lighting changes hide the bar."),
    "hotbar_profile": (
        "Escolha uma lista de itens ou use Manual. Cada lista mantém seus próprios usos. Salve para ativar a lista selecionada.",
        "Choose an item list or use Manual. Each list keeps its own counters. Save to activate the selected list."),
    "copy_profile": (
        "Copia os slots, intervalos e limites para um novo perfil com contadores zerados. Clique em Salvar para manter a cópia.",
        "Copies slots, intervals and limits into a new preset with fresh counters. Click Save to keep the copy."),
    "rod_slot": (
        "Número da tecla que equipa sua vara. O macro reserva esse slot e usa a tecla para voltar a pescar depois dos itens.",
        "Number key that equips your rod. The macro reserves this slot and presses it to resume fishing after using items."),
    "first_use": (
        "Escolha entre usar os itens ativos antes do primeiro lançamento ou esperar o intervalo de cada um. Os limites de uso continuam valendo.",
        "Use enabled items before the first cast or wait for each interval. Usage limits still apply."),
    "slot": (
        "Tecla da barra de atalhos no jogo. A última posição usa a tecla 0. Confira se o item está nessa posição antes de iniciar.",
        "The number key for this hotbar position. The last slot uses 0. Check that the item is in that position before starting."),
    "enabled": (
        "Marque só os itens que quer usar. Desmarcar mantém os ajustes e o contador. O slot da vara fica bloqueado.",
        "Check only items you want to use. Unchecking keeps the settings and counter. The rod slot stays locked."),
    "minutes": (
        "Minutos entre usos deste item. Para uma poção de 15 minutos, coloque 15 aqui e 0 nos segundos.",
        "Minutes between uses of this item. For a 15-minute potion, enter 15 here and 0 in Seconds."),
    "seconds": (
        "Segundos somados aos minutos. Para usar a cada 90 segundos, escolha 1 minuto e 30 segundos. Se estiver pescando, o macro espera terminar.",
        "Seconds added to the minutes. For 90 seconds, use 1 minute and 30 seconds. If a catch is in progress, the macro waits for it to end."),
    "item_limit": (
        "Máximo de usos deste slot, contando os já registrados. Com limite 20 e 5 usos, restam 15. Use 0 para liberar usos sem limite.",
        "Maximum uses for this slot, including those already counted. A limit of 20 with 5 used leaves 15. Set 0 for unlimited uses."),
    "used": (
        "Cliques enviados para usar este item, mesmo em sessões anteriores. Confira o inventário para saber se o jogo consumiu o item.",
        "Clicks sent to use this item, including previous sessions. Check your inventory to see whether the game consumed it."),
    "item_reset": (
        "Zera apenas os usos deste slot ao salvar. O limite volta a ficar disponível por inteiro.",
        "Clears this slot’s counter when you save. Its full allowance becomes available again."),
    "equip_ms": (
        "Tempo entre equipar o item e clicar para usá-lo. 1000 ms equivalem a 1 segundo. Aumente se o clique chegar cedo demais.",
        "Delay between equipping the item and clicking to use it. 1000 ms is 1 second. Increase it if the click comes too soon."),
    "use_ms": (
        "Tempo após o clique antes de trocar de item ou voltar à vara. Aumente se a animação de uso ainda estiver acontecendo.",
        "Delay after the click before switching items or returning to the rod. Increase it if the use animation is still playing."),
}

# Fisch

Macro de pesca para Fisch no Roblox, com interface em português e inglês. Disponível para Linux com KDE Plasma e Wayland e para Windows 11 x64.

Em **Ajustes → Controle**, mantenha **Precisão máxima**, **Usar física calibrada** e **Controle preditivo (MPC)** ligados para usar a previsão de movimento em todas as varas. O Windows usa GDI clássico por padrão e oferece GDI paralelo e DXGI experimental.

Para a Ruinous Oath, a Wishmas Rod, a Santa’s Wishkeeper e varas desconhecidas, use **Geral**. A leitura acompanha barras RGB, a barra pastel e a vara em forma de colher. A leitura por geometria acompanha mudanças de cor e tamanho. Os presets de cor estrita continuam disponíveis. [Como testar o detector](MANUTENCAO.md#detecção-por-geometria).

## O que mudou na v2026.12.21.2

- **Transições de fase.** O macro observa os espaços da hotbar e os textos de nível e dinheiro sem ler os valores. O retorno da interface ajuda a reconhecer o fim da pesca mesmo com uma barra falsa na tela. As pausas configuradas e a agenda de itens continuam valendo.
- **Marcador do peixe.** Quando há vários riscos verticais, o centro ajuda a desempatar na abertura. Depois, o macro acompanha o movimento do peixe e do efeito concorrente. A leitura compara cores e bordas em várias alturas e pode recorrer brevemente ao símbolo acima da linha.
- **Controle da barra.** O MPC estima como o peixe pode continuar, frear, parar ou inverter. Também ajusta a frenagem durante empurrões, cortes e perda de força sem modificar a física salva.
- **Captura.** O Linux mantém o quadro mais recente em uma tarefa do KWin. O Windows verifica a interface inferior em paralelo e conserva o modo de captura escolhido. A auditoria ajuda a separar atraso da imagem e atraso do controle.

Para um perfil personalizado com RGB ou troca de skin, ative **Reconhecer skins pelos contornos**. Com essa opção desligada, o perfil continua exigindo as cores configuradas. Uma sobreposição completa pode ocultar o peixe, e a velocidade da vara limita o quanto o controle consegue corrigir.

## Downloads e atualizações

- **Windows 11 x64** — baixe o [pacote portátil](https://github.com/AltS2/Fisch/releases/latest/download/Fisch-Windows-11-x64.zip), extraia tudo em uma pasta gravável e abra `Fisch.exe`. O [executável avulso](https://github.com/AltS2/Fisch/releases/latest/download/Fisch.exe) e o [código-fonte do Windows](https://github.com/AltS2/Fisch/releases/latest/download/Fisch-Windows-fonte.zip) também estão disponíveis. O executável não tem assinatura digital.
- **Linux** — baixe o [pacote para KDE Wayland](https://github.com/AltS2/Fisch/releases/latest/download/Fisch-Linux-KDE-Wayland.zip) e execute `python3 fisch.py` na pasta extraída após instalar as dependências abaixo.
- Consulte as [notas e somas SHA-256](https://github.com/AltS2/Fisch/releases/latest).

**Versões anteriores à v2026.12.17.2** precisam de uma atualização manual. Feche o programa e faça uma cópia da pasta. No Windows, substitua apenas o executável. No Linux, preserve o seu `ajustes.json`, as calibrações e a auditoria.

A partir da v2026.12.17.2, abra **Ajustes → Verificar atualização → Atualizar → Reiniciar agora** (*Settings → Check update → Update → Restart now*). O programa consulta os releases estáveis deste repositório, verifica o SHA-256 e mantém os dados locais. Conclua o reinício antes de sair do programa.

No Windows, com a origem padrão (0, 0), deixe a janela Roblox em foco ao iniciar. Se mover ou redimensionar a janela, pause e inicie outra vez. O porte foi testado em um simulador com Wine. A validação no Roblox em Windows 11 nativo continua pendente.

## Instalação pelo código-fonte do Linux

```bash
curl -fL --retry 3 https://codeload.github.com/AltS2/Fisch/zip/refs/heads/main -o Fisch.zip
unzip Fisch.zip
cd Fisch-main
python3 fisch.py
```

Antes de executar, instale Python 3, PyQt6, NumPy, evdev, dbus-python e Pillow pelos pacotes da sua distribuição. A captura usa o serviço ScreenShot2 do KWin. Os atalhos precisam de acesso de leitura ao teclado e os comandos usam /dev/uinput. Execute na sessão gráfica do usuário. Não rode a interface como root.

## Como usar

Abra a HUD, selecione a vara, equipe-a no jogo e deixe o Roblox em foco. **F8** inicia ou pausa a pesca e **F10** encerra o programa. Os atalhos podem ser alterados. Os comandos vão para a janela em foco. Pare antes de trocar de aplicativo.

- **Lançamento** com detecção da barra vertical, previsão do pico, calibração de área e opção de tempo fixo.
- **Shake** com Enter automático e navegação opcional. Em **Ajustes → Shake**, marque **Alternar navegação da interface a cada Shake** e selecione a tecla usada pelo Roblox. Comece com a navegação desligada. Quando a barra de pesca já está confirmada, o macro pula o Shake.
- **Captura** com acompanhamento do peixe, modo de precisão e previsão de movimento.
- **Varas** com Normal, Merlin’s Staff, Geral e perfis personalizados. Ajuste as cores, a tolerância e a área da barra horizontal para cada perfil personalizado.
- **Ciclos** com contador, registro de atividade e opção de parar após uma quantidade definida ou continuar indefinidamente.
- **Hotbar** com perfis de itens, intervalos, limites, contadores e retorno à vara entre pescas.
- **Interface** com temas azul, branco e AMOLED e ajuda ao passar o mouse sobre os símbolos de interrogação.

A configuração inicial usa inglês, AMOLED, modo Geral e precisão ativada. Os ajustes ficam em `ajustes.json` na pasta do programa. Faça uma cópia antes de substituir a pasta durante uma atualização.

Confira as regras do jogo antes de usar automação. O uso pode resultar em penalidades na conta.

## Precisão e calibração da vara

Durante o recolhimento, o macro usa cliques curtos para centralizar o peixe e ajusta a frenagem conforme a velocidade relativa. O modo Geral e os perfis com contornos acompanham as bordas da barra e o marcador separadamente, mesmo quando a largura muda.

A partir da v2026.12.17.3, Linux e Windows usam a mesma física de referência desde a primeira pesca. O modelo foi medido em 1920 px de largura com atraso de 55 ms. O macro ajusta as distâncias à resolução. O atraso real pode variar entre equipamentos.

Ao atualizar, a física padrão entra quando não existe medição global ou o campo estava vazio. Uma calibração global existente, as medições próprias dos perfis e a opção de desativar a física são preservadas. Novos perfis herdam o padrão. **Ajustes → Restaurar padrões → Salvar** recupera a referência e os demais ajustes de fábrica sem apagar as medições individuais.

A calibração da física é opcional. Clique em **Calibrar física · F7**, volte ao jogo com a vara equipada e pressione **F7**. O macro lança a vara se necessário e alterna o rastreamento com pulsos de medição. A barra pode se afastar do peixe e você pode perder a captura. Use **Opções de física…** para comparar varas sem substituir a calibração salva. Perfis personalizados podem usar a física padrão ou ter sua própria calibração.

Os últimos 20 recolhimentos ficam em `auditoria/` com posições e comandos do mouse. As medições de física ficam em `calibracoes/` com recortes da tela. Mantenha o jogo em foco durante a calibração e preserve essas pastas ao atualizar se quiser manter o histórico.

## Skins, recuperação e métricas

O modo Geral procura a barra e o marcador por cor e por contorno, inclusive em faixas com reflexo metálico. No editor de perfis, use **Testar imagem** para conferir a leitura, escolher cores na captura ou ajustar a tolerância do marcador. Perfis antigos mantêm a busca por cor até você ativar os contornos.

Para a barra pastel com marcador em degradê, use **Geral** ou um perfil com contornos. O rastreador confere a posição da barra após empurrões e cortes. Quando a barra fica mais lenta, o controle preditivo ajusta a frenagem durante a pesca e preserva a calibração salva. [Como testar os efeitos dos bosses](MANUTENCAO.md#empurrões-lentidão-e-barra-pastel).

Se a barra parar de responder durante o recolhimento, o macro verifica o movimento na tela e pode soltar e pressionar o botão de novo. Isso também vale para perfis personalizados.

Se o lançamento falhar, o macro verifica se o minigame apareceu com atraso antes de tentar novamente. Em **Tempo fixo** com **Infinito** e **Shake contínuo**, as novas tentativas após uma pesca podem segurar o clique por mais tempo, dentro do limite de segurança. A duração salva no perfil continua igual. Veja [como o macro recupera o ciclo](MANUTENCAO.md#início-e-recuperação-de-ciclos).

A HUD mostra o tempo ativo e a média de ciclos por minuto. O contador registra o fim do minigame, mesmo quando o peixe escapa.

## Desenvolvimento e testes

Comece por [AGENTS.md](AGENTS.md) e pelo [roteiro de diagnóstico](MANUTENCAO.md#roteiro-de-diagnóstico). Eles ligam sintomas, funções, testes e campos da auditoria. A branch principal contém o Linux. Para trabalhar no Windows, extraia o [código-fonte do Windows](https://github.com/AltS2/Fisch/releases/latest/download/Fisch-Windows-fonte.zip) da mesma versão. O pacote tem seu próprio README, AGENTS e testes.

Para uma verificação offline no Linux, execute na raiz do projeto

```bash
QT_QPA_PLATFORM=offscreen python3 -B -m unittest discover -s tests -v
python3 -B simulador_visual.py --interference
python3 -B simulador.py --extremo
```

O primeiro simulador verifica se a leitura segue o marcador correto. O segundo mede o controle sob condições físicas extremas. Esses resultados não representam uma taxa de capturas no jogo.

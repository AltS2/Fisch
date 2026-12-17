# Ponto de entrada para manutenção do Fisch

Leia [MANUTENCAO.md](MANUTENCAO.md) antes de editar. Ele explica o fluxo, os arquivos, os testes e como diagnosticar uma skin. Este repositório contém a versão independente.

- Preserve os dados pessoais de `ajustes.json`, incluindo perfis e contadores. Em testes que gravam dados, redirecione `fisch.SETTINGS` para um diretório temporário antes de salvar.
- Para verificar sem jogar, rode `QT_QPA_PLATFORM=offscreen /usr/bin/python3 -B -m unittest discover -s tests -v` nesta pasta. Use imagens e dispositivos simulados para reproduzir problemas. O motor real envia comandos ao aplicativo em foco.
- Ao alterar comportamento, atualize a seção correspondente do guia e teste o caso anterior e o novo. Separe resultados de imagens estáticas, simulações e testes no jogo.

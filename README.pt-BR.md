# Tuxemon — Mega Drive

[English](README.md)

Porte não oficial de [Tuxemon](https://github.com/Tuxemon/Tuxemon), o RPG livre de capturar monstros escrito em Python.
Tem a campanha "Spyder" inteira. ROM: `tuxemon.bin` (4 MB, salva na bateria). Para jogar: `./play.sh`.

Testado num Mega Drive de verdade, com cartucho gravável:

<img src="docs/screenshots/real-console.gif" width="400">

<p>
<img src="docs/screenshots/title.png" width="320">
<img src="docs/screenshots/town.png" width="320">
<img src="docs/screenshots/battle.png" width="320">
<img src="docs/screenshots/route.png" width="320">
<img src="docs/screenshots/shammer.png" width="320">
<img src="docs/screenshots/greenhouse.png" width="320">
</p>

## Controles
| Botão | Ação |
|---|---|
| Setas | andar |
| A ou C | falar, examinar, confirmar |
| B | correr; voltar nos menus |
| Start | menu (Tuxemon, mochila, Tuxepédia, cartão, salvar) |

## O que tem
- 98 mapas, 161 personagens e todos os eventos da campanha, convertidos dos mapas originais.
- Monstros, técnicas, estados, itens, lojas, evoluções, trocas, PC e creche, com as regras originais.
- Dia e noite, 17 músicas, efeitos sonoros e a voz dos monstros.
- Português e inglês: a escolha aparece na primeira vez que o jogo liga e muda no menu do título.

## Diferenças do original
- Cores reduzidas às 4 paletas do console, sem pontilhado.
- A tela de título tem a animação da abertura original (os 120 quadros); só os pedaços que mudam vão para a memória de vídeo,
  alguns por vez (`title_anim` em `tools/generate_pictures.py` e `src/menu.c`).
- Grama alta: cada moita ganha pontas verde-amareladas mais claras, lados mais suaves, cantos arredondados e uma sombra suave,
  para não parecer um bloco escuro no chão (`grass_variant` em `tools/convert_maps.py`).
- Os fundos de batalha foram remontados para encher a tela sem esticar; o deserto usa outro fundo do próprio jogo e o interior foi
  desenhado para este porte.
- O relógio é do próprio jogo (o console não tem um).
- As quatro lutas de dois contra dois viraram um contra um.
- Três conversas sem fim do original foram corrigidas (`FIXES` e `map_events` em `tools/common.py`).
- Algumas músicas do original só existem como gravação. No lugar toca outra do mesmo compositor, da mesma coleção:

| No original | Neste porte |
|---|---|
| All of Us (casa) | Inn |
| Peasant Kingdom (rotas) | Fields |
| back34 (parque) | Shop |
| Taking Poison (dojo) | Temple |
| Town | Tavern |
| Jester Theme | Boss battle |
| The Empire | Machine room |
| Lunar Joyride | Labyrinth |
| Nighttide Waltz | Princess |

## Montar
`python3 build.py` (SGDK 2.11, GCC 13 do marsdev, Furnace, fluidsynth, ffmpeg). Precisa de um clone do Tuxemon em `original/`
(commit `30b0514c9d451343e23980ba5baef4fd4d7545e9`). `--data` converte de novo textos, eventos, monstros e imagens;
`--data --maps` também os mapas; `--sound` a música e os efeitos.

- `src/`: o jogo, em C. `events.c` executa os eventos que `tools/compile_events.py` transforma em bytecode.
- `art/scenes/*.png`: os fundos de batalha (320x168, até 15 cores do Mega Drive). Edite em qualquer programa de pixel art e rode
  `build.py --data`. `tools/draw_scenes.py --force NOME` desenha um de novo a partir da arte original.
- `translation/pt_BR/*.txt`: os textos em português, um por linha (`chave = texto`). Edite, confira com `python3 tools/translation.py`
  e rode `build.py --data`. O que não tiver tradução aparece em inglês.
- `art/music/*.dmf`: as músicas, editáveis no DefleMask ou Furnace. O jogo sempre usa esses arquivos; depois de editar, rode
  `build.py --sound`. Para refazer uma a partir do MIDI, apague o `.dmf`. A música de batalha foi arranjada à mão: `tools/arrange_battle.py`
  a grava de novo (precisa da biblioteca de músicas da pasta do DefleMask do autor).
- `tools/test_*.py`: testes que jogam a ROM num emulador (eventos, técnicas, menus, caminhada, mapas, músicas e a história até o fim). Rodar um de cada vez. Usam o core libretro Genesis Plus GX
  (`../work/gpgx/genesis_plus_gx_libretro.so`, ou o caminho em `MDCORE`).
- `tools/record.py`: grava um vídeo de gameplay. `FURNACE` diz onde está o Furnace; o `play.sh` usa o `blastem` do `PATH`.

## Licença e créditos
- Jogo: GPLv3, do projeto Tuxemon (William Edwards, Benjamin Bean e colaboradores). Este porte usa a mesma licença.
- Arte e textos: na maior parte CC BY-SA. O autor de cada imagem está em `ATTRIBUTIONS.md` (copiado do original).
- Música: JRPG Collection, de Yubatake (CC BY 3.0), rearranjada para os chips de som do console.
- Timbres FM do banco XG de Wohlstand (`tools/data/xg.wopn`, MIT); bateria do FluidR3 GM (MIT). A música de batalha usa timbres do
  próprio autor, do MD Tracker (guitarras, baixo e metais).

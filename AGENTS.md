# NxB — contexto do projeto (leia primeiro)

> Arquivo canônico para QUALQUER agente/IA (Claude, Codex, Cursor, Gemini...). `CLAUDE.md` apenas importa este arquivo.

Ferramenta **local** de automação para *Naruto x Boruto: Ninja Voltage (NxB NV: Reborn)* no **BlueStacks 5 (Windows)**.
Objetivo atual: farm da **Roundup Mission** (estágio "Super Difficulty [Shura EX]", 26000 POW, 3♥ por rodada).
O dono (usuário) ENSINA os fluxos aos poucos: **não presuma regras do jogo nem implemente fluxos antes da instrução dele.**
Idioma de trabalho: português (BR). Outros usuários (irmão) podem rodar o script: nada pode depender da conta/personagem.

## Regras inegociáveis
- Sem ADB/root/modificar jogo, memória ou rede. Tudo por captura de janela + PostMessage. Sem IA/API paga em runtime.
- **Recurso premium = gemas vermelhas (shinobite).** Chakra (azul) e Ryo/money (moeda) NÃO são premium. Nunca gastar premium sem
  autorização explícita. Corações (LP) acabando → ESPERAR a recuperação (ou Collecting Resources), nunca comprar com gema.
  Os "+" do HUD (coração/gema), a tela Recover LP (LP item / Shinobite) e Ticket/Insta-Achieve são proibidos SEMPRE (só gasto de corações
  é permitido). Gasto de corações (botão OK da seleção de squad) só com `ctx.allow={"hearts"}` dentro de um Flow. Ver `nxb/screens.py`.
- Funcionar em segundo plano sem usar mouse/teclado reais do usuário. Todo clique deve ser CONFIRMADO visualmente.
- Nada é fixo: o jogo muda por atualização. Reconhecer por âncoras estáticas de UI (nunca personagem/banner/número); registrar mudanças
  (`logs/drift/`), não assumir posições. Delays do jogo são variáveis: esperar por condição, nunca `sleep` fixo.

## Repositório e instalação
GitHub (público): https://github.com/sillasHead/nxb-automation . O irmão do usuário usa o projeto: `setup.bat` (instala Python 3.12 via winget se faltar,
cria .venv, instala `requirements.txt` e roda `doctor`) e `run.bat <comando>`. Somente Windows + BlueStacks 5. Não commitar logs/ nem .venv/.

## Como rodar (use o venv)
**Interface (usuário final): `NxB.bat`** = `pythonw -m nxb gui` (nxb/gui.py, Tkinter). Ela só observa/comanda: o farm roda em processo
separado (`python -m nxb run <fluxo>`, sem console); status por `logs/run_state.json` (heartbeat de 2 s), log por `logs/nxb.log`,
pausar/parar por `logs/control_cmd.txt` ("pause"/"resume"/"stop", lido por `Control._file_loop`), configurações gravadas em
`config.local.toml` (só o que o usuário mudou). Abas: Farm, Log, Arquivos (lista `FILES`), Configurações. Novas opções para o usuário: acrescentar em `SETTINGS` (gui.py); novas estatísticas no painel:
gravar em `ctx.stats` e mostrar em `App._refresh`.
`.venv\Scripts\python -m nxb` (sem argumentos = menu de fluxos) `| gui | doctor | audit | frame NOME | record --every 5 --max 300 | snap [--out f] [--roi X Y W H] | template NOME X Y W H | click X Y | run <fluxo> [--allow-premium]`
Pausar/retomar: Ctrl+Alt+P. Parar: Ctrl+Alt+S. Fluxos em `flows/`: `start` (abrir jogo até a home), `repetir_fase` (jogo OFICIAL, 15/12: Battle 4 em laço; telas `of_*`; os demais fluxos são da versão beta)/`roundup_shura_ex`/`roundup_estagio4`/`farm_alternado`/`repetir_selecionado` (farm de
corações) e `summon_ryo` (Ryo Summon 10x; gasta só Ryo; itens reconhecidos por `nxb/summon_items.py`).
Coordenadas SEMPRE canônicas 1600x900 (o frame é normalizado). Templates em `assets/templates/` (PNG; ícones/inglês) e
`assets/templates/pt/` (variantes com texto em português — o jogo do usuário e do irmão está em PT). Telas multi-idioma: `Screen.alt`;
nos fluxos, `vision.find_any(frame, nome)`.

## Mapa do código
`nxb/window.py` janela/HWNDs/ensure_ready · `capture.py` PrintWindow→frame · `inputs.py` click/drag/wake/chrome_click ·
`vision.py` template matching · `screens.py` registro de telas+âncoras+proibidos+drift · `engine.py` Ctx/Flow/run_flow ·
`guard.py` ensure_game/open_game/restart_game · `recovery.py` tela desconhecida (OCR) · `nav.py` go_home · `ocr.py` RapidOCR ·
`control.py` pausa/parada (atalhos + arquivo de comando) · `runstate.py` trava única/run_state/aviso · `gui.py` interface ·
`safety.py` PremiumGate · `summon_items.py` itens do Ryo Summon (ícones aprendidos em assets/summon_items/). ·
`drop_items.py` itens da tela de recompensa do Result (opção [farm] reconhecer_itens; grade com rolagem; ícones em assets/drop_items/) ·
`limpeza.py` apaga prints antigos de logs/ (config [limpeza]) · `rotas.py` rotas até missões/estágios guardadas como TEXTO (aprendidas sozinhas; rotas.local.json, fora do GitHub).

## Manter o contexto atualizado (OBRIGATÓRIO, em toda sessão)
Ao mudar algo, atualize no MESMO trabalho: AGENTS.md (regras/mapa do código/comandos), docs/PENDENCIAS.md (feito/pendente/decisões do
usuário), docs/DECISOES.md (decisões técnicas e telas aprendidas), docs/BLUESTACKS.md (comportamento medido do emulador), config.toml
(toda constante que o usuário possa querer ajustar, com comentário) e README.md (o que o usuário final precisa saber). Depois: audit,
commit e push.

## Onde está o resto
- Decisões técnicas, limitações, mapa de telas aprendido: **docs/DECISOES.md**
- Pendências / próximos passos / perguntas em aberto: **docs/PENDENCIAS.md** (importado abaixo; mantenha atualizado ao fim de cada sessão)
- Amostras reais de erro: `assets/samples/`
- Comportamento do BlueStacks (captura, cliques, janela, armadilhas medidas): **docs/BLUESTACKS.md**
- Configuração: **config.toml** (padrões, no GitHub) + **config.local.toml** (por pessoa/máquina, fora do GitHub; modelo em config.local.exemplo.toml)
- Configuração editável pelo usuário: **config.toml** (limites de derrotas/erros, manutenção, pausa quando o usuário mexe, humanização)

## Qualidade dos templates (OBRIGATÓRIO ao criar/alterar uma tela)
Salve um frame de referência de cada tela (`python -m nxb frame <tela>__<descricao>` -> `assets/frames/`; use `none__...` para frames que NÃO devem
casar nenhuma tela, ex.: popups por cima) e rode `python -m nxb audit`: ele garante que cada frame é identificado como esperado e que nenhuma tela
quase casa em frames de outras. Telas exigem VÁRIAS âncoras + ROI, nunca uma só.

## Armadilhas já descobertas
- O HD-Player às vezes ignora cliques por PostMessage até receber mensagens de ativação (`Pointer.wake`); já tratado.
- Janela minimizada não é capturável. Maximizar SEMPRE pelo botão do próprio BlueStacks (`window.fit_to_screen`), nunca SW_MAXIMIZE. O usuário pode estar jogando junto: checar a tela antes de agir.
- Tela desconhecida NUNCA reinicia o jogo (só crash/ANR/mesmo erro repetido). Popup com palavra de gasto (`SPEND_HINTS`) = não tocar em nada.
- Recorte templates de frames ESTÁVEIS (3 frames iguais), nunca logo após transição: âncoras têm teste de brilho (popups escurecem o fundo).
- Ao EXPLORAR telas, use SEMPRE `ctx.click` (checa regiões proibidas), nunca `ctx.ptr.click`, e pare assim que a tela for conhecida/tiver botões.
  (Um loop exploratório com `ptr.click` tocou 2x no Insta-Achieve — estava desabilitado, nada aconteceu, mas foi sorte.)
- O **Summon** abre num banner PREMIUM cujo "10x" (500 gemas vermelhas) fica no MESMO lugar do 10x de Ryo. Só tocar em botões de
  invocar na tela `summon_ryo` com custo em MOEDA conferido no mesmo frame (ver `flows/summon_ryo.py` e DECISOES sessão 21).
- A tela de título tem o botão **Log out** (proibido). Deslogado = parar e avisar (nunca logar sozinho).
- O jogo pode EMPILHAR telas se um botão for clicado várias vezes durante um atraso (voltar então repete a mesma tela). Por isso
  `click_and_confirm` não reclica se a tela já mudou. Clique uma vez e espere por condição.
- Fluxos novos: definir TITLE, DESCRIPTION, STEPS e STATUS no módulo (aparecem no menu) e um estado inicial que decide pela tela atual.

## Pendências atuais
Leia **docs/PENDENCIAS.md** antes de começar (próximos passos, bloqueios, decisões do usuário).

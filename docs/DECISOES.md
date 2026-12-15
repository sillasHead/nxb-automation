# NxB — decisões técnicas e limitações

Ambiente validado: Windows 11, Python 3.12, BlueStacks 5.22.296 (instância `Pie64`, 1600x900 @240dpi, ADB desativado,
renderer `vlcn`/`aga`), monitor 1920x1080, janela maximizada (render 1570x883).

## Captura — escolha: `PrintWindow(PW_RENDERFULLCONTENT)` no HWND filho `BlueStacksApp`
| Método | Resultado medido |
|---|---|
| PrintWindow (render child) | ~27 ms/frame, imagem exata do jogo (sem moldura/anúncios), **funciona com a janela coberta**, falha minimizada |
| WGC (windows-capture) | ~37 fps, funciona coberta; só aceita a janela de topo (inclui barra, anúncios e laterais → precisa recortar), falha no HWND filho |
| mss / DXcam | capturam a tela: **mostram o que estiver por cima** da janela → descartados |

Frames são normalizados para 1600x900 (resolução nativa do Android) → templates e coordenadas independem do tamanho da janela.
WGC fica como plano B (requer janela não minimizada e crop).

## Entrada — escolha: `PostMessage` (WM_MOUSEMOVE/LBUTTONDOWN/UP) no HWND filho `HD-Player`
- Não move o cursor, não altera foreground, funciona com a janela 100% coberta (60/60 e 20/20 cliques confirmados).
- Coordenadas do client do `HD-Player` (= área do render), convertidas de coordenadas canônicas 1600x900.
- **Limitação observada**: em alguns momentos (parece ligado a ociosidade) o HD-Player ignora cliques. Mensagens
  `WM_ACTIVATE/NCACTIVATE/SETFOCUS + MOUSELEAVE + MOUSEMOVE` (`Pointer.wake`) o reativam. O código envia `wake()` após
  >15 s sem input e antes de cada retentativa; **todo clique deve ser confirmado visualmente** (`ctx.click_and_confirm`).
- Não testado: teclado (adicionar quando um fluxo precisar), múltiplas instâncias.

## Outras limitações
- Janela **minimizada** não pode ser capturada (o fluxo falha com erro claro). Pode estar coberta ou em segundo plano.
- Handles mudam a cada abertura do BlueStacks → resolvidos dinamicamente (`nxb/window.py`).
- Anúncios do BlueStacks alteram só a moldura, nunca o frame normalizado.
- OCR: não instalado ainda. Candidato: RapidOCR (ONNX, leve, offline); EasyOCR existe no sistema mas é pesado (torch).
  Para números de fonte fixa do jogo, template matching por dígito costuma ser mais rápido e preciso.

## Arquitetura
```
nxb/window.py   localiza HWNDs        nxb/capture.py  PrintWindow -> frame 1600x900
nxb/inputs.py   click/drag/wake       nxb/vision.py   template matching, ROI, changed()
nxb/engine.py   Ctx + Flow (máquina de estados) + run_flow (logs, stats, screenshot de falha)
nxb/control.py  Ctrl+Alt+P pausa/retoma, Ctrl+Alt+S para (RegisterHotKey), Ctrl+C
nxb/safety.py   PremiumGate: ctx.premium("motivo") bloqueia por padrão (--allow-premium libera)
flows/          um módulo por fluxo: classe Flow com métodos state_<nome>(ctx) -> próximo estado | None
assets/templates/  PNGs 1600x900-nativos        logs/  nxb.log, stats.jsonl, failures/
```
CLI: `python -m nxb doctor | snap [--roi X Y W H] | template NOME X Y W H | click X Y | run FLUXO`
(use `.venv\Scripts\python`). Erros num estado: screenshot em `logs/failures`, até 3 tentativas, depois aborta.

## Defesas de partida (preflight)
Ordem: `ensure_ready` (nxb/window.py) → `ensure_game` (nxb/guard.py), chamados por `run_flow` antes de qualquer fluxo.
1. BlueStacks fechado → log claro, exit code 2, nenhum clique. Minimizado → restaura e maximiza.
2. Identificação do jogo (sem ADB): tela atual casa com uma tela conhecida (`nxb/screens.py`)? Senão, abre "apps recentes"
   (botão da moldura do BlueStacks, clicado via PostMessage na janela de topo, x=593,y=17 @96dpi) e procura o card
   **"NxB NV: Reborn"** (template `recents_nxb`); se achar, toca nele e volta ao jogo. Se não achar → exit code 2.
- Ainda NÃO implementado: abrir o jogo a partir da home do BlueStacks quando ele não está nos recentes (precisa ser ensinado).
- A lista de recentes pode ter outra ordem/outros apps (Store, Chrome...): o card é localizado por template, sem ROI fixa.
- Os botões da moldura (Home x=561, Recentes x=593) funcionam em segundo plano e dependem de a janela estar maximizada.

## Navegação pela Home do BlueStacks (substitui o card nos recentes)
`nxb/guard.py`: Home (moldura x=561,y=17) → ícone "NxB NV: Reborn" (template `bs_icon_nxb`, sem ROI) → aguarda tela conhecida.
Serve tanto para voltar ao jogo quanto para abri-lo quando fechado. `restart_game`: recentes → CLEAR ALL → Home → ícone.
Validado: reinício completo em ~5 s até a tela de título, que então espera "Touch Start" (ainda não ensinado).
Durante o carregamento, `logs/launch/` guarda capturas periódicas das telas intermediárias.

## Telas e segurança de clique (`nxb/screens.py`)
- Telas = âncoras estáticas (nunca personagem/número). Registradas: notice, title, home; sistema: bs_home, recents.
- `Screen.forbidden`: regiões onde `ctx.click` recusa clicar (ForbiddenClick, exit 3). Ex.: "Log out" na tela de título.

## Recuperação de tela desconhecida (`nxb/recovery.py`, acionada pelo Flow após erro em tela não reconhecida)
1. registra screenshot + texto OCR em `logs/unknown/` (insumo para ensinarmos a tela);
2. se o texto contém indício de erro e há botão da whitelist (ok/close/retry/...), toca nele — palavras de `NEVER_CLICK`
   (logout, buy, summon...) nunca; 3. volta pela Home do BlueStacks; 4. reinicia o jogo só se `Flow.allow_restart=True`;
5. senão levanta `Unrecoverable`. As listas de palavras são conservadoras e crescem conforme você me ensinar as mensagens reais.
OCR: RapidOCR (ONNX, offline), ~2 s para carregar, ~1 s/frame; o texto sai sem espaços (comparação normalizada).

## Estado atual do fluxo `start` e amostras
- Validado: title → Touch Start (800,852) → loading ("NOW LOADING", âncora = rótulo) → home. ~9 s.
- `assets/samples/erro_503_irmao.png`: erro real ("Battle could not start", 503 storage_busy). O jogo dele está parcialmente em PT-BR
  ("Tentar novamente") → listas de botões/palavras de erro são bilíngues e priorizadas (o "OK" da tela de fundo perde para "Tentar novamente").
- Tela de login (deslogado): se o OCR achar "discord" sem "signed in" numa tela desconhecida, o script ENCERRA com mensagem clara
  (nunca tenta logar sozinho).
- Overlay de teclado do BlueStacks (WASD) é uma janela separada: não entra na captura do render nem interfere nos cliques por PostMessage.

## Mapa de telas aprendido (sessão 2)
- **home** → botão Mission (1245,350) → **mission_hub**: abas Recommended/Regular/Event/Special/Enhance (mesma barra y≈177).
  Posição dos cards MUDA por aba/evento; cards têm faixas variáveis (COMPLETE!, Currently unavailable, "NDay Nhr Remaining").
  Regular rola na horizontal; Special pode estar vazia ("There are currently no missions available").
  Roundup Mission: Recommended (3º card) e Event (2º). Localizado por template do título (`roundup_title`, score ≥0.98 nas duas abas).
- card Roundup → **stage_list** (genérica): "[Once-a-Day] Stage 1" (3♥), "Stage 1" (3♥), "Stage 2" (5♥), "Stage 3" (10♥)…;
  botões Ticket Achieve / Insta-Achieve / **Next**. Nada além de navegação foi clicado.
- Hambúrguer (1545,50) → **menu_open**: grade 3x3 (Village, Home, Summon, Profile, Shop, Shinobi, Settings, Guilds, Mission). Home leva à inicial.
- `nxb/nav.py:go_home`: hambúrguer→Home (principal), seta de voltar (alternativa). Validado de menu_open, mission_hub, stage_list.
- A home alterna um carrossel (Roundup Mission é um slide); rota alternativa, a ser ensinada (o carrossel pode mudar/perder o Roundup).

## Mudança de UI e latência
- `identify` registra "Possível mudança de UI" + screenshot em `logs/drift/` quando uma tela casa só parcialmente (≥ metade das âncoras).
  Telas com âncora de estado variável usam `min_match` (ex.: mission_hub = 4 de 5 abas).
- `click_and_confirm` mede a latência real de cada resposta (`confirm_s_max` nas estatísticas, DEBUG por clique) para calibrarmos timeouts.

## Sessão 3
- Home: botão "Menu" (1503,40) substitui o hambúrguer e abre o mesmo menu 3x3 (`menu_open`). Em telas internas o hambúrguer fica em (1545,50).
- Collecting Resources (home, rótulo inferior): Chakra / Ryo / LP(corações, "1 LP every 01:30", Stored LP 120/120). Accept fica cinza quando
  o recurso está cheio (ex.: corações 33/33). Registrada como tela `collecting`.
- Lista de estágios Roundup (ordem): [Once-a-Day] Stage 1 (3♥), Stage 1 (3♥), Stage 2 (5♥), Stage 3 (10♥), ..., Super Difficulty [Shura 1] 14000 (3♥),
  [Shura 2] 18000 (3♥), **[Shura EX] 26000 (3♥)**, último da lista (rolar). Arrastar por PostMessage rola a lista em segundo plano.
- Segurança: `HUD_FORBIDDEN` bloqueia os "+" de coração e de gema vermelha em todas as telas com HUD; Ticket/Insta-Achieve proibidos em stage_list.
- Humanização leve: `ctx.click_match` (ponto gaussiano dentro do botão), hold aleatório 50–150 ms, `ctx.pause()` entre ações. Não simulamos
  trajetória de mouse (o jogo recebe toques). O maior risco de padrão é servidor: cadência idêntica e sessões contínuas 24/7.

## Sessão 4
- Home: banner do carrossel "Roundup Mission" (template `home_roundup_banner`, clique ~ (1345,155)) -> stage_list direto, com "[Once-a-Day] Stage 1" selecionado.
- stage_list: rolar com `ptr.drag(400,650,400,150)`; estágio escolhido por template `stage_shura_ex` (score 1.0); linha selecionada = borda verde;
  painel direito mostra estrelas/drops do estágio. **Next** leva a `squad_select` e NÃO gasta corações (33/33 antes e depois).
- squad_select ("Choose shinobi to deploy"): 4 shinobis com POW (variam por conta), Rations (2 slots +), botão **OK com custo (♥3)** = inicia batalha,
  "Change Squad". Âncoras: título, Rations, Change Squad. OK é proibido com tag "hearts" (liberável por Flow via ctx.allow).
  (O print de erro 503 do irmão é exatamente sobre esta tela: "Battle could not start".)
- recover_lp: "Choose how to fully recover LP": [LP item x1] [Shinobite x1], fecha no X (1395,115). Ambos proibidos.
- Proibições com tag: `(x,y,w,h)` sempre; `(x,y,w,h,"hearts")` só se `ctx.allow` contém a tag. Premium nunca é liberável por tag.
- `click_and_confirm`: se a tela mudou sem a confirmação esperada, não reclica (evita empilhar telas).

## Sessão 5 — defesas de travamento/crash
- Camadas: (1) paciência: espera por condição + `timeout_scale` adaptativo (1x–4x); (2) por estado: erro -> até 3 tentativas -> `recover`
  (OCR de mensagens; Home+ícone); (3) `GameLeft`: Home/recentes do BlueStacks visível durante um fluxo = jogo fechou/crashou -> `open_game`
  (Home+ícone) e retomada em `Flow.start` (estados iniciais devem ser idempotentes; máx. 3 por hora); (4) `restart_game` (CLEAR ALL + ícone) só
  como último recurso (`allow_restart`); (5) desistir com screenshot e código de saída.
- Android "não responde/parou" detectado por OCR -> fecha e reinicia. Manutenção do servidor -> `wait_maintenance` (sem loops de reinício).
- Bug do launcher: clique sem hover prévio é ignorado (descoberto ao reabrir o jogo): `Pointer.click` agora faz move -> pausa -> press.
- `python -m nxb record --every N --max S`: grava frames reduzidos + folhas de contato (revisão barata em tokens: ~1 imagem por 16 frames).

## Sessão 6 — interrupção, reinício e cenários de falha
- **Princípio: a TELA é a fonte da verdade.** Ao iniciar (inclusive após Ctrl+C, queda do script, reinício do PC) o script nunca retoma "às cegas" de um estado
  salvo: `ensure_game` descobre a tela atual e o fluxo escolhe o estado a partir dela (cada Flow deve ter um estado inicial `identify` com um mapa
  tela -> estado, idempotente). `logs/run_state.json` guarda só diagnóstico (fluxo, estado, estatísticas, `clean_exit`); se a execução anterior não
  terminou limpa, o script avisa no log e segue pela tela.
- Trava de instância única (mutex do Windows `NxBAutomationSingleton`): segunda instância sai com código 4.
- Ctrl+C / parada: `Pointer.release()` solta um toque preso; `finally` grava estatísticas e libera a trava.
- Precisa de humano (código != 0): bipe + `logs/STATUS.txt`.
- BUG corrigido: a pausa de "hover" no `Pointer.click` não estava aplicada (edição que não casou). Medido: o launcher do BlueStacks ignora clique sem
  hover; toque > ~0.4 s vira long-press e falha; `wake()` não deve ser usado fora do jogo; `open_game` reabre a Home se o ícone não responder.

## Sessão 7 — pós-atualização, popups de login e brilho
- Boot real: título -> Touch Start -> "Loading your saved progress" ("Cancel connection" proibido) -> título -> Touch Start -> download de
  recursos (às vezes) -> NOW LOADING -> home -> POPUPS em sequência DEPOIS da home: Consecutive Login Bonus, Monthly Login Bonus,
  "Thanks For Everything! Login Bonus", Featured Reward, "Login Bonus! Log In Every Day...", Notice, Defense Results (ataques à base offline, fecha no OK).
- `start.state_wait_unknown`: lê o texto (OCR) já; popup de bônus/recompensa sem palavras de compra -> toca no título; se o título continuar,
  toca num botão seguro escrito (OK/Close); sucesso = o TÍTULO sumiu (popups são animados, "a imagem mudou" não serve). Máx. 2 tentativas.
- `start.state_home_settle`: só termina com a home estável ~6 s (os popups aparecem depois dela).
- Âncora com teste de BRILHO (`screens.find`): razão região/template em [0.90, 1.12]. Popups escurecem o fundo (home sob popup: 0.82–0.89,
  margem estreita). Templates devem ser recortados de frames ESTÁVEIS: um recorte feito no clarão de uma transição quebrou o reconhecimento
  da home e causou 4 reinícios do jogo. Agora a recuperação NÃO reinicia o jogo se a HUD do jogo está visível (é problema de reconhecimento).

## Sessão 8 — idioma português e política de reinício
- Jogo do usuário agora em **Português Brasileiro** (Settings > Game Settings > Language > "Português Brasileiro" > OK > "Restart the game to
  apply" > reiniciar). A tradução é PARCIAL: título/"Touch Start"/"NOW LOADING", menu 3x3, cards de missão e "Insta-Achieve" seguem em inglês.
  Mudou: Avisos (Notice), Coleta de recursos, Recupere LP, abas Recomendado/Regular/Evento/Especial/Melhorar, "Próximo", "O bilhete chegou."
  (= Ticket Achieve), "Informação do Estágio", "Super dificuldade EX]" (a tradução perdeu o "[Shura"), "Escolha shinobi para implantar.",
  "Rações", "Troque de Esquadrão.". O print do irmão (Rações/Troque de Esquadrão) era o jogo em PT, não o overlay de teclas.
- Variantes por idioma: `Screen.alt` (conjuntos alternativos de âncoras); templates com texto em `assets/templates/pt/`; nos fluxos use
  `vision.find_any(frame, nome)` (procura em inglês e em pt). Corpus de auditoria com frames PT (17 frames, 0 divergências).
- **Tela desconhecida nunca reinicia o jogo** (causou vários reinícios indevidos): a recuperação tenta só o seguro e, se não resolver, PARA
  pedindo que a tela seja ensinada. Reinício só para crash/ANR e para o mesmo erro repetido.
- `recovery.SPEND_HINTS`: se o texto de um popup tiver qualquer palavra de gasto (shinobite, buy, purchase, use, confirm, exchange, comprar,
  usar, trocar...), NENHUM botão é tocado automaticamente, nem "OK". Vale para popups de recompensa e mensagens de erro.
- Collecting Resources agora mostra "1 LP cada 01:00" (antes 01:30): valores do jogo mudam com updates/level; ler, não fixar.

## Sessão 8b — primeira batalha (Roundup, Shura EX, 3♥) — VITÓRIA
- Sequência: squad_select -> OK(♥3) -> animação (portão da vila) -> NOW LOADING (~11 s, tela `loading`) -> `battle` (~18 s após OK).
- Batalha: tempo no topo (contagem regressiva, começa ~291-300 s), HP/chakra do líder, 4 ninjas à esquerda, joystick, golpes/jutsus,
  pausa (■). Botão inferior "Manual" -> tocar -> "Auto" (templates battle_manual/battle_auto; estado lido por OCR). Personagens parados em Manual.
  Contador de chama "4/4" -> "0/4" = inimigos fortes/ondas restantes ("Um poderoso inimigo apareceu!").
- Vitória em 135,2 s (objetivo: vencer em até 150 s): "Concluído" -> personagens -> `result` (Result, Tempo livre, EXP obtida, Nível,
  objetivos COMPLETE!, "Touch") -> toque -> `result` com drops (ex.: x43000, "Touch") -> toque -> volta à stage_list COM o Shura EX selecionado.
- Corações: 33 -> 30 após OK; HUD mostra contagem até o próximo coração (~3 min/coração observado: 03:04 -> 02:45...).
- Derrota: ainda não observada (tela desconhecida).
- Empilhamento de telas (Recover LP, rajada de 6 toques): NÃO reproduziu após o update (abriu 1 vez, fechou com 1 X).

## Sessão 9 — explicações do usuário, empilhamento real, farm
- Batalha (explicação do usuário): o contador de chama (ex.: 4/4) = inimigos que são PERSONAGENS do jogo (não os genéricos), no máximo 4.
  Derrotados os 4, o portão do último andar abre por completo e dá para entrar sem levar dano (portão parcialmente aberto causa dano ao
  atravessar; fechado, não deixa passar). Em cada andar as saídas ficam bloqueadas até derrotar todos os inimigos.
- EMPILHAMENTO reproduzido no "+" da GEMA: 6 toques rápidos abriram a LOJA 6x (6 setas de voltar para sair). Hambúrguer -> Home limpa a
  pilha inteira de uma vez (go_home já usa esse caminho). Tela `shop` registrada com TODO o conteúdo proibido.
- Outro app aberto no BlueStacks (Google Play): o script volta ao jogo pela Home do BlueStacks + ícone (testado).
- `start` agora volta à home a partir de telas internas e espera batalhas em andamento terminarem.
- OCR de números pequenos: `ocr.read(..., scale=2.5)`. Corações do HUD em (465,20,135,48): sem ampliar, "31/33" virava "31/3"+"/33".
- Fluxo `roundup_shura_ex` (config.toml [farm]): decide pela tela; Próximo -> confere corações -> OK (único ponto com allow hearts) ->
  garante Auto (OCR do botão) e reconfere a cada 30 s -> Result conta vitória -> toques -> repete; sem corações: aceita LP armazenado
  (Coleta de recursos, grátis) e/ou espera; tela desconhecida no fim da batalha = provável derrota -> para com screenshot.
- 1º farm (3 rodadas): 3 VITÓRIAS, 0 derrotas, ~8 min (≈2 min por batalha + navegação). Corações 33 -> 24/25; "Aceite +8" do LP
  armazenado devolveu 33/33 (botão verde = habilitado quando falta coração; o HUD leva alguns segundos para atualizar).

## Sessão 10 — travamentos, Auto, custos por fluxo, economia de corações
- BlueStacks travado: `IsHungAppWindow` (janela "Não respondendo") por > travado_segundos -> para com mensagem (BlueStacksNotRunning, código 2).
  Batalha com imagem idêntica por > travado_segundos -> erro "batalha congelada". Fechar/reabrir o BlueStacks automaticamente: NÃO (por ora).
- Auto: `_ensure_auto` lê o botão (OCR), toca e CONFIRMA; até 3 tentativas com wake; reconfere a cada 30 s.
- Auto parado: contador de inimigos (OCR em (960,65,110,55) ampliado, ex. "3/4") sem mudar por auto_parado_segundos (exceto "0/4") ->
  Manual -> direcional (cima, direita, baixo, esquerda, 1,5 s cada; `Pointer.hold_drag`) -> Auto. Sugestão do usuário. NÃO testado ao vivo.
- Custos por fluxo: config.toml [fluxo.<nome>] custo_coracoes (0 = fluxo sem corações: sem checagem nem coleta de LP), rodadas etc.;
  `config.flow_get(fluxo, chave)` cai para [farm] quando o fluxo não define.
- Medições (1º farm): ~153 s por rodada (início a início) => ~23,5 rodadas/h => ~70 corações/h. Regeneração natural estimada ~1 a cada
  5 min (12/h; a confirmar). LP armazenado: +1/min (60/h), teto 130. Cada visita à Coleta registra em logs/lp_medicoes.jsonl.

## Sessão 11 — derrota
- DERROTA (personagem fraco: Boruto, 1100 HP, sozinho): morreu em ~7 s (mancha de tinta). O jogo mostra a MESMA tela "Result" (com as
  estrelas/"COMPLETE!" ANTIGAS do estágio) -> não serve para saber o resultado. Discriminador: vitória tem "EXP obtida"/"Nível do jogador"
  (+ uma 2ª tela de drops); derrota não (só "Tempo livre"). `Flow.is_victory` (OCR). Corações são gastos mesmo na derrota.
  Tempo esgotado ainda não observado (o personagem morreu antes).
- Variante da tela Result com fundo do cenário da batalha (`result_title_b`/`result_touch_b`): os recortes antigos tinham fundo de madeira.
- BUG corrigido: começando na seleção de squad, o farm tocava OK sem saber de qual estágio era o squad. Agora volta à lista e escolhe o
  Shura EX antes de gastar (`stage_ok`).
- Congelamento fora da batalha: `click_and_confirm` levanta GameFrozen se os toques não mudam NADA na imagem por travado_segundos -> para.
- `direcional_segundos` configurável (destravamento do Auto).

## Sessão 12 — Auto parado, 503, limites diários
- AUTO PARADO observado ao vivo (Ninja Card Evolution, mapa SEM contador de inimigos — só inimigos genéricos): personagens parados ~3 min
  com Auto ligado. Detecção por contador falhou (mapa sem contador). Nova detecção: CENTRO da tela (y130-660, x400-1200) com diferença
  média < 2 entre amostras de 3 s por auto_parado_segundos (20 s). Medido: lutando 15-90; parado 0,2-1,5. Destravamento (Manual ->
  direcional 4 direções -> Auto) aplicado ao vivo e FUNCIONOU (voltou a lutar, venceu com 27 s restantes).
- Erro "Battle could not start — 503 storage_busy" (mesmo do print do irmão): tela `battle_error`, corações NÃO são gastos; o fluxo espera
  5-15 s e toca "Tentar novamente" (até 5x, config [farm]).
- Derrota: o jogo mostra "Failed" por instantes antes do Result (informação do usuário); a detecção usa a ausência de EXP no Result.
- Incidente: um `run` interrompido pela interface continuou rodando em segundo plano (processo órfão) em paralelo com comandos manuais.
  Sempre conferir processos python após interrupções (a trava de instância única não cobre scripts ad hoc).

## Sessão 13
- Destravamento configurável: destravar_modo "circulo" (uma volta no direcional, padrão) ou "direcoes"; destravar_segundos;
  destravar_max_por_batalha (3): passou disso = personagem não responde (bug relatado pelo irmão) -> restart_game (se permitido).
- 503 testado ao vivo: reapareceu na 1ª nova tentativa, 2ª funcionou. Cada tentativa agora só conta depois de o popup fechar.
- Cálculo 20♥ vs 3♥ (recompensa 2-3R vs R): por coração o de 3♥ rende 2,2-3,3x mais. Farm contínuo (corações são o gargalo:
  ~72/h de oferta vs ~70/h de consumo) -> só 3♥. Sessão curta com corações sobrando (33 + 130 armazenados) -> misturar 20♥ rende mais
  por HORA. Regra proposta: usar 20♥ só com excedente que não seria gasto na sessão. Depende da duração da batalha de 20♥ (não medida).
- 1º teste do Estágio 4 (20♥, POW 8900, drops x12000/x20000): DERROTA por TEMPO ESGOTADO (300,0 s; objetivo "Win Within 240 Seconds").
  Result igual ao da derrota (sem EXP), "Tempo livre 300.0s". Nenhum destravamento disparou (personagens se movendo). Causa não observada
  (sem gravação): time fraco para o estágio? Auto preso em portão? -> próximo teste COM gravação. Amostra: assets/samples/derrota_tempo_esgotado_300s.png.
- Restart do jogo (restart_game) FECHA o app (recentes -> CLEAR ALL) e abre de novo pelo ícone; não é só "Home + voltar".
- Outros eventos podem ter batalhas de tipo diferente (sem esse HUD/campo): um fluxo novo de outro tipo de batalha exige rever battle/result.

## Sessão 14
- "Failed" (derrota) visto ao vivo: ~1 s antes do Result (2 frames a 0,4 s). Template `failed_text` (recortado de frame reduzido); `after_battle`
  agora amostra a cada 0,4 s e marca derrota se o vir (reforço da regra "sem EXP").
- Ultimate: botão abaixo do "+" (ROI 1400,420,200,240). Pronta = desenho completo (template battle_ult_ready, score 0,88-1,0);
  carregando = cinza/parcial (0,61). Usada só no andar final (contador de inimigos "0/N") — config usar_ultimate. NÃO testada ao vivo.
- Custo do estágio > máximo de corações: para com mensagem. O máximo (x/MAX) é relido a cada rodada (level up atualiza sozinho).
- Ideia do usuário (NÃO implementada): usar a 1ª skill (dash) logo ANTES de entrar no andar final, para entrar atacando e aplicar debuffs
  antes do boss se bufar (o boss se curando por RNG causa derrotas). Precisa detectar "portão do andar final aberto/prestes a entrar".

## Sessão 15 — linha do tempo da batalha, Auto preso no Shura EX
- logs/battle_events.jsonl: eventos com tempo (inimigos x/4, target_aparece/some, ultimate, sem_progresso, fim).
  Shura EX, rodada 1: 4/4 em 0,8 s; 3/4 18,9; 2/4 38,8; 1/4 57,4; 0/4 76,5; TARGET do chefe 87,7 s => ~11 s entre 0/4 e o chefe
  (dado para o DASH antes do andar final). Rodada 2: 0/4 em 68 s e o Auto ficou PRESO (batendo numa barreira roxa, com números de dano
  na tela — por isso a detecção por movimento NÃO disparou).
- Nova detecção (mapas com contador): sem PROGRESSO (contador, TARGET e vida do alvo inalterados) por sem_progresso_segundos (30) ->
  destrava. Vida do alvo = fração verde da barra (y60-74, x1105-1415). Destravamento em círculo aplicado ao vivo: chegou ao chefe em
  ~9 s e a vida dele começou a cair.
- Ultimate DESLIGADA por padrão: usada na hora errada (0/4 antes do chefe aparecer) e o template "pronta" casa 0,78-0,90 mesmo com
  carga incompleta (o contorno é igual). Usuário: dano baixo; talvez rever em updates.

## Sessão 16 — dash, chakra, verificação pendente
- DASH = a skill MAIS BAIXA do grupo (1220,815) — o usuário chama de "primeira"; eu tinha usado a mais alta (1355,535), errado.
  Momento: mediana do intervalo "0/N -> TARGET do chefe" (aprendido de battle_events.jsonl; medido 5,9/7,4/8,4/11,2 s) menos
  dash_antecedencia_s (2,5); RESERVA: se o chefe aparecer antes, dash na hora. Batalhas retomadas no meio (0/N < 30 s) são ignoradas.
- Chakra (barra azul y98-107 x194-414) entra no sinal de progresso: no Auto ele usa skills sempre que luta; parado, o chakra não muda.
- Ultimate (usuário): a carga é um "gráfico de pizza" preenchendo a imagem; pronta = imagem completa. Se reativar: medir a fração do
  círculo preenchida, e só com TARGET do chefe na tela.
- "Battle verification pending" (503 ao ENVIAR o resultado; "Your recording is saved... choose Retire"): tela battle_verification,
  fecha no X (Tentar novamente some e volta, segundo o usuário). Amostra assets/samples/battle_verification_pending.png.
- 2ª vez que um `run` interrompido pela interface continuou rodando: sempre matar processos "-I -" após interrupção.
- Reposicionamento no canto (baixo-direita, ideia do usuário), 3 rodadas, 3 vitórias: 0/4 -> canto leva ~9-10 s (3 s correndo +
  trocas de modo/OCR); canto -> chefe aparece em 2,9 / 1,6 / 1,4 s (consistente e curto: o canto fica junto da saída).
  Decisão: dash LOGO após o canto, ainda no Manual (virado para a saída), depois Auto. Falso "sem progresso" visto 1x (2/4, 30 s entre
  andares, chakra cheio) — inofensivo, mas observar.
- Correções após observação do usuário: (a) 0/4 era reconhecido tarde: loop ~1,5 s + reposicionamento lento (OCR do modo 0,8 s).
  Agora "0/" por template `enemies_zero` (2 ms, confirmado por OCR), loop de 0,2 s na fase 0/N->chefe, e o toque Manual sem OCR.
  (b) Diagonal no direcional vira uma direção só -> canto = SEQUÊNCIA de direções (dash_reposicionar = ["cima","esquerda"]).
  (c) O canto deve ser o do andar SEM saídas (no Shura EX: cima e esquerda); baixo-direita podia levar a outra passagem.
  As 3 vitórias com baixo-direita foram coincidência (usuário).
- config.local.toml (fora do GitHub) sobrescreve config.toml: personagem/posição de skill variam por pessoa (irmão).
  Modelo: config.local.exemplo.toml.

## Sessão 17
- Menu Shinobi (tela não ensinada, com cabeçalho do jogo): `screens.in_game_ui` -> volta à home pelo menu do jogo (não pelo BlueStacks).
- Teste com canto ["cima","esquerda"]: reação 0/4 -> canto ~5 s (3 s andando), dash 0,4 s depois. MAS o personagem ficou preso após
  o canto (sem progresso 25 s; chefe só ~45 s depois). Usuário: o direcional segue a VISÃO do jogo (mapa em diagonal); "cima" já anda
  na diagonal do mapa. Canto superior esquerdo do mapa = ["cima-direita", "cima-esquerda"] (ou só "cima").
- Falso "fim de batalha" em transição seguido de nova "batalha": agora é RETOMADA (não repete skill de início nem dash).
- Aprendizado do tempo do dash ignora batalhas com travamento entre 0/N e o chefe. Loop da batalha 0,5 s.

## Sessão 18 — telas desconhecidas e verificação pendente
- Recentes do BlueStacks: cards empilhados; o app que estava aberto é o card da FRENTE (mais embaixo). Tocar "Recentes" com os
  recentes já abertos INVERTE a ordem -> `guard.game_in_front` só checa quando abre a partir de um app.
- Tela desconhecida: (a) cabeçalho do jogo visível -> hambúrguer -> Home; (b) outro app na frente -> Home BS + ícone; (c) NxB na frente:
  texto com gasto/recompensa/bônus/evento -> PARA; senão fecha o jogo por completo e reabre UMA vez por tela; repetiu -> PARA.
  Toda tela desconhecida: print+texto em logs/unknown e uma linha em logs/telas_a_ensinar.txt.
- "Battle verification pending" (battle_not_finished) aparece também ao tocar OK na seleção de squad (o servidor não confirmou a
  batalha anterior); depois dele a seleção de squad fica com FUNDO PRETO (bug do jogo; variante de âncoras). Ação: "Tentar novamente"
  (re-confirma sem desistir) até 3x; se persistir, X e espera 60 s; >3 ciclos -> para. "Aposentadoria" (Retire) é proibido.
- Receita do usuário para a verificação pendente que volta: "Tentar novamente" -> se voltar, X e tentar a ação de novo (2 ciclos) ->
  fechar o jogo por completo e reabrir -> se ainda aparecer, parar. Implementado em state_close_verification.
- Verificação pendente, regra final (usuário): Tentar novamente/X (2 ciclos) -> reabrir o jogo (até verificacao_reinicios_antes_de_desistir)
  -> "Aposentadoria" UMA vez -> parar. Teste ao vivo de 2/12: após reabrir o jogo, o popup não voltou (Aposentadoria não foi necessária).
- Popups têm prioridade no reconhecimento (screens._POPUPS no início da ordem). Erro 503 na tela de título: `title_retry` ("Retry connection").
- CONFIRMADO pelo usuário (2/12): "Aposentadoria" -> "Retire battle?" -> Aposentadoria (verde) resolveu a verificação pendente
  persistente; a seleção de squad fica um tempo com fundo preto e depois a batalha inicia normalmente. É a solução de último recurso.
- Verificação pendente, regra FINAL: 2 ciclos "Tentar novamente"/X -> "Aposentadoria" + confirmação -> parar se persistir.
  Reabrir o jogo foi retirado (não resolve esse caso, segundo o usuário).
- Canto: o mapa tem inclinação dominante; "cima" precisa ir mais para a esquerda. dash_reposicionar_inclinacao_graus (-30) gira a
  direção e o zigue-zague.
- Zigue-zague (incl. -45°, ±45°, 3,5 s), 3 rodadas: canto -> chefe 5,6 e 4,9 s (consistente), sem travar; 1 rodada falhou em passar
  para Manual (agora não toca se o modo não for legível). Inclinação ajustada pelo usuário para -30° ±30°. Próximo: dash ~2,7 s após o canto.
- Pós-batalha com level up: Result -> "Level Up!" (Nível 14->15, Max LP 33->34; toque) -> "Fama" (Nível da Fama, +20 pts; OK) -> lista.
  Telas level_up e fame registradas (popups prioritários). Checagem dos recentes agora pelos X dos cards (texto da miniatura confundia).
- 1º sucesso completo do canto (usuário, -20° ±50°): foi ao canto certinho. 0/4 ainda ~2,6 s atrasado (fase rápida cobria só ~40% do
  tempo): janela da fase rápida 1 s -> 5 s (na fase 1/N a batalha não termina).
- A skill de velocidade torna variável o tempo canto -> chefe (efeito ativo ou não). Solução: skill_velocidade_no_canto (usa de novo após o
  canto) e aprendizado do tempo separado por "veloc" no evento reposicionado. As primeiras batalhas com o modo novo usam a reserva
  (chefe apareceu -> dash) até haver medições.
- Buff de velocidade (usuário): tem duração em segundos e o próprio Auto usa a skill; a duração pode aumentar com o nível da carta.
  O tempo do dash é aprendido SEPARADO pelo estado real do buff no canto (ícone do sapato, `_speed_buff`); mediana das últimas 12
  batalhas de cada caso (adapta-se a mudanças). Medido com buff: canto->chefe 5,4-8,3 s. Usuário viu o dash certo na última rodada.
- O buff pode acabar no trecho canto -> chefe: o script vigia o ícone do sapato e reativa a skill; se não conseguir (recarga), a batalha
  sai do aprendizado (evento buff_renovado ok=false).
- Farm de 10 (dash por tempo aprendido com buff): 7V/3D. Canto->chefe com buff: 5,1-9,3 s (maioria 5,9-7,3); dash 1-2 s antes do chefe.
  2 rodadas presas após o canto (46/52 s; destravou só após 30 s) = 2 das 3 derrotas. Novo: chefe_apos_canto_max_s (12) -> destrava na hora.
- Falso "sem progresso" no andar final (chefe com vida parada enquanto se cura/bufa): com alvo na tela, movimento no centro (>4) conta
  como progresso. Atalhos Ctrl+Alt+P/S são globais (RegisterHotKey).
- BUG GRAVE corrigido: TooManyLosses/Unrecoverable eram tratados como erro comum e o estado era repetido (o farm continuou após
  "3 derrotas seguidas"). Agora são paradas definitivas (testado: para na 1ª, código 2).
- Farm de 10 (2/12 tarde, antes dos últimos ajustes): 5V/4D + 1 perdida (reinício por travamento). Troca para Manual falhou 2x;
  "preso após canto" disparou 6x (parte falso, pela barra do chefe piscando — corrigido depois com _boss_seen).

## Sessão 19 — farm alternado e defesas de navegação
- Estágio 4: 4/4 vitórias (batalha ~48 s, rodada ~100 s). "Aceite" do LP enche só até o máximo. Drop lido por OCR (logs/drops.jsonl).
- Estoque de LP lido na Coleta por OCR binarizado + conferência pela fração da barra laranja (68/130 ≈ 0,50).
- farm_alternado: estoque >= estoque_alto -> Estágio 4; <= estoque_baixo -> Shura EX; Coleta conferida a cada N rodadas.
  Defesas: estágio de um modo não achado -> usa o outro; nenhum -> para (Unrecoverable). Coleta ilegível -> mantém o modo.
- Roundup não encontrada: tenta abas Evento/Recomendado, rola a aba Evento, banner da home; senão para com mensagem clara.

## Sessão 20 — interface gráfica (v1)
- Tkinter (vem com o Python, zero dependências novas). `NxB.bat` abre com `pythonw` (sem terminal).
- A janela NÃO roda o farm dentro dela: inicia `python -m nxb run <fluxo>` como processo separado (CREATE_NO_WINDOW; saída do
  console em `logs/farm_console.log`). Fechar/travar a janela não afeta o farm; farm iniciado pelo terminal/menu também aparece.
  "Está rodando?" = pid do `run_state.json` vivo, sem `clean_exit`, e com "nxb" na linha de comando (e não "gui").
- Status ao vivo: thread `heartbeat` em `run_flow` regrava `run_state.json` a cada 2 s (stats + `paused`); gravação atômica
  (.tmp + os.replace) com lock, porque a janela lê o arquivo a cada 1 s.
- Comandos: arquivo `logs/control_cmd.txt` com "pause"/"resume"/"stop", lido a cada 0,3 s por `Control._file_loop` e apagado
  (comando velho é apagado ao iniciar). Escolhido em vez de eventos nomeados do Windows: simples, depurável, funciona com o
  processo iniciado por qualquer caminho. Parar sem resposta em 30 s -> a janela oferece forçar o encerramento (psutil.kill).
- Configurações: só as principais (lista `SETTINGS`); gravadas em `config.local.toml` somente as que o usuário MUDOU (o resto
  continua seguindo o config.toml do GitHub). Chaves de skill vão para `[perfil.<ativo>]`, porque o perfil tem prioridade.
  O config.local.toml é reescrito pela janela (comentários manuais se perdem; o cabeçalho avisa).
- Novas estatísticas para o painel: `coracoes` (cada leitura do HUD) e `modo` (farm alternado).
- Revisão + teste ao vivo (2/12 ~18:30): Iniciar/Pausar/Retomar/Parar pela janela OK com farm real (saída limpa).
  Correções: o farm sai do "job" da janela (CREATE_BREAKAWAY_FROM_JOB + novo grupo) — matar a janela não derruba o farm (aconteceu
  no teste: o Git Bash matou a árvore); "parar" dado durante a abertura não se perde (o Control só descarta comando mais antigo
  que o próprio processo); farm que não inicia (código 4 = outra instância; erro de importação) aparece na faixa + console;
  painel relê a config; erro ao abrir a janela sem terminal -> mensagem + logs/gui_error.log.

## Sessão 21 — Ryo Summon 10x (fluxo `summon_ryo`)
- Caminho (usuário): home > Summon > aba **Outro** > **Ryo Summon** > 10x (10.000 Ryo; 1x = 1.000) > "Ryo Invoque. Usar Ryo para
  chamar?" (saldo antes -> depois, ícones de moeda) > Sim > resultado (~6 s: NOW LOADING + revelação) > [OK] / [Invoque novamente].
  OK volta ao Ryo Summon (aba Outro mantida). "Invoque novamente" abre a MESMA confirmação (medido ao vivo).
- PERIGO: o Summon abre no banner "Tempo Limitado" (premium) com "10x / 500 gemas vermelhas" EXATAMENTE onde fica o 10x de Ryo.
  Defesas: tela `summon` (qualquer aba) com TODOS os botões de invocar e "Troca." proibidos sempre; `summon_ryo` (título "Ryo
  Summon" + aba Outro ativa + custo "moeda 10000") com 1x sempre proibido e 10x só com `ctx.allow={"ryo"}`; no MESMO frame do
  toque: tela summon_ryo + template do custo (0,9; o premium dá 0,83) + template só da moeda (1,0; gema premium 0,63). A
  confirmação só é aceita com o texto "Usar Ryo para chamar?", moeda dos dois lados e saldo caindo EXATAMENTE 10.000 (OCR);
  senão fecha no X e PARA (Unrecoverable). Sim e "Invoque novamente" também com tag "ryo".
- `SUBSCREENS` (screens.py): tela específica que especializa uma genérica (summon_ryo -> summon). As duas casam; a específica vem
  antes no registro. O audit aceita esse par.
- Itens (nxb/summon_items.py): grade 2x5 fixa (x 250/525/800/1075/1350; y 268/543). Materiais (usuário, tela Materials): 6
  NÍVEIS por FORMATO (frasco nv.1 ×20, pepitas nv.2 ×15, pedra nv.3 ×10, cristais com base nv.4 ×5, cristal nv.5 ×3, cristal
  grande nv.6 — fora do Ryo Summon) e 5 CORES = famílias (amarelo, azul, verde, vermelho, roxo; Taxas de obtenção: OFE/DEF/BAL/
  TEC/SPT). Cor -> atributo pelo filtro "Atributos" do jogo (print do usuário): 攻 vermelho = Ataque, 防 amarelo = Defesa,
  技 azul = Técnica, 支 verde = Suporte, 万(能) roxo = Equilíbrio. Nomes: "Técnica nv.3". A interface mostra o ícone aprendido de
  cada item no quadro "Itens ganhos" (PNG de assets/summon_items reduzido à metade). Mais Chakra ×5000 (25%) e Pontos de habilidade ×500 (kunai, 15%).
  Reconhecimento: ícone colorido (TM ≥ 0,9) + matiz média circular (±7): frascos de cores diferentes casam 0,96 pelo formato, só
  a cor os separa. Ícone novo: nível pelo FORMATO de um item conhecido (cinza ≥ 0,8; mesmo nível 0,95-0,99, outro < 0,5); OCR
  da quantidade só se o formato for inédito (ele erra: "×1"+"0", "LX", "×500" lido "×5"). Nome = "<Atributo> nv.N".
- Paradas: lotes pedidos (Rodadas), Ryo − 10.000 < `ryo_minimo`, chakra a < 50.000 de `chakra_maximo` (OCR binarizado do HUD;
  erra ±poucos, o "7" sai "/"). Teste ao vivo: 2 lotes OK (570.845 -> 550.845 Ryo). logs/summon.jsonl = itens por lote.
- Exibição: o recorte de reconhecimento corta a moldura (feio na interface). Guardado à parte o quadro inteiro (120x120, com o
  número do jogo). Apagar o número com inpaint deixou fantasmas/borrões: descartado.

## Sessão 22 — dash na interface
- Aba Configurações: grupo "Dash (experimental)": correr para o canto (Shura EX; lista de direções -> a interface mostra/grava a
  1ª, "desligado" = []), usar dash antes do andar final, botão do dash, antecedência (float, passo 0,5). Tipos novos em SETTINGS:
  float e "dir".
- Opções do canto/dash agora valem POR ESTÁGIO (`Flow._dcfg`): [fluxo.<stage_key>] primeiro (ex.: roundup_shura_ex), depois
  [fluxo.<fluxo>]/[farm]. Antes, o farm alternado lia [fluxo.farm_alternado] e o canto ficava sempre desligado nele; no Estágio 4
  (outro mapa) continua desligado.
- "Ver o caminho de telas" abre uma janelinha (expandido no painel, empurrava Iniciar/Pausar/Parar para fora da tela).
- Farm alternado com estoque_alto = 70 (usuário, 2/12 22:35): entrou no Estágio 4 com estoque 79; 2 derrotas em 4 rodadas de 20♥.

## Sessão 23 — limite diário, tela "sem tentativas" e ROTAS
- Estágios "[Once-a-Day] Stage N (r/t)": r/t = RESTANTES/total. Ao esgotar, a linha SOME da lista e a marcação pula para outro
  estágio (o padrão). Quando a missão inteira esgota, o jogo SAI dela e mostra sobre a tela inicial "Missões — There are no
  attempts remaining today." [OK][X] (tela `mission_no_attempts`); tocar no card de uma missão esgotada abre o mesmo aviso sobre o
  hub. Fluxos de farm: popup tratado como interrupção -> fecha e ENCERRA ("Parei: a missão não tem mais tentativas hoje").
- "Repetir o estágio selecionado": lê a linha marcada (borda verde: nº do Stage + POW alvo) no início e confere ANTES de cada
  rodada (relê 1x); se mudou e não conseguir remarcar -> encerra sem gastar em outro estágio. (Antes ele continuaria no estágio que
  ficou marcado — gastaria corações no estágio errado.)
- O menu ☰ NÃO tem a Coleta (Village, Home, Summon, Profile, Shop, Shinobi, Settings, Guilds, Mission): ir à Coleta sempre sai da
  missão. Daí as ROTAS (nxb/rotas.py): aba pelo texto (OCR) -> card pela frase em texto comum embaixo dele (OCR lê; o nome em arte
  às vezes) -> título da missão conferido na lista -> linha do estágio por nº + POW -> borda verde conferida. Aprendida sozinha
  quando o Repetir precisa sair (sem corações): 1ª passada tenta os 3 cards de texto mais parecido com o título; 2ª entra em todos
  (pula Attack Mission). Testado ao vivo: aprender (48 s), seguir e marcar o Stage 2 da Ninja Card Evolution.
- Sem corações no Repetir: com rota -> Coleta (aceita LP) -> volta pela rota -> remarca o estágio. Rota impossível -> para.
- Medido: máximos de chakra e Ryo agora 1.500.000; estoque de LP da Coleta até 140. Ninjutsu Missão de reforço Stage 2 (6♥, POW
  20000): 2 NJ Synth + chakra ×100.000 + Ryo ×100.000.
- Summon parou à toa no 8º de 100 lotes (2/12 23:36): o OCR do chakra leu ~931 mil com 465 mil na tela -> "subiu -465.532 de
  15.000" -> "chakra cheio". Agora: leitura do chakra só vale com 2 leituras iguais; "cheio" exige ganho entre 0 e 80% do esperado
  E chakra >= 90% do máximo; diferença negativa/absurda = leitura incerta (segue).
- Interface: aba Arquivos > "Caminhos aprendidos" mostra as rotas (rotas.local.json) por escrito; cartões da lista compactados.
- Caminhos aprendidos: geridos na própria interface (um bloco por caminho + botão Esquecer com confirmação).
- Itens ganhos: área com barra de rolagem (e roda do mouse); ocupa 2/3 da altura livre, a Atividade recente 1/3.
- Summon mais rápido (3/12): resultado -> Invoque novamente levava ~5-6 s por OCR repetido (Ryo 1,1 s; chakra 4x 0,8 s;
  identify 0,5 s por espera). Agora: Ryo vem da confirmação (conferido), chakra 1 leitura por lote (2 só perto do máximo),
  esperas por tela via screens.is_screen (~20 ms); identify completo continua antes de cada toque que gasta.
- Interface com instância única (3/12): mutex Local\NxB_Automation_GUI; abrir de novo só traz a janela existente para frente.

## Sessão 24 — custo real do estágio e "Não é suficiente LP"
- Bug (3/12 01:28): Repetir com custo_coracoes = 3 num estágio de 12♥ e 8 corações -> tocou OK -> o jogo mostrou "Não é suficiente
  LP. This mission needs 12 LP. Current LP: 8" [Recupere LP][X] (nada gasto). "Recupere LP" leva à recuperação PAGA.
- Correções: (1) todos os fluxos de farm leem o custo REAL no botão OK do squad ("♥ 12", OCR) antes de tocar e usam o real;
  corações insuficientes -> voltam à lista e tratam a falta. (2) Tela `not_enough_lp`: fecha só no X ("Recupere LP" proibido
  sempre), aprende o custo pelo texto ("needs N LP"). (3) SPEND_HINTS ganhou recupere/recover/recuperar.
- Repetir: começando fora da lista (ex.: sobre o aviso), lê missão/estágio quando volta à lista; POW com a letra do rank grudada
  ("D9500") agora reconhecido (rotas.pow_digits).
- Teste ao vivo do caminho completo: custo 12 lido -> não tocou OK -> Coleta (9 -> 41♥) -> rota de volta (16 s) -> Stage 3
  remarcado. Estoque de LP da Coleta agora vai até 170.
- Interface (3/12): Repetir mostra no cartão de Iniciar para onde vai se o jogo não estiver numa lista (última missão do caminho
  aprendido); painel mostra 'Missão' (título · Stage). Coluna da esquerda rolável; Iniciar acima da descrição; roda do mouse
  rola a área embaixo do cursor (App._wheel).
- Destravamento mais rápido (3/12, pedido do usuário: ~15 s): Auto parado medido a cada 1,5 s (era 3) com limite 6 s (era 10);
  sem progresso 20 s (era 30). Os dois na aba Configurações > Batalha. Se aparecer destravamento à toa, subir esses valores.
- Repetir (3/12): a missão/estágio em que ele é iniciado vira a ÚLTIMA na hora (rota parcial: aba/card = None, 'a aprender');
  o caminho é aprendido quando precisar (Coleta ou início fora da lista). Não é preciso Esquecer para trocar de missão.
- Dash (3/12): aprendizado do momento separado só por MISSÃO/estágio (antes: fluxo + estágio). O alternado no Shura EX usa as
  medições do fluxo solo do Shura EX (e vice-versa); idem Estágio 4. Medido: Shura EX 12 batalhas, Estágio 4 5.
- Estágio 4 (3/12): canto próprio ([fluxo.roundup_estagio4] dash_reposicionar, desligado; mesmos ajustes de zigue-zague do
  Shura EX) e opção na interface. O dash em si já funcionava no Estágio 4 (tempo aprendido, 5 batalhas). Observado: dash e canto
  estavam DESLIGADOS desde 2/12 16:11 (padrão do GitHub) — o usuário achava que estavam ligados.
- Interface: inclinação e abertura do zigue-zague por mapa (Shura EX / Estágio 4) na aba Configurações > Dash.
- Configurações: rodapé fixo (Salvar sempre visível) e cartões roláveis; estoque_alto aceita até 300 (teto subiu para 170).

## Sessão 25 — revisão do farm alternado com canto/dash no Estágio 4 (3/12 madrugada)
- Estágio 4 com canto "cima" + dash: 14 vitórias seguidas (canto em ~7,7 s, dash ~3,4 s depois). Coleta: aceita LP sempre que os
  corações acabam; estoque esvaziou 90 -> 56 -> 21 -> 0 e voltou ao Shura EX. OK.
- Estoque lido pela barra laranja usava teto FIXO 130 (agora 170): lia valores menores ("1/130"). Agora o teto vem do texto
  "/170" (legível mesmo com o número da frente embaralhado) e fica guardado; padrão 170.
- Pausa longa durante o fim da batalha (usuário, 61 s): o jogo seguiu sozinho e a espera do script estourou ("Fim de batalha não
  reconhecido"). Agora: retomar de pausa > 2 s -> control.Resumed -> o Flow recomeça pelo estado inicial (reconhece a tela).
- Preso no Result (o HD-Player ignorava os toques em "Touch"; um toque com wake resolveu na hora). Ctx.click: toque repetido no
  mesmo lugar (±40 px) sem a tela mudar -> Pointer.wake antes (stats "wakes").
- "Dash aprendido de 0 batalhas" no Shura EX dentro do alternado: o processo era anterior ao aprendizado compartilhado por missão.

## Sessão 26 — TARGET percebido mais cedo e estágios pagos com bilhete (3/12)
- Reserva do dash (já existia): dispara no tempo aprendido OU no 1º TARGET do chefe, o que vier primeiro (um cancela o outro).
  Mas o loop completo da batalha leva 0,4-1 s por volta (identify ~190 ms + captura + OCR do contador a cada 3 s + pausa), então
  o TARGET era percebido tarde. Agora há uma FASE RÁPIDA DO DASH: em 0/N, dash pendente e canto (se houver) feito -> a cada ~0,1 s só
  captura + is_screen("battle") (~7 ms) + template battle_target (~2 ms); o loop completo roda a cada ~1,5 s. O evento
  target_aparece passa a ter o tempo real (rapido=true), o que também melhora o aprendizado do momento do dash.
- Bug achado: `_full_check_t` só era gravado quando a ultimate (desligada) disparava, então a fase rápida do CANTO (1/N -> 0/N)
  nunca rodava. Agora é gravado a cada volta completa; o 0/N do canto também passa a ser visto em ~0,1 s.
- Estágio pago com BILHETE (ex.: "Missão de Aquisição do Item do Conselho de Ligação": ícone de bilhete "1" na linha, 16 bilhetes
  no canto). Antes: o OCR do OK leria "1" como 1♥ e tocaria (gastando bilhete). Agora `ok_costs_hearts` exige o ícone de coração
  (vermelho saturado, ~250 px) no botão OK; sem ele: não toca, volta à lista e para com aviso (fluxo de bilhete ainda não ensinado).
- (12:00) Estágios de BILHETE agora suportados no "Repetir o estágio selecionado" (autorizado pelo usuário; bilhete não é premium):
  ícone de bilhete no OK (template ok_ticket_icon, frame squad_select__pt_bilhete) -> custo pelo OCR do "1" (L/I -> 1); saldo
  lido na lista (template stage_ticket_icon + OCR binarizado/2 escalas, maioria; sem maioria = o menor). O saldo esperado
  (anterior − custo) é o teto: 3/12 o OCR leu "19" como 97. Saldo 0 ou ilegível -> encerra sem tocar no OK. Fim de execução de
  bilhete não vai à Coleta (sem LP a recolher). Outros fluxos param ao ver bilhete no OK. config gastar_bilhetes = true.
- Teste ao vivo (3/12 12:09-12:19): 5 bilhetes (23 -> 18), 4 vitórias; a 1ª rodada caiu na "verificação pendente" (servidor),
  o fluxo foi à home e APRENDEU a rota da missão (Mission > Melhorar > Link Board...) em ~4 min, voltou e seguiu.
- (13:35) Tela nova "Fame Level Up!" (`fame_levelup`): pergaminho "Fama Nível N: <efeito> / Efeito adquirido.", SEM botão.
  Âncoras pt/fama_title + pt/fama_efeito. Um toque na área vazia (800,620) passa ao próximo efeito (o nível 4 teve 2:
  "Daily Shop refresh limit: 4" e "Insta-Achieve: Ninja Way / Special Missions" — só texto, nada a tocar) e, no fim, vem a tela
  "fame" normal (OK). Testado ao vivo. Antes: tela desconhecida -> o Repetir ficou em wait_transition.
- (13:56) Repetir iniciado na lista do Conselho de Ligação foi para a Cultivação (última missão) e parou: as duas listas não eram
  reconhecidas porque o Insta-Achieve estava ACESO (amarelo; a variante exigia o cinza) e o botão "Informação do Estágio" fica
  mais à direita (Conselho) ou nem existe (Cultivação). Tela desconhecida -> o preflight voltou à home -> o fluxo seguiu a rota
  da última missão. Corrigido: ROI larga para "Informação" e variante Próximo + rótulo "Objetivo" (pt/stage_objetivo), que
  existe em toda lista. Frames stage_list__pt_insta_aceso / __pt_cultivacao_insta_aceso no corpus. O Insta-Achieve aceso
  continua PROIBIDO (região da stage_list) — reconhecer a lista é o que garante essa proibição.

## Sessão 27 — desistir do chefe que se cura sem parar (3/12, pedido do usuário)
- Quando o chefe do Shura EX ativa o buff antes do selamento (skill do personagem do usuário), ele se cura para sempre e a batalha
  acaba no tempo (300 s) = derrota. Medido em battle_events (189 batalhas): do 1º TARGET no andar final até o fim, normal = mediana
  13 s, máx ~62 s; os presos ficam ~241-255 s (16 casos) e um de 134 s. Agora: chefe na tela em 0/N há mais que
  `desistir_chefe_segundos` (Shura EX 90 s; Estágio 4 desligado, o chefe dele pode levar ~100 s numa vitória; config/interface) e
  vida > 15% -> botão de pausa (quadrado, template battle_pause_btn em (1525,250)) -> diálogo "Pausa." (OCR) -> "Aposentadoria"
  (OCR; se não houver, toca "Retomar") -> "Retire battle?" se aparecer -> after_battle. Máx. 2 tentativas por batalha. Evento
  "desistiu", stats "desistencias", prints em logs/derrotas e logs/learn (o que aparece DEPOIS ainda não foi visto ao vivo).
- Testado AO VIVO 16:39: 91 s, chefe com 92% de vida -> pausa -> Aposentadoria -> Result normal (contado como DERROTA) em 9 s.
- Dash nas últimas batalhas: ~1,5 s antes do TARGET, consistente; as derrotas por tempo não vinham do dash.
- (16:28) Servidor instável: depois da "verificação pendente" o OK levava de volta à home e o fluxo ficava em wait_battle_start
  repetindo o erro (3 erros = fluxo encerrado). Agora: esperando a batalha e a tela é home/stage_list/hub há > 10 s -> identify.
- (18:14) Usuário trocou o fundo da home (de amarelo para céu azul): home não era reconhecida — os templates home_plus1/2 ("+"
  do coração/gema) incluíam pixels do fundo nos cantos (0,898 < 0,9). Recortados só no miolo do botão (42x40): 1,0 nos dois
  fundos. Lição: âncora de HUD não pode levar fundo junto. Frame home__pt_fundo_azul no corpus.
- (18:16) O jogo voltou sozinho à tela de TÍTULO durante o farm alternado (indo à missão) e go_home não sabia sair dela
  ("Não sei voltar à tela inicial a partir de 'title'", 3 erros -> falha). Agora go_home, em title/title_retry/notice/
  login_bonus/defense_results, roda o fluxo start (Touch Start + popups; Log out segue proibido) e continua. Testado ao vivo.
- (18:34) Alternado: no modo Estágio 4, sem corações, aceitava o LP da Coleta (estoque 60 -> 20) e seguia no Estágio 4 até a
  próxima conferência (5 rodadas), gastando o estoque abaixo do estoque_baixo. Agora `_after_accept` (gancho do
  _accept_stored_lp, ainda na Coleta) relê o estoque e decide o modo na hora. A Coleta ganhou a linha "Azul LP Cristal" e o
  teto foi a 180: read_stored_lp continua certo (20/180 no print).
- (3/12 20:12) Tela nova "Battle recovery complete" (`battle_recovered`): "Your account has been updated with the results confirmed
  by the server." + OK (texto em inglês mesmo com o jogo em PT). Sequência vista: desistência -> verificação pendente -> "Tentar
  novamente" -> popup sumiu 15 s -> ESTE aviso sobre a home. Só informa: fecha no OK (âncoras recovered_title + recovered_ok; o X é
  o mesmo da verificação). Antes: tela desconhecida -> recuperação -> o alternado PAROU. Testado ao vivo (fechou e voltou à home).
- (3/12 23:05) Ryo Summon parou em 79/200 lotes: "chakra quase no máximo (1.454.792/1.500.000)", mas o máximo REAL já era
  11.500.000 (o MAX do HUD sobe com a conta: 1,1 mi -> 1,5 -> 3,3 -> 4,2 -> 11,5 mi nos frames de 2-3/12). Agora o fluxo LÊ o
  máximo no topo (`chakra_max_hud`: recorte (960,0,180,30) em cinza ampliado 2x e 3x, as 2 leituras precisam concordar; o
  binarizado duplicava dígitos). Testado em todos os frames do corpus com HUD e ao vivo. config chakra_maximo virou só reserva.
- (4/12 10:08) Repetir iniciado na HOME (volta pela rota) ficou ESPERANDO corações em vez de ir à Coleta: `_go_back` guardava o
  estágio mas não o título da missão, e o no_hearts exige os dois. Agora `_go_back` grava `_title` (e o card "Missão" do painel).
- (4/12 10:55) "Retire battle?" SEM o script pedir: 3x 503 "Battle could not start" no Repetir; a 3ª "Tentar novamente" gastou 3♥
  (45 -> 42), a batalha não abriu e o jogo mostrou "Retire battle?" sobre o squad. wait_battle_start não conhecia -> 3 erros de 60 s.
  Agora `state_retire_prompt`: toca CANCELAR (nunca Aposentadoria), recomeça pela tela; 3ª vez seguida -> para e avisa. Cancelar
  testado ao vivo: volta ao squad. Visto ao vivo (10:59): depois do Cancelar, o OK RETOMA a batalha já paga (corações 43 antes e 43 depois da vitória) = Cancelar é o certo.
- (4/12 11:10) ROTAS reescritas (pedido do usuário: o aprendizado tocava em aba vazia, em card indisponível e "num 4º card" que
  não existia). Antes: cards por grupos de texto do OCR + 3 arrastes cegos por aba + o mesmo card relido com OCR diferente
  depois de rolar (entrava de novo). Agora (`nxb/rotas.py`):
  - `card_boxes`: cards por IMAGEM — o fundo laranja liso (H<=22, S>110, V>90) ocupa >=90% das colunas só ENTRE os cards
    (limite 50% perdia o card vermelho-alaranjado da Ninjutsu). Card < 340 px = cortado na borda; `more_right` = rolar só então.
  - selo do topo por OCR: "Atualmente não está disponível" = indisponível (pula). "COMPLETE!" NÃO é limite diário (a
    Cultivação tem o selo e abre); o limite segue vindo do aviso "sem tentativas" ao entrar.
  - impressão da arte (cinza 16x24, correlação >= 0,9) identifica o card entre abas e rolagens; guardada na rota ("fp").
  - `title_score`: palavras do título PT contra o texto do card (inglês), por trecho ('Ninjutsu' ~ 'Ninfutsu Enhancement').
    Nas 5 missões conhecidas o card certo ficou em 1º.
  - learn: lê TODAS as abas sem entrar (~1 min), entra 1x em cada card disponível do mais parecido ao menos; sem tentativas
    no 1º com folga >= 0,15, ou nenhum card levou à missão e algum estava sem tentativas -> `RotaEsgotada` (o Repetir encerra
    "missão sem tentativas hoje", aceitando o LP). Ao vivo: Ninjutsu esgotada concluída em 155 s; go() da Cultivação em 18 s.

## Sessão 4/12 — estoque de LP lido errado no farm alternado
- `read_stored_lp` conferia o OCR pela FRAÇÃO de colunas laranja da barra, mas o número branco ("188/220") cobre o fim da barra:
  a fração saía ~0,57 da real, a leitura certa era descartada e o fallback (barra x teto) dava ~98 com 188 armazenados
  (e 16 com o estoque CHEIO). Resultado: o Estágio 4 nunca entrava. Agora a barra = ÚLTIMA coluna laranja em qualquer linha
  (a borda de cima fica livre do texto). Teto ilegível no binarizado ("2?0") -> OCR normal (maior número de 3 dígitos).
  Conferido em 25 prints de Coleta (logs/learn) + o print do usuário (188/220).

## Sessão 5/12 — lista de estágios: linha identificada por (rótulo, POW), não pelo nº
- Percorri todas as missões do hub (listas salvas): o nº do estágio NÃO identifica a linha — Roundup tem "Estágio 1" duas vezes
  (POW 1300 e 1400) e "Super dificuldade 1]/2]/EX]"; Joia tem "SP Stage"; Material tem "Bonus Stage" com o mesmo POW do
  Estágio 2 (5000). E o OCR do recorte da linha marcada leu "Estágio 1" como "7" -> o Repetir procurava um Estágio 7 que não existe,
  arrastava a lista à toa e encerrava ("esgotou?").
- Agora (`rotas.stage_rows`): cada linha é ancorada no número do Alvo POW (coluna x 250-470, sempre legível); rótulo = texto
  40-70 px acima (sem "COMPLETE!/CLEAR/N foram embora hoje"); marcada = borda verde em volta; inteira = dentro de y 185-725.
  Chave do estágio = (rótulo, POW). `same_stage`: POW igual + rótulo parecido (>= 0,75; "7"/"1" passa, "Bonus Stage" != "Estágio 2").
  Custo ♥ da pílula fica fora (ilegível em ~metade das linhas). Formato antigo das rotas ([nº, POW]) continua aceito.
- `select_stage`: só rola se há linha cortada na 1ª olhada; desce até as linhas pararem de mudar, depois sobe. Testado ao vivo na
  Roundup (Super dif. 2, Estágio 1/1300, Estágio 4, Estágio 1/1400, inexistente -> False em 19 s) e na Ninjutsu pela rota (1,3 s).
  O Estágio 4 (roundup_estagio4/alternado) usa a mesma função (antes arrastava às cegas e não conferia a marcação).

## Sessão 5/12 — itens da tela de recompensa (nxb/drop_items.py)
- Tela de recompensa = grade de 4 colunas (x 762/965/1167/1370), linhas a cada ~197 px, janela visível y ~245-700, barra de rolagem
  (polegar ciano, x ~1497) quando há mais itens. Quadro detectado pela LINHA DUPLA escura (2 linhas a 6 px) no topo OU na base +
  bordas verticais escuras; na mesma coluna, quadros a >= 180 px (evita "quadros" dentro da arte de cristais). Cartas de personagem
  têm moldura 8 px maior (agrupamento por linha tolera 14 px). A 1ª tela (EXP/Objetivo) é descartada por OCR ("objetivo", "exp").
- A grade aparece com ANIMAÇÃO (baús abrindo, fumaça): só lê quando 2 capturas seguidas da grade forem iguais (até 8 s).
- Mesmo item = forma (miniatura cinza desfocada, corr >= 0,97) + cor (diferença média < 7) + CLASSE da moldura (faixa entre as
  linhas do topo: cinza nos itens comuns; verde/laranja/azul nas cartas = itens diferentes). Medido em 45 prints: duplicatas
  0,99/<=1,4; itens diferentes mais parecidos (frascos verde x vermelho) 0,996/14,4. Comparar a COR MÉDIA da moldura falhava
  (varia ~60 entre prints: fundo semitransparente).
- Quantidade: recorte largo (x cx-48..cx+68, y t+100..t+142) com margem; 3 leituras (escalas 2/3/4), maioria; sem maioria, a mais
  longa (o OCR mais perde dígito do que inventa: "×10" -> "×1").
- Rolagem: arrasto lento (0,9 s) dentro da grade, ~1 linha; cada tela nova é ENCAIXADA pelo conteúdo (as k últimas linhas lidas ==
  as k primeiras novas). Se a tela sair do Result (arrasto virou toque), para e fica com o lido. AINDA NÃO TESTADO AO VIVO.
- Opcional e DESLIGADO por padrão ([farm] reconhecer_itens; aba Configurações > Resultado). Falha no reconhecimento nunca derruba o
  farm (só registra). Soma por nome em ctx.stats["itens"] (painel "Itens ganhos") e logs/itens.jsonl (por rodada, com modo/custo).

## Sessão 6/12 — rodar a noite toda sem parar por derrotas
- `[derrotas] max_derrotas_seguidas = 0` e `max_taxa_derrota = 0` (ou 1) DESLIGAM as paradas por derrota (nxb/results.py); na aba
  Configurações > Segurança. Padrão do GitHub continua 3 / 60% (protege quem não está olhando e gasta corações à toa).
  Outras paradas continuam valendo (erro repetido, estágio/missão esgotada, tela desconhecida, jogo fechado, mesmo erro N vezes).

## Sessão 6/12 — limite do Estágio 4 automático
- O teto do estoque de LP sobe com o nível (130 -> 170 -> 220), então um `estoque_alto` fixo envelhecia. Agora o limite é
  AUTOMÁTICO: teto lido na Coleta - `margem_teto` (40; com teto 220 = 180, igual ao valor que o usuário usava). `estoque_alto` > 0
  no config ainda força um valor fixo. Removido da aba Configurações; ficam "voltar ao Shura EX" e "conferir a cada N rodadas".

## 7/12 — `[erros] nunca_parar`
Erros repetidos no mesmo estado e `Unrecoverable` (tela desconhecida, login, etc.) não encerram o fluxo quando `nunca_parar = true`: `Flow._never_stop` fecha/reabre o jogo (`restart_game`) e volta ao estado inicial; passou de `max_reinicios_por_hora`, espera 10 min e repete. NÃO cobre PremiumBlocked/ForbiddenClick/derrotas (segurança). Opção na interface (Configurações > Segurança). Risco: deslogado/atualização exigida vira ciclo de reaberturas a cada 10 min.

## 7/12 — 'Battle recovery complete' que não fecha (irmão)
No PC do irmão o OK deixou de responder e o fluxo voltava ao mesmo popup para sempre (cada visita = 3 cliques sem confirmação). `state_battle_recovered` agora conta visitas em 180 s: 1-2 = OK, 3 = X (template verif_close, fallback 1401,115), 4 = reabre o jogo (`restart_game`, se permitido) ou para. Causa do OK ignorado: não confirmada (servidor/jogo travado?); pedir ao irmão logs/failures e logs/resultados.

## 7/12 — Limpeza de logs
`nxb/limpeza.py` ([limpeza] no config; interface em Segurança): apaga imagens/mp4 de logs/ com mais de `dias` (7) e depois as mais antigas até caber em `max_mb` (1500). Roda ao iniciar um fluxo e a cada 30 min. Nunca toca em .log/.jsonl/.json nem assets/. logs/ tinha 6 GB (drift 2,5 GB, resultados 2,4 GB).

## 7/12 — Erro 503 'Server confirmation' e Home do BlueStacks do irmão
Popup "Server confirmation / The server could not complete the request (503) ... (storage_busy)" com OK: o título tem "confirm" (SPEND_HINTS) e a recuperação não tocava no OK -> go_home falhou -> tentou a Home do BlueStacks. `recovery.py` agora tira "serverconfirmation" do texto antes do teste de gasto. E a âncora `bs_home_search` só era procurada em x 330-650: na Home do irmão a barra de pesquisa fica mais à direita (x~500-1100) e a Home não era reconhecida ("Não consegui abrir a Home do BlueStacks"). ROI ampliada para (250,40,1100,190). Frame de referência da Home dele: pedir ao irmão ou salvar `none__`/bs_home.

## 7/12 — 503 em série com nunca_parar
O farm alternado (rodada 70, 10:39) parou: 503 (storage_busy) 3x seguidas -> RuntimeError. Com `nunca_parar = true` agora espera 4-7 min e recomeça a contagem (não reabre o jogo: servidor fora do ar). A execução que parou rodava código anterior ao `nunca_parar`.

## 8/12 — Tela `server_confirm` (503 sobre qualquer tela)
Popup "Server confirmation / The server could not complete the request (503)... (storage_busy)" + OK, no mesmo lugar do OK de `battle_recovered` (template `recovered_ok`), aparece sobre qualquer tela (Coleta, squad, Result) e várias vezes. Agora é tela conhecida (âncoras `server_conf_title` + `recovered_ok`; frame `assets/frames/server_confirm__503_sobre_coleta.png`, recortado de um print do usuário e normalizado a 1600x900). `Flow._dismiss_server_popup` (engine.py) toca no OK ANTES de cada estado e quando um estado falha (não conta como erro) e repete o estado. Vale para todos os fluxos.

## 11/12 — Tema escuro na interface
`nxb/gui.py`: paleta escura (fundo #16181d, cartões #1f2229), `apply_theme` com ttk "clam" (o tema nativo do Windows não aceita cores), caixa de marcar própria com ✓, `scrolled_text` (a barra do ScrolledText não aceita cor) e barra de título escura via DWM. Cor nova na interface: usar as constantes do topo, nunca hex solto.

## 12/12 — OCR sem classificador de rotação
Ryo Summon recusou a confirmação (lido `[6661, 19980000]`): o classificador de ângulo do RapidOCR girou "19990000" 180° (= "00006661"). `ocr.read` usa `use_cls=False` (o jogo nunca tem texto invertido); vale para todas as leituras (corações, estoque, POW, saldo).

## 12/12 — 503 com título variável ("A convocação falhou")
A tela `server_confirm` agora ancora no CORPO (`server_503_body`) + OK, não no título. Depois do OK o fluxo volta ao estado inicial (`Flow.after_server_popup`), não repete o estado (o resultado do summon não viria); `summon_ryo` desconta o lote que falhou.

## 12/12 ~11h: o script "fechou o jogo" no bônus de login; Ryo Summon parava na metade do chakra
- `ensure_game` tomava qualquer tela não reconhecida sem o cabeçalho do jogo (ex.: bônus de login mensal/"Thanks", sem âncora)
  como "outro app" e ia para a Home do BlueStacks. Agora, havendo o card do NxB nos apps recentes, toca nele e FICA no jogo;
  só vai para a Home se o NxB não estiver aberto. Testado por simulação, falta ver ao vivo.
- Preflight: se o usuário mexia durante a abertura, `UserInterfered` virava "Falha fatal"; agora reconhece a tela de novo.
- Chakra: passando de 10 mi o OCR leu "18.041.000" e o critério (>= 90% do máximo) concluiu "cheio". Agora só com o número
  entre 99,5% e 101% do máximo. A leitura do chakra em si continua imprecisa (dígito sobrando no fim), só afeta o painel/log.

## 15/12: jogo OFICIAL lançado (inglês); o que automatizamos antes era a beta
- Telas novas com prefixo `of_` (frames em assets/frames/of_*); as da beta continuam registradas. `flows/repetir_fase.py`: Battle 4
  (Ninja Way Mission > Naruto's Return, 3♥) em laço pelo "Try Again" do popup "Confirm Mission".
- Ciclo: detalhe (Next) -> squad (OK ♥3; os "+" de Rations não se tocam) -> batalha (~2 min) -> Result (Touch) -> itens (Touch) ->
  Confirm Mission [Try Again ♥3 | Yes]. Level Up aparece sobre o Result e enche os corações (27 -> 28/28).
- Botão de modo tem TRÊS estados (usuário): Manual, Semi-Auto (só golpe), Auto (golpe + skills). Exigir o texto exatamente "auto".
  Só o "Auto" foi visto ao vivo; a troca a partir dos outros dois não foi testada.

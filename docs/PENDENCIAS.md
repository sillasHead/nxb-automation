# Pendências e próximos passos (atualize sempre)

## Estado (2026-12-02 ~08:40)
Jogo atualizado pelo usuário e funcionando: `run start` chegou à tela inicial. Boot pós-update: título -> Touch Start -> "Loading your saved
progress" (botão "Cancel connection" = NUNCA clicar) -> título de novo -> Touch Start -> download de recursos (transitório, `wait_unknown`)
-> NOW LOADING -> home. Telas de update/manutenção têm amostras em assets/samples/.

## Próximo passo imediato
0. [FEITO] idioma do jogo em PORTUGUÊS + variantes pt/ de todas as telas aprendidas (falta: login_bonus/defense_results em PT quando reaparecerem).
   (b) [FEITO] teste de pilha: não reproduziu. (c) [FEITO] 1ª batalha capturada (vitória; ver DECISOES "Sessão 8b").
   [FEITO, 3/3 vitórias] fluxo de farm `roundup_shura_ex`: loop stage_list(EX) -> Próximo -> squad -> OK♥3 -> loading -> battle
   (garantir "Auto") -> aguardar fim -> result (toques) -> stage_list; checar corações (OCR do HUD "31/33") antes do OK e esperar se < 3;
   registrar vitória/derrota em `Results`. Falta aprender: tela de DERROTA, tempo esgotado, level up pós-batalha, personagem parado no Auto.
1. A tela de seleção de squad (`squad_select`) já foi aprendida; o botão **OK (♥3)** inicia a batalha e está proibido até o usuário
   orientar a batalha: o que acontece, modo automático, tela de resultado, vitória/derrota.
2. Fluxo de farm completo: Roundup → estágio → batalha (modo automático) → resultado → repetir, checando corações antes (3♥/rodada).

## Combinados com o usuário (sessão 6)
- Quando a manutenção acabar, o usuário vai deixar EU abrir o jogo para aprender como o jogo se comporta ao voltar (login, downloads, avisos).
- Primeira batalha: observar o INÍCIO (frames dos primeiros segundos, 4 ninjas, tempo no topo, botão cinza embaixo) e só depois clicar no botão
  cinza para ligar o automático; então gravar com `record` e revisar as folhas de contato. Gasta 3 corações (autorizado).
- Habilitado vs desabilitado: comparar cores dos botões (ex.: Recover LP, Accept do LP) depois do 1º gasto de corações.

## Decisões do usuário já tomadas
- Premium = gemas vermelhas. Corações insuficientes: **esperar** (não gastar shinobite no "+"). Recuperam: com o tempo (1 LP a cada 1:30,
  conforme Collecting Resources), por level up (também aumenta o máximo), e Collecting Resources → "Stored LP" → Accept.
- 5 shurikens verdes (topo-esquerda) = missão online contra bases de outros jogadores (fora do escopo por ora).

## A ensinar / a fazer depois
- [x] Rota alternativa aprendida: banner do carrossel (template `home_roundup_banner`) leva DIRETO à stage_list (pula o hub). Falta implementar como rota no fluxo.
- [ ] Ler corações (OCR do HUD, "33/33") e esperar com inteligência quando < 3; usar Collecting Resources→LP quando disponível.
- [x] Tela do "+" do coração = "Recover LP" (LP item x1 / Shinobite x1), registrada e proibida. Os botões NÃO pareciam desabilitados com 33/33: não clicar.
- [ ] Detectar vitória/derrota por rodada, estatísticas e padrão de derrotas para não gastar corações à toa.
- [ ] Modo automático que "buga" e deixa o personagem parado (detectar e destravar). Controles WASD no BlueStacks: testar envio de teclas em segundo plano.
- [ ] Level up (popup de subida de nível) e outros popups pós-missão.
- [ ] Mensagens de erro reais do jogo (ex.: 503 storage_busy → "Tentar novamente", amostra em assets/samples/) como telas conhecidas; delays de retry.
- [ ] Tela de login (deslogado): se aparecer, salvar em logs/unknown e ensinar a PARAR com mensagem clara (já há heurística "discord").
- [ ] Botão "voltar" do BlueStacks (barra superior) também funciona, mas pode abrir diálogo de sair do jogo: não usar por padrão.
- [ ] Humanização (já leve: clique aleatório dentro do botão, hold e pausas aleatórias). Avaliar limites de sessão/pausas longas se quiser.
- [ ] Testar com a conta/idioma do irmão (jogo parcialmente em PT-BR: "Tentar novamente"); templates de texto podem divergir por idioma.
- [ ] Reconhecimento do Roundup independente da arte (hoje template do título; fallback OCR "roundup").
- [ ] Abrir o jogo a partir do zero já funciona (Home BS + ícone); falta tratar login/download/atualização/manutenção no boot.
- [ ] Falsos avisos de "mudança de UI" durante animações de transição (ex.: menu fechando): considerar exigir 2 frames consecutivos.
- [ ] Pilha de telas por cliques repetidos/lentos (bug atual do jogo): medir latências reais; `go_home` deve ser tolerante (repetir até home).
- [ ] Quando gastarmos corações pela 1ª vez: ver Collecting Resources (LP) e o "Recover LP" com corações < máx para aprender os estados habilitados.
- [ ] Selecionar estágio: confirmar seleção pela borda verde da linha; ao entrar pela stage_list o padrão é "[Once-a-Day] Stage 1" selecionado.
- [ ] Settings registrada só informalmente (Game Settings / Home Settings = personagem da home / Other). Tem opção Language (hoje English) e
      "Follow-Up Jutsu Animation ON/OFF" (poderia acelerar batalhas — só mexer se o usuário quiser). Não alterar configurações sem pedido.
- [ ] Defesas novas já implementadas: GameLeft (crash/fechou -> reabre e retoma do estado inicial do fluxo, máx 3x/h), paciência adaptativa
      (`timeout_scale` 1x-4x conforme a lentidão do jogo), ANR/"has stopped" do Android (OCR), manutenção (espera com jitter).
- [ ] Mais defesas a pensar: congelamento do jogo (frame idêntico por muito tempo em tela que anima), queda de rede, atualização obrigatória do
      jogo/APK, popup de nível, limite de tentativas por hora, notificação ao usuário quando desistir (ex.: som/arquivo de status).
- [ ] Clique: o launcher do BlueStacks ignora cliques sem "hover" prévio (move + pausa 0.1-0.25 s + press 0.08-0.2 s): já aplicado em Pointer.click.
- [ ] Corpus de auditoria (`assets/frames/`) ainda pequeno (só 3 frames de erro/manutenção): ao refazer as telas em PT, salvar um frame por tela e rodar `audit`.
- [ ] Telas com popup por cima (ex.: título + diálogo de login) podem ser reconhecidas como a tela de base se as âncoras ficarem visíveis: considerar
      `Screen.absent` (âncoras que NÃO podem aparecer) e um detector genérico de diálogo pergaminho, para não clicar "por baixo" do popup.
- [x] Instalação para o irmão: setup.bat/run.bat/README (winget -> Python 3.12). Testar num PC realmente limpo quando possível.
- [ ] Se o irmão tiver outra resolução/escala do BlueStacks, validar com `doctor` (o frame é normalizado para 1600x900; proporção 16:9 esperada).
- [ ] CONTRATO para todo Flow de farm: estado inicial `identify` que mapeia a tela atual -> estado (ex.: batalha em andamento -> aguardar fim; resultado -> coletar;
      stage_list -> selecionar estágio; home -> ir a Mission). Nunca assumir que se começa na home. Estados idempotentes.
- [ ] Batalha em andamento ao reiniciar o script: NÃO sair da batalha; esperar terminar (os corações já foram gastos). Depende de aprendermos as telas de batalha.
- [ ] Cenários a tratar: conta logada em outro aparelho ("logged in elsewhere" -> parar, nunca "brigar" pela sessão), BlueStacks fechado durante a
      execução (hoje: erro claro e para), PC suspenso/bloqueado, jogo atualizado/APK novo exigido, rede caiu, usuário mexendo no jogo ao mesmo tempo,
      corações insuficientes (esperar), mesma tela por muito tempo sem progresso (watchdog global), limite de rodadas/horas, virada de dia (resets diários).
- [ ] Watchdog global: se nenhum contador (rodadas, cliques confirmados) avançar em N minutos -> notificar e parar (ou reiniciar o jogo se permitido).
- [x] config.toml (limites de derrotas/erros, manutenção, pausa quando o usuário mexe, humanização, bipe). `nxb/results.py` pronto p/ o farm.
- [x] Menu de fluxos (`python -m nxb` ou run.bat sem argumentos; setas). Fluxos definem TITLE/DESCRIPTION/STEPS/STATUS.
- [x] Pausa automática quando o usuário usa o BlueStacks (primeiro plano + input recente) -> retoma e reconhece a tela. NÃO testado com uso real ainda.
- [x] Mesmo erro N vezes seguidas -> fecha/reabre o jogo e repete (config). BlueStacks fechado durante a execução -> mensagem clara, código 2.
- [ ] Contrato de vitória/derrota: chamar `Results.record(won)` ao ler o resultado de cada rodada (depende das telas de batalha).
- [ ] Registrar como telas (âncoras) os popups de login vistos (amostras em assets/samples/: thanks_login_bonus, monthly_login_bonus, defense_results...)
      para não depender só do OCR; testar a sequência de bônus no próximo login diário.
- [ ] Margem estreita do teste de brilho para "home sob popup" (0.82–0.89 vs limite 0.90): considerar âncora extra que some sob popups.
- [ ] Ao recortar templates: usar 3 frames estáveis (mesma razão de brilho) — nunca logo após transição/popup.
- [ ] Popups de login/Defense Results em PORTUGUÊS: confirmar textos (OCR) e criar variantes pt/ quando aparecerem no próximo login.
- [ ] Ao vivo, o caminho do boot em PT ainda não passou pelos popups (já tinham sido recebidos hoje).
- [x] DERROTA aprendida (mesma tela Result, sem EXP). [ ] Tempo esgotado: ainda não visto.
- [ ] Level up pós-batalha (faltam ~75 EXP; +3 por vitória): o farm vai parar na tela desconhecida quando acontecer -> ensinar.
- [ ] Auto "parado": detectar tempo correndo sem o contador de inimigos (chama) mudar -> mexer o joystick (portões/andares, ver DECISOES s9).
- [x] Hambúrguer -> Home limpa pilha de telas empilhadas (loja abriu 6x). [x] Outro app aberto -> volta pelo ícone.
- [ ] Próximos testes combinados: (1) o usuário escolhe outra missão para testar o destravamento do Auto (direcional); (2) farm até gastar
      TODOS os corações (rodadas = 0) com coleta de LP quando faltar.
- [ ] Lembrar o usuário de voltar o personagem forte no squad do Shura EX antes de farmar.
- [x] (2/12) LIMITE DIÁRIO: linha some; missão esgotada -> tela mission_no_attempts -> fluxos encerram. Ver DECISOES s23.
- [ ] (antigo) LIMITE DIÁRIO por estágio (ex.: "[Once-a-Day] Stage 1 (6/6)"): o usuário acha que o estágio SOME da lista ao esgotar. Tratamento
      seguro já existe: estágio não encontrado -> o fluxo para com mensagem. Falta: ver ao vivo e transformar em "encerrado: limite diário".
- [ ] Tela "Failed" (antes do Result na derrota): registrar quando aparecer de novo (reforço da detecção de derrota).
- [ ] Testar a detecção de Auto parado pelo centro da tela num fluxo completo (até agora: destravamento manual ao vivo + análise dos frames).
- [ ] Missão de 20♥ (2-3x recompensa): medir duração da batalha e recompensa real; ver cálculo na conversa/DECISOES (sessão 13).
- [ ] Ultimate: desligada (momento e detecção de carga errados). Se voltar: exigir TARGET do chefe + medir carga por cor, não por contorno.
- [ ] Dash (1ª skill) antes do andar final: gravar batalhas do Shura EX e estudar o momento de entrada (0/4 -> portão abre -> boss "TARGET" aparece).
- [ ] Re-testar o Estágio 4 (20♥) COM gravação (boss se bufa; tempo esgotou em 300 s).
- [ ] DASH antes do andar final: candidato = 1ª skill ~X s após o contador chegar a 0/N (Shura EX: chefe aparece ~11 s depois; medir mais
      batalhas e aprender o atraso por estágio automaticamente a partir de battle_events.jsonl).
- [ ] Validar ao vivo a detecção "sem progresso" (30 s) num farm.
- [ ] Economia (docs/ECONOMIA.md): ler a QUANTIDADE do drop por OCR na 2ª tela do Result (ex.: x43000) e gravar em stats, para R/C e R/h
      automáticos por missão; medir o Estágio 4 (20♥) numa vitória; depois decidir a alternância 20♥/3♥.
- [ ] Dash: o usuário viu 10 rodadas — ~metade "um pouquinho depois de entrar no andar" -> antecedência 2,5 -> 3,5 s. Presos na parede a
      caminho do canto (2x): agora destrava em 12 s, reaplica velocidade e rearma o dash para quando o chefe aparecer; balanço 50 -> 60°.
- [ ] Personagem SEM skill de dash/velocidade (irmão): desligar usar_dash_final/usar_skill_inicio no config.local.toml. O script não sabe
      qual skill está em cada botão: tocaria a skill que estiver lá (inofensivo, mas inútil).
- Estágio 2 do Roundup (5♥): descartado (recompensa inconsistente, segundo o irmão).
- [x] PADRÃO no GitHub (2/12, para o irmão): canto e dash DESLIGADOS; skill de velocidade no início ligada. Canto/dash seguem
      experimentais (ligar: [fluxo.roundup_shura_ex] dash_reposicionar = ["cima"] e [perfil...] usar_dash_final = true).
- [x] Aprendizado do tempo até o andar final separado por fluxo E estágio (evento "estagio"; no repetir_selecionado a chave é o
      título da missão + alvos de POW da lista).

## PRÓXIMO (combinado em 2/12 ~17:30)
- [x] INTERFACE GRÁFICA v1 (2/12 ~18:10): NxB.bat -> nxb/gui.py. Fluxo + rodadas + Iniciar/Pausar/Parar, painel ao vivo (etapa, tempo,
      rodadas, V/D, corações, modo, estoque, item total e por hora, destravamentos, erros), log colorido (filtro só avisos), faixa
      "PRECISA DE VOCÊ", botões de pastas, aba Configurações (grava SÓ o que mudou em config.local.toml). Testado: canal de comandos e
      gravação isolados; Iniciar/Pausar/Retomar/Parar testados ao vivo pela janela. v2 (2/12 ~18:50, pedido do usuário): abas próprias para Log e Arquivos (lista + prévia dos prints, texto lido das telas a ensinar, drops/execuções legíveis), cartões no layout. FALTA: o usuário usar no dia a dia
      e dizer o que mais quer na janela (ex.: gráfico do item por hora, histórico de execuções, botão "verificar ambiente"/doctor).
- [x] (4/12) Estoque de LP lido ~40% abaixo do real (barra coberta pelo número): o Estágio 4 nunca entrava. Corrigido.
- [ ] Continuar o farm_alternado e medir: regeneração natural, taxa real do estoque, quando o Estágio 4 é acionado (estoque >= 100).
- [ ] Reavaliar limites/economia quando os personagens ficarem mais fortes (usuário vai mostrar).

## Ryo Summon (2/12 ~22:00)
- [x] Fluxo `summon_ryo` (Summon > Outro > Ryo Summon > 10x > Sim > resultado > Invoque novamente/OK), defesas contra o 10x
      premium no mesmo lugar, itens reconhecidos pelo ícone e somados no painel ("Itens ganhos"). Testado ao vivo: 2 lotes.
- [x] Cor -> atributo (vermelho Ataque, amarelo Defesa, azul Técnica, verde Suporte, roxo Equilíbrio) e ícones na interface.
- [x] 25 de 27 itens aprendidos (todos com nome certo). Faltam Defesa nv.3 e Técnica nv.4 (aprendidos sozinhos quando saírem).
- [x] Interface mostra o QUADRO inteiro do item (igual ao jogo, `<id>_tela.png`); itens aprendidos antes ganham o quadro na
      próxima vez que saírem (até lá, o recorte antigo).
- [ ] Farm alternado (2/12 22:20): o Estágio 4 NUNCA entrou o dia todo — o estoque fica 66-81 (< estoque_alto 100) porque o Shura EX
      + aceitar LP consome tudo o que entra; nada se perde. Perguntado ao usuário se quer mais item/HORA (baixar estoque_alto) ou
      mais item/CORAÇÃO (atual).
- [ ] Rodar um lote grande e ver: tela de "inventário cheio"/limite de itens (9999?) ou outro popup no meio dos lotes.
- [x] Dash/canto na aba Configurações (2/12 22:55). Canto vale por estágio (Shura EX, também dentro do alternado).
- [ ] Estágio 4 perdeu 2 de 4 (2/12 ~22:40, depois do usuário baixar estoque_alto para 70). Ver prints em logs/derrotas antes de
      confiar no 20♥ (cada derrota = 20♥ sem item).
- [x] Rotas (nxb/rotas.py) + Repetir volta à missão depois da Coleta. [x] Caminho completo testado ao vivo (3/12; parou antes da batalha). [ ] Usar rotas também para "abrir a missão X" no início (menu de rotas
      salvas na interface?).
- [x] (3/12) Máximo de chakra lido no HUD (era fixo 1.500.000 no config e parou o Ryo Summon à toa; hoje é 11.500.000).
- [x] (3/12) Fase rápida do dash (TARGET visto em ~0,1 s) e fase rápida do canto reativada. [ ] Ver nos battle_events se o dash
      saiu mais cedo após o TARGET.
- [x] (3/12) Estágios pagos com BILHETE no Repetir (testado: 5 bilhetes). [ ] Ver ao vivo o que o jogo mostra com 0 bilhetes
      (o fluxo encerra antes; se aparecer oferta de compra = proibido).
- [x] (3/12 16:39) Desistência testada AO VIVO: chefe 91 s com 92% de vida -> pausa -> Aposentadoria -> Result (DERROTA) em 9 s
      -> próxima rodada. Sem tela nova.
- [x] (3/12 20:20) Popup "Battle recovery complete" (depois da verificação pendente) aprendido: fecha no OK e segue.
- [x] (4/12) "Retire battle?" após 503 em série: o fluxo toca Cancelar; o OK seguinte retoma a batalha já paga (sem cobrar de novo).
- [x] (4/12) Rotas por imagem (cards, indisponíveis, aba vazia, rolagem só se há card cortado, impressão da arte) + missão esgotada encerra.
- [x] (5/12) Estágio identificado por (rótulo, POW) ancorado no POW; rola a lista só se precisar (o "Estágio 1" lido como "7" fazia o Repetir arrastar à toa e encerrar).
- [x] (5/12) Itens da tela de recompensa (nxb/drop_items.py), opção "Reconhecer os itens ganhos" (DESLIGADA por padrão, pedido do
      usuário: rolar a grade custa tempo). Testado offline em 1.050 prints (detecção, quantidades, 34 itens sem duplicata, cartas por moldura).
      [ ] Validar AO VIVO a rolagem da grade (arrasto lento dentro dela: pode virar toque e pular a tela -> o código para e fica com o lido).
      [ ] Itens da tela de Objetivos (GET) ainda não são lidos. [ ] Renomear itens provisórios ("Item 7 (azul)") pela interface.
- [x] (6/12) Paradas por derrota desligáveis (0 = nunca) para rodar de madrugada.
- [x] (6/12) Limite do Estágio 4 automático (teto da Coleta - margem_teto=40).
- [ ] Acelerar a leitura das abas do hub (~1 min de OCR por busca); rotas antigas ganham a impressão da arte no próximo uso.
- [ ] Decidir com o usuário: Repetir iniciado FORA da lista vai sozinho para a última missão usada (pode gastar corações onde o
      usuário não esperava). Opções propostas: só voltar pela rota durante a execução, ou escolher a missão na interface.
- [x] (7/12) `nunca_parar` (config [erros] + interface): erros não encerram o farm; reabre o jogo e continua. [ ] Validar ao vivo.
- [x] (8/12) Popup 503 'Server confirmation' tratado em qualquer tela (engine). [x] Validado ao vivo em 12/12 no Ryo Summon (âncora agora no corpo do popup).
- [x] (11/12) Tema escuro na interface (conferido por prints das 4 abas).
- [ ] (12/12) Bônus de login mensal e "Thanks For Everything" não são reconhecidos como tela (amostras em assets/samples/):
      registrar e aprender onde tocar para fechar na próxima vez que aparecerem.
- [ ] (12/12) Melhorar o OCR do chakra (dígito extra no fim; 0 lido como 8). Ver ao vivo o Ryo Summon passar de 10 mi.

## Jogo oficial (15/12)
- [x] `repetir_fase`: Battle 4 em laço (15x pedidas em 15/12).
- [ ] Testar o caminho sem corações (volta à lista e espera) e a troca de Semi-Auto/Manual para Auto; aprender a tela de derrota.
- [ ] Menu principal > Mission > Regular > Ninja Way Mission ainda não mapeado; idem Coleta (LP) no jogo oficial.
- [ ] Os demais fluxos, a abertura do jogo e a recuperação ainda são os da beta: revisar tela por tela no oficial.

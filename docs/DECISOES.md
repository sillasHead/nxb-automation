# Decisões e telas aprendidas (versão final). Notas da beta: docs/beta/

## 15/12: migração para a versão final
- Removidos do código ativo os fluxos, telas e templates da beta (marcação `beta-final`). Mantidas telas de abertura, travas de
  gasto (loja, Recover LP, falta de LP) e o 503: vieram da beta e NÃO foram validadas na final.
- Battle 4 (Ninja Way Mission > Naruto's Return, 3♥): detalhe (Next) -> squad (OK ♥3) -> batalha (~2 min) -> Result (Touch) -> itens
  (Touch) -> "Confirm Mission" [Try Again ♥3 | Yes]. Level Up aparece sobre o Result e enche os corações (27 -> 28/28).
- Modo de batalha tem três estados (usuário): Manual, Semi-Auto (só golpe), Auto (golpe + skills). Exigir texto exatamente "auto".
- Execução de 15/12: 15 partidas (2 à mão + 13 pelo fluxo), ~30 min para as 13. As "DERROTA" do log dessa execução eram vitórias
  (a área do "Acquired EXP" estava errada; corrigida).

## 18/12: Attack Mission > Team Battle (`flows/attack_mission.py`)
- Caminho: home > Mission (1345,350) > Regular > card "Assault the Fortresses" > aba Team Battle > botão Team Battle > lista.
- Lista: até **8** equipes (2 colunas x 4 linhas). Entra na de menor bracelete com vaga. "Caution" Yes = 1 shuriken verde
  (5 no HUD, recarga ~2,5 min mostrada acima). Falhar ao entrar ou sair da sala não gasta. Sala: seta volta na hora, sem custo.
- Yes: tocado no quadro em que o título "Caution" aparece (template, ~1 s após tocar na equipe). Toque cego NÃO: com 8 equipes a
  posição do Yes cai no card da 4ª linha. Shurikens contados antes (0 = espera a recarga; popup de compra = recusa).
- Batalha: Auto; skill de velocidade quando pronta + `skill_atraso_s`, só com chakra >= `skill_chakra_minimo_pct` (% do máximo:
  vale para qualquer conta). Result: "Win Bonus" = vitória.
- Selo: ícone de efeito "chakra selado" (hexágono roxo com X vermelho) na fileira embaixo da vida; o círculo escuro fica nos pés.
  Escurecer skills NÃO serve (recarga, falta de chakra e animações de jutsu também escurecem). "TARGET" vermelho no topo direito =
  inimigo lutando. Fuga (opcional, em teste): círculos no joystick (qualquer ponto do lado esquerdo inferior; mexer sobrescreve o
  Auto e ao soltar ele volta).
- Líder saiu: balão "Squad Leader left the mission." por cima da sala (cobre um card e bloqueia a seta). Toca no texto do
  balão; se não fechar, Esc. Rede: sala por mais de 75 s sem começar = sai e procura outra equipe.
- Erro do jogo no meio da batalha: popup "Error / Unknown error during mission. Returning to title." (o "Auto" continua legível
  embaixo). OK -> tela preta -> dica -> título "Ninja Voltage ReAnimation" (parado até um toque) -> NOW LOADING -> home.
  A partida não conta como vitória nem derrota.
- Selo: tem de ser EXATAMENTE o ícone da chama de chakra com X (outros debuffs também são hexágonos, alguns com X): ícone >= 0,90,
  desenho do miolo >= 0,90 e X vermelho. Fuga vista ao vivo às 12:28 (selo de ~8 s com TARGET).
- Testes de 18/12: 11 partidas, 11 vitórias.
- Paradas: derrotas > vitórias a partir de 3 derrotas, ou 4 derrotas seguidas (pega quebra no meio de execução longa).
- Motor: o guard nunca sai do jogo com o cabeçalho visível; o fluxo pode dizer ao preflight que conhece a tela (`conhece_tela`).
  Trap: `[batalha] trap_toques_por_conferencia` (padrão 2; com 1 demorava a soltar) e só para de apertar com o ícone sumido
  por 0,4 s (ele pisca; antes saía no 1º quadro sem ele e apertava em rajadas separadas).

## 18/12: comportamento de batalha compartilhado (`nxb/combate.py`)
- Skill de velocidade (atraso, reserva de chakra em %), observação de selo/TARGET e fuga em círculos saíram do Attack Mission
  e valem para toda missão (hoje: `attack_mission` e `repetir_fase`). Novo fluxo com batalha: `Combate(self.name, SAIDA)`,
  `reset()` ao começar, `tick(ctx, f)` a cada quadro, `resumo()` ao acabar.
- Configuração em `[batalha]` (vale para todos); `[fluxo.<nome>]` com a mesma chave vence só naquele fluxo.
- `so_na_batalha=True` (repetir_fase) só age com o botão de pausa na tela (o laço também passa pelo Result/popups, e a skill
  tocada ali seria um toque perdido). O Team Battle não tem esse botão e usa a checagem do modo Auto.
- Result do Attack Mission: vitória = "Win Bonus" + estrela do 1º objetivo dourada; divergência conta derrota. Derrota vista (print do irmão, 18/12): a página 2 do Result mantém o rótulo
  "Win Bonus" com valor 0 e sem itens, por isso só o texto não basta; o valor (maior lido na página, OCR em escala 2) tem de ser > 0.

## 18/12: aviso "Squad Leader left the mission" fora da sala
Aparece também depois que a sala fecha, sobre o mapa da missão (parou o fluxo 2x como tela desconhecida). O fluxo o reconhece
em qualquer tela; um toque no texto fecha e volta à lista de equipes (conferido ao vivo).

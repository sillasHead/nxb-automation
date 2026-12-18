# NxB — contexto do projeto (leia primeiro)

> Arquivo canônico para QUALQUER agente/IA. `CLAUDE.md` apenas importa este arquivo.

Ferramenta **local** de automação para *Naruto x Boruto Ninja Voltage* (**versão final**, lançada em 12/2026) no **BlueStacks 5 (Windows)**.
O dono e o irmão jogam a versão final. O dono ENSINA os fluxos aos poucos: **não presuma regras do jogo nem implemente fluxos antes da
instrução dele.** Idioma de trabalho: português (BR); o jogo está em inglês. Nada pode depender da conta/personagem.

**A versão beta acabou.** Fluxos, telas e notas dela: marcação Git `beta-final` e `docs/beta/` (só como modelo para portar; nada
de lá vale como verdade sobre o jogo final).

## Regras inegociáveis
- Sem ADB/root/modificar jogo, memória ou rede. Só captura de janela + PostMessage. Sem IA/API paga em runtime.
- **Premium = gemas vermelhas (shinobite).** Nunca gastar sem autorização explícita. Proibidos sempre: "+" do HUD, Recover LP,
  Ticket/Insta-Achieve, "+" de Rations, Log out. Corações só com `ctx.allow={"hearts"}` dentro de um Flow; sem corações, ESPERAR.
- Funcionar em segundo plano. Todo clique confirmado visualmente (`ctx.click`, nunca `ctx.ptr.click` ao explorar).
- Nada é fixo: âncoras estáticas de UI (nunca personagem/banner/número); esperar por condição, nunca `sleep` fixo.
- Funciona na conta de QUALQUER pessoa (o irmão também usa): limites relativos (% do máximo, comparação com a própria
  partida), nunca números da conta (CP, HP, poder, quantidade de itens).

## Repositório e instalação
https://github.com/sillasHead/nxb-automation (público). `setup.bat` instala, `run.bat <comando>` roda, `NxB.bat` abre a interface.
Não commitar logs/ nem .venv/.

## Como rodar
`.venv\Scripts\python -m nxb` `gui | doctor | audit | frame NOME | snap --out f | template NOME X Y W H | run <fluxo>`.
Pausar Ctrl+Alt+P, parar Ctrl+Alt+S. Coordenadas sempre canônicas 1600x900.

## Mapa do código
Motor: `nxb/window` `capture` `inputs` `vision` `ocr` `engine` (Ctx/Flow) `guard` `recovery` `nav` `control` `runstate` `safety`
`results` `limpeza` `gui` `hud` (corações) `combate` (batalha compartilhada: skill de velocidade, selo/TARGET e fuga; todo fluxo com batalha usa). Telas: `nxb/screens.py` (prefixo `of_` = aprendidas na final). Fluxos: `flows/repetir_fase`
(Battle 4 pelo Try Again), `flows/attack_mission` (Team Battle) e `flows/start` (abrir o jogo; vem da beta, ainda não validado na final). Configuração: `config.toml` +
`config.local.toml`. Módulos da beta sem fluxo hoje, guardados para portar: `rotas`, `summon_items`, `drop_items`.

## Telas e templates
Ao aprender uma tela: várias âncoras com ROI, frame em `assets/frames/<tela>__<descricao>.png` e `python -m nxb audit` sem divergências.

## Atualizar o contexto (toda sessão)
AGENTS.md, docs/PENDENCIAS.md, docs/DECISOES.md, config.toml e README.md; depois audit, commit e push.
Detalhes: docs/DECISOES.md · docs/PENDENCIAS.md · docs/BLUESTACKS.md (emulador, continua válido).

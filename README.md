# NxB Automation

Automação **local** para *Naruto x Boruto: Ninja Voltage* no **BlueStacks 5 (Windows)**. Sem ADB, sem root, sem modificar o jogo.
Funciona em segundo plano (pode usar o PC normalmente; só **não minimize** o BlueStacks — ele pode estar coberto por outras janelas).

## Instalar (uma vez)
1. Baixe o projeto (botão verde **Code > Download ZIP**, ou `git clone`) e extraia.
2. Dê dois cliques em **`setup.bat`**. Ele instala o Python 3.12 (via winget, se faltar), cria o ambiente e as dependências e roda um teste.
   (Deixe o BlueStacks aberto com o jogo para o teste final.)

> Pelo PowerShell, digite com `.\` na frente: `.\setup.bat`, `.\run.bat`, `.\NxB.bat` (ou dê dois cliques nos arquivos pelo Explorer).
un.bat` (ou dê dois cliques nos arquivos pelo Explorer).
> Se o setup disser que não achou o Python logo depois de instalá-lo, feche o terminal, abra outro e rode de novo.

## Usar
- **`NxB.bat`** (dois cliques) — abre a **interface**: escolha o fluxo, as rodadas e clique **Iniciar**. Mostra ao vivo a etapa,
  rodadas, vitórias/derrotas, corações, estoque de LP, item obtido (total e por hora) e o log. Botões **Pausar** e **Parar**.
  Abas: **Farm** (controle + painel + atividade recente), **Log** (log completo), **Arquivos** (prints de falhas/derrotas,
  telas a ensinar com o texto lido, level up, drops, execuções — com prévia) e **Configurações**.
  A aba **Configurações** muda as opções principais (inclusive o **dash/canto**, experimental) (grava no `config.local.toml`, vale a partir da próxima rodada).
  Pode fechar a interface: o farm continua rodando; ao abrir de novo, ela mostra o farm em andamento. Barra vermelha
  "PRECISA DE VOCÊ" = o script parou por algo que exige você (o motivo aparece nela e no log).
- Fluxo **Ryo Summon 10x**: faz Summon > Outro > Ryo Summon > 10x (10.000 Ryo por lote) quantas vezes você pedir em
  **Rodadas** (= lotes) e mostra quanto ganhou de cada item. Gasta só Ryo, nunca gemas vermelhas. Para sozinho se o Ryo não der
  (ou ficar abaixo do mínimo que você escolher) e se o chakra for passar do máximo. Itens que ele nunca viu são aprendidos na
  hora (nome pelo atributo e nível, ex.: "Técnica nv.3", com o ícone na interface); dá para renomear em `assets/summon_items/items.json`.
- **Repetir o estágio selecionado**: abra a lista de estágios de qualquer missão, marque o estágio e rode. Ele confere a linha marcada antes de cada rodada (estágio esgotado = para). Sem corações, aprende sozinho o caminho até a missão, busca o LP na Coleta e volta (caminhos em `rotas.local.json`). Estágios pagos com bilhete (ex.: Missão de Aquisição do Item do Conselho de Ligação) também: gasta 1 bilhete por rodada e para quando acabarem.
- **Itens ganhos nas missões** (opcional, desligado): em Configurações > Resultado, ligue "Reconhecer os itens ganhos". Depois de
  cada rodada ele lê a tela de recompensa (rolando a lista, se houver mais itens), soma a quantidade de cada item no painel e
  grava em `logs/itens.jsonl`. Itens novos são aprendidos na hora com nome provisório (ex.: "Item 7 (azul)", "Carta 12 (moldura
  verde)"); dá para renomear em `assets/drop_items/items.json`. Custa alguns segundos por rodada.
- **`run.bat`** (dois cliques) — **menu no terminal** (alternativa): escolha o fluxo com as setas ↑/↓ e Enter.
- `run.bat doctor` — confere se tudo está ok.
- `run.bat start` — leva o jogo até a tela inicial.
- Se você usar o BlueStacks enquanto o script roda, ele **pausa sozinho** e retoma alguns segundos depois que você parar.

## Configurar
O jeito mais fácil é a aba **Configurações** da interface (`NxB.bat`).
Configurações pessoais (o seu personagem, onde está a skill de dash etc.) vão em **`config.local.toml`** (a interface cria/atualiza
esse arquivo; à mão: copie `config.local.exemplo.toml` com esse nome e edite). Ele vale só no seu PC e sobrescreve o `config.toml`.

Edite **`config.toml`** (bloco de notas): limite de derrotas seguidas, tentativas em erros, reabrir o jogo ou não, tempo de espera em
manutenção, pausa quando você mexe etc. Cada opção tem um comentário explicando.
Pode editar com o script rodando: ao salvar, as mudanças valem a partir da próxima rodada.
- Pausar/retomar: **Ctrl+Alt+P** · Parar: **Ctrl+Alt+S**.
- Logs e screenshots de falha ficam em `logs/`.

## Se parar ou se você interromper (Ctrl+C / Ctrl+Alt+S)
Pode rodar de novo a qualquer momento: o script olha a **tela atual** e continua dali (não depende de onde parou). Só uma cópia roda por vez.
Se ele parar sozinho por algo que só você resolve (BlueStacks fechado, jogo pedindo atualização, login), toca um bipe e escreve o
motivo em `logs/STATUS.txt`.

## Personagem (perfil)
No fim do `config.toml` há **perfis de personagem** (`[perfil.naruto_final_showdown]` etc.): quais skills usar e onde ficam.
Escolha o perfil em `[farm] perfil = "..."`. Usando outro personagem, copie um bloco de perfil e ajuste.

## Aprendizado do script (tempo do dash)
O script mede em cada batalha quanto tempo leva do canto até o chefe aparecer e usa a mediana das últimas 12 batalhas.
Essas medições ficam em `logs/battle_events.jsonl` e continuam valendo depois de fechar o script.
**Para recomeçar o aprendizado do zero** (ex.: mudou de personagem/time ou de mapa), apague o arquivo `logs/battle_events.jsonl`
com o script parado.

## Onde olhar quando algo der errado
| Arquivo | Para quê |
|---|---|
| `logs/STATUS.txt` | **Comece aqui.** O motivo da última parada que precisa de você (BlueStacks fechado/travado, jogo pedindo atualização, tela desconhecida, derrotas demais...). |
| `logs/nxb.log` | Registro completo de tudo que o script fez, com horário. |
| `logs/telas_a_ensinar.txt` | Lista das telas que o script não conhecia (data, print e texto lido). |
| `logs/unknown/` | Prints (e o texto lido) de telas que o script não conhece. Mande para ensinar a tela nova. |
| `logs/failures/` | Prints dos momentos em que um passo falhou. |
| `logs/derrotas/` | Print da tela de resultado de cada derrota. |
| `logs/drift/` | Possíveis mudanças de layout do jogo (atualizações). |
| `logs/stats.jsonl` | Estatísticas de cada execução (rodadas, vitórias, derrotas, tempos). |

## Segurança
Nunca gasta gemas vermelhas (shinobite). Nunca faz login/logout. Se algo inesperado acontecer, para e salva um screenshot.

Para desenvolvedores / contexto do projeto: veja `CLAUDE.md` e `docs/`.

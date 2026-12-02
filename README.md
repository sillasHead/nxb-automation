# NxB Automation

Automação **local** para *Naruto x Boruto: Ninja Voltage* no **BlueStacks 5 (Windows)**. Sem ADB, sem root, sem modificar o jogo.
Funciona em segundo plano (pode usar o PC normalmente; só **não minimize** o BlueStacks — ele pode estar coberto por outras janelas).

## Instalar (uma vez)
1. Baixe o projeto (botão verde **Code > Download ZIP**, ou `git clone`) e extraia.
2. Dê dois cliques em **`setup.bat`**. Ele instala o Python 3.12 (via winget, se faltar), cria o ambiente e as dependências e roda um teste.
   (Deixe o BlueStacks aberto com o jogo para o teste final.)

## Usar
- `run.bat doctor` — confere se tudo está ok.
- `run.bat start` — leva o jogo até a tela inicial.
- Pausar/retomar: **Ctrl+Alt+P** · Parar: **Ctrl+Alt+S**.
- Logs e screenshots de falha ficam em `logs/`.

## Se parar ou se você interromper (Ctrl+C / Ctrl+Alt+S)
Pode rodar de novo a qualquer momento: o script olha a **tela atual** e continua dali (não depende de onde parou). Só uma cópia roda por vez.
Se ele parar sozinho porque precisa de você, toca um bipe e escreve o motivo em `logs/STATUS.txt`.

## Segurança
Nunca gasta gemas vermelhas (shinobite). Nunca faz login/logout. Se algo inesperado acontecer, para e salva um screenshot.

Para desenvolvedores / contexto do projeto: veja `CLAUDE.md` e `docs/`.

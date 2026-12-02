# Como o BlueStacks 5 se comporta (medido neste projeto)

Versão observada: BlueStacks 5.22.296 (instância Pie64, Android 1600x900 @240 dpi), Windows 11, monitor 1920x1080 a 100%.

## Janelas (HWND)
- Topo: `Qt672QWindowIcon`, título "BlueStacks App Player", processo `HD-Player.exe`. Inclui barra superior, barra de anúncios à esquerda
  e barra lateral direita.
- Filho "HD-Player" (`Qt672QWindowIcon`): recebe as mensagens de mouse. Filho `BlueStacksApp`: superfície do Android (alvo da captura).
  Os dois têm o mesmo retângulo. Handles mudam a cada abertura: resolver sempre por processo + classe.
- "BlueStacks Keymap Overlay" (WASD na tela) é uma janela separada: não aparece na captura do render nem intercepta PostMessage.

## Captura
- `PrintWindow(PW_RENDERFULLCONTENT)` no `BlueStacksApp`: ~27 ms/frame, funciona com a janela coberta; NÃO funciona minimizada.
- mss/DXcam capturam a tela (mostram o que estiver por cima): descartados. WGC só aceita a janela de topo (inclui moldura).
- **Letterbox**: o Android fica sempre em 16:9. Se a área do render muda de proporção (ex.: a barra de anúncios muda de largura), aparecem
  faixas pretas (ex.: 1745x998 com 16 px pretos no topo). `capture.content_rect` detecta a área real e os cliques usam a mesma área.

## Janela: maximizar
- **Nunca** usar `ShowWindow(SW_MAXIMIZE)`, `SetWindowPos` ou `MoveWindow`: a janela Qt sem moldura fica maior que a tela e deslocada
  (observado: origem -318,-49, largura 2095; o retângulo "restaurado" também fica corrompido), e os cliques passam a cair errado.
- Usar o **botão de maximizar do próprio BlueStacks** (barra superior, 82 px da borda direita, y=17 a 96 dpi), que alterna maximizar/restaurar;
  confirmar pela geometria (placement maximizado + retângulo = área útil do monitor).
- Com a janela restaurada (não maximizada) captura e cliques no jogo funcionam; só a barra de anúncios muda de largura (288 vs 317 px).

## Cliques (PostMessage no "HD-Player")
- Não mexe no cursor nem rouba foco; funciona com a janela coberta.
- É preciso **hover**: WM_MOUSEMOVE, pausa 0,12–0,25 s, depois DOWN. Sem a pausa o launcher (Home do BlueStacks) ignora o clique.
- Duração do toque: 0,1–0,3 s funciona; **≥ ~0,4 s vira long-press** e falha no ícone.
- Às vezes o HD-Player para de aceitar QUALQUER clique (no jogo e na Home do BlueStacks) até receber WM_ACTIVATE/NCACTIVATE/SETFOCUS +
  MOUSELEAVE (`Pointer.wake`). Validado nos dois casos. (Uma conclusão anterior de que o wake atrapalhava no launcher estava errada:
  o problema real era a falta da pausa de hover.) O wake é enviado antes de clicar após >15 s parado e antes de cada nova tentativa.
- Arrastar (rolar listas) funciona com DOWN + vários MOVE com MK_LBUTTON + UP.
- Ao abrir a Home do BlueStacks, esperar ~2 s (animação) antes de clicar no ícone; se não responder, reabrir a Home pelo botão.

## Barra superior do BlueStacks (botões, coordenadas da janela de topo a 96 dpi)
- Posição relativa à **borda esquerda da área do jogo**: Voltar dx≈212, Home dx=244, Recentes dx=276, y=17 (constante maximizado ou não).
- Lado direito (relativo à borda direita): minimizar ≈ -114, maximizar = -82, fechar ≈ -50.
- O "Voltar" do BlueStacks = tecla Back do Android (pode abrir diálogo de sair do jogo): não usado por padrão.

## Home do BlueStacks e Recentes
- Home: barra de busca "Search for games & apps", ícones (Store, System apps, NxB NV: Reborn) e anúncios que mudam.
- Recentes: cards dos apps + "CLEAR ALL" (fecha todos). A ordem dos cards varia.

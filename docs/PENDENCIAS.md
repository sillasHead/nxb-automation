# Pendências (versão final). Histórico da beta: docs/beta/PENDENCIAS.md

- [x] `repetir_fase`: Battle 4 em laço.
- [ ] Mapear o menu: home > Mission > Regular > Ninja Way Mission > Naruto's Return > Battle 4.
- [ ] Generalizar `repetir_fase` para qualquer fase aberta (hoje exige "Battle 4").
- [ ] Validar na final: abertura do jogo, popups de login, home, loja, Recover LP, falta de LP.
- [ ] Ver ao vivo: derrota, falta de corações, troca de Semi-Auto/Manual para Auto.
- [x] `attack_mission`: Team Battle em laço (11/11 vitórias em 18/12).
- [ ] `attack_mission` ao vivo: derrota, sair da sala com 5 s, "Unable to find a Squad", fechar o aviso do líder (visto, ainda não fechado pelo fluxo), 0 shurikens, efeito da fuga do selo (ela já disparou ao vivo).
- [ ] Depois, conforme o usuário ensinar: Coleta (LP), Ryo Summon, eventos.
- [ ] Irmão: conferir se o fluxo reconhece as telas no PC dele.
- [ ] `attack_mission`: tela de derrota ainda sem amostra. O Result da derrota parece o da vitória; hoje vitória = "Win Bonus" + estrela do 1º objetivo dourada. Ao ver uma derrota, conferir `logs/attack_mission/*_result*.png` e ajustar o critério.
- [ ] `repetir_fase` ao vivo com o `Combate`: skill de velocidade, selo e fuga (ainda só testado offline; Team Battle já visto ao vivo).

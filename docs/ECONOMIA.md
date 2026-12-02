# Economia do farm: o que rende mais (corações × drops × tempo)

## Como comparar duas missões
Para cada missão/estágio, medir (as estatísticas e prints em `logs/resultados/` ajudam):
- `C` = corações por rodada
- `R` = item desejado por rodada (média das VITÓRIAS × taxa de vitória)
- `T` = segundos por rodada (do OK ao próximo OK, incluindo telas de resultado)

Indicadores:
- **por coração** = R / C          -> decide quando os corações são o limite (farm longo/contínuo)
- **por hora**     = R × 3600 / T  -> decide quando o tempo é o limite (sessão curta com corações sobrando)
- corações/hora gastos = C × 3600 / T

## Oferta de corações (medida em 2/12, nível 14-15)
- Regeneração natural: ~1 coração a cada 3-5 min (~12-20/h; confirmar em `logs/lp_medicoes.jsonl`).
- LP armazenado (Coleta de recursos): +1/min (60/h), teto 130, aceito quando falta coração e ao final.
- Level up: restaura e aumenta o máximo (+1).
- Oferta total aproximada: ~72-80/h. Se o farm gasta mais que isso por hora, ele passa a ESPERAR corações.

## Medições
| Missão | C | T (s) | Vitórias | R por vitória | Observação |
|---|---|---|---|---|---|
| Roundup — Shura EX | 3 | ~150 (batalha ~100-130) | ~60-70% (≈30 rodadas) | média ≈40.600 (31k-49k, 33 vitórias) + 2 cristais x5 | gasta ~70♥/h |
| Roundup — Estágio 4 | 20 | ~100 (batalha 43-49 s) | 5/6 (4/4 seguidas) | média ≈85.500 (73.500 ou 97.500) + 6 cristais x5 | gasta ~720♥/h |
| Roundup — Estágio 2 | 5 | rápido | — | inconsistente (irmão) | descartado |

## Conta 20♥ x 3♥ (2/12, item laranja; Shura EX 70% de vitória, Estágio 4 ~100%)
- Por coração: Shura EX ≈ 42000 x 0,7 / 3 ≈ **9800/♥**; Estágio 4 ≈ 97500 / 20 ≈ **4900/♥** -> o de 3♥ rende ~2x por coração.
- Por hora (com corações sobrando): Shura EX ≈ 0,7 x 42000 x 3600/150 ≈ **0,7 M/h**; Estágio 4 ≈ 97500 x 3600/80 ≈ **4,4 M/h** (~6x).
- Logo: corações são o limite no longo prazo -> Shura EX. O Estágio 4 só compensa para gastar um ESTOQUE de corações que, de outro
  modo, ficaria parado no teto (ex.: ao voltar depois de horas: coração cheio + 130 armazenados). Alternativa útil: quando o coração
  está no máximo, a regeneração para — usar o excedente rápido no Estágio 4 evita desperdiçar regeneração.
- Falta: mais rodadas do Estágio 4 para a taxa de vitória (o Estágio 4 também dá 6 cristais contra 2 do Shura EX).

## Conclusões até agora
- Farm contínuo (corações limitam): Shura EX (3♥) rende 2,2-3,3x mais POR CORAÇÃO que o Estágio 4 (20♥), se o 20♥ der 2-3x.
- Sessão curta com corações sobrando: misturar 20♥ pode render mais por HORA (depende de T do 20♥ — medir).
- Pendente: medir T e R do Estágio 4 numa vitória; ler a quantidade de drop por OCR na tela de resultado para R automático.

## Fatos confirmados (2/12, 16:45)
- "Aceite" do LP armazenado enche SÓ até o máximo de corações (aceitável +20 com 112 armazenados). O resto fica guardado.
- Recalculado com os dados reais: Shura EX ≈ 0,65 x 40.600 / 3 ≈ **8.800/♥** e ≈ 0,65 x 40.600 x 24 ≈ **0,63 M/h**;
  Estágio 4 ≈ 0,9 x 85.500 / 20 ≈ **3.850/♥** e ≈ 0,9 x 85.500 x 36 ≈ **2,8 M/h**. (Shura 2,3x por coração; Estágio 4 4,4x por hora.)
- Drop agora é lido por OCR em toda vitória: logs/drops.jsonl e stats "drop_total" (base para o teste de 1 h por estratégia).

## Farm alternado — 1º teste (2/12, 16:56-17:29, 33 min, canto/dash DESLIGADOS)
- 12 rodadas, TODAS no Shura EX (estoque começou em 66 < 100): **11 vitórias / 1 derrota (92%)**, drop médio ≈ 40.000,
  total x440.000 em 33 min (≈ 0,8 M/h). Taxa de vitória sem canto/dash (92%) >> com canto/dash (50-70%): manter desligado.
- Corações: 39 -> 9 em 33 min (≈ -55/h líquido, já contando a regeneração natural).
- LP armazenado: 66 -> 74 (13,7 min) -> 77 (14 min) = **só ~+0,4/min**, NÃO 1/min (o "1 LP cada 01:00" não é a taxa real do
  estoque, ou ela é menor enquanto o coração não está cheio — a confirmar).
- Conclusão provisória: no Shura EX o consumo (~70♥/h) SUPERA a entrada (natural + estoque ~24/h) -> o estoque não enche durante o
  farm; o Estágio 4 só entra quando há sobra acumulada (ex.: depois de horas parado). Os limites 100/40 do farm_alternado já fazem isso.
- Pendente: medir a regeneração natural (cronômetro do HUD) e a taxa do estoque com o coração cheio vs. não cheio.

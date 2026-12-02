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
| Roundup — Shura EX | 3 | ~150 | 7/10 (com canto+dash) | drops x5000-x8000 (+ item da tela 2) | gasto ~70♥/h |
| Roundup — Estágio 4 | 20 | ? (>300 na única tentativa) | 0/1 | x12000-x20000 | falta medir |
| Roundup — Estágio 2 | 5 | rápido | — | inconsistente (irmão) | descartado |

## Conclusões até agora
- Farm contínuo (corações limitam): Shura EX (3♥) rende 2,2-3,3x mais POR CORAÇÃO que o Estágio 4 (20♥), se o 20♥ der 2-3x.
- Sessão curta com corações sobrando: misturar 20♥ pode render mais por HORA (depende de T do 20♥ — medir).
- Pendente: medir T e R do Estágio 4 numa vitória; ler a quantidade de drop por OCR na tela de resultado para R automático.

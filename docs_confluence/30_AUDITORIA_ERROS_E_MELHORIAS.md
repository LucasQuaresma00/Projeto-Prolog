# 30 — Auditoria: erros, riscos e melhorias

> Resultado da comparação entre a documentação (docs 00–28) e o sistema real, mais uma verificação independente do motor.
> Regra seguida: **o motor Prolog não foi alterado** nesta rodada (`diff -r` idêntico ao original). Os pontos matemáticos abaixo ficam documentados e priorizados para uma rodada própria.

## 1. Método

1. Leitura da documentação existente e comparação com o código atual (interface nova, `cenario.py`, `explicar.py`, `store.py`).
2. Correção dos textos que descreviam o sistema antigo (7 páginas, "Busca pura" na interface, etc.).
3. **Oráculo independente** (`audit_oraculo.py`, força bruta em Python puro, sem usar o código do projeto): 400 cenários aleatórios comparados com o motor real.
4. Teste de escala (número de equipamentos × tempo de resposta).
5. Suíte completa: **128 testes pytest** e 33 testes plunit executados nesta rodada.

## 2. Resultado do oráculo

| Propriedade comparada | Divergências em 400 cenários |
|---|---|
| Viabilidade (ok × infactível) | 0 |
| Custo mínimo | 0 |
| Desempate lexicográfico (mesmos inícios) | 0 |
| Validade do habitual | 0 |
| Economia | 0 |
| `clpfd` × `puro` | 0 (fora do caso E1, que o gerador evitou) |

Conclusão: dentro do modelo (slots de 30 min, um dia, um período por equipamento) o motor está correto. Os problemas abaixo são de **modelo**, **bordas** e **escala**, não de busca.

## 3. Achados

Severidade: **A** alta (resultado enganoso ou falha ao usuário) · **M** média · **B** baixa.

| # | Achado | Sev. | Evidência | Situação |
|---|---|---|---|---|
| E1 | `puro` e `clpfd` divergem com 0 tarefas e carga fixa acima do limite: clpfd = infactível, puro = ok | B | oráculo, doc 07 | Documentado; a interface usa só clpfd |
| E2 | Habitual que cruza a meia-noite é inválido (custo nulo), mas `habitual.programacao` traz fim "27:00" e `custo_rs` por tarefa subestimado | M | teste `habitual_apos_meia_noite` | **Mitigado na interface** (não compara custo, explica o motivo); correção real exige mudar o Prolog |
| E3 | Duração arredondada para cima a 30 min: chuveiro de 15 min a 5500 W vira 2,75 kWh em vez de 1,375 kWh (custo 2×) | **A** | doc 03/05 | Aberto. Interface avisa quando a duração não é múltipla de 30 min. Correção: granularidade de 15/10 min (parametrizar 48, 47, 2000.0 etc. em `main.pl`) |
| E4 | Faixas com minutos fora de múltiplos de 30 são truncadas em silêncio (a faixa pode ficar vazia) | M | JSON/CLI | A interface só oferece múltiplos de 30; JSON e CLI continuam sem validação |
| E5 | `incompativeis` com id inexistente ou A = B passa sem erro | B | CLI | Aberto (a interface não expõe incompatibilidades) |
| E6 | Textos de diagnóstico do motor saem em ASCII sem acentos | B | "Potencia simultanea de 6.60 kW" | Aberto; cosmético. Interface exibe como veio, para não reescrever o que o Prolog disse |
| E7 | Sem tarefas noturnas: nada atravessa a meia-noite; modelo de um único dia | M | modelo | Limitação de projeto, documentada |
| E8 | Doc 07 citava opção "Busca pura" na interface | M | docs | **Corrigido** |
| E9 | `planejar --residencia 2` falha (“residencia sem distribuidora definida”): a CLI não planeja o cenário novo | M | CLI | Aberto; sugestão: comando que use `montar_requisicao_cenario` |
| E10 | Docs 16 e 17 mencionam classe/capacidade | B | docs | **Falso alarme**: são colunas reais dos dados ANEEL (`DscClasse`) e do catálogo Inmetro (classe de eficiência, capacidade). Pertencem ao módulo de dados, que a interface nova não usa |
| E11 | `dados/residencias.json` entregue contém a demonstração antiga (`modalidade: convencional`) | B | arquivo | Intencional: o cenário novo é criado na 1ª abertura, sem tocar nos dados antigos |
| E12 | Versão do Streamlit na doc 23 (1.67) é a testada aqui; requisitos dizem `>=1.50` | B | requirements | Documentado; recomenda-se fixar a faixa testada |
| E13 | **Escala**: 16–18 equipamentos < 1 s; 20–22 equipamentos de 1 a 12 s (alguns > 25 s); 24 estouraram 120 s | **A** | medições | Mitigado: tempo limite de 60 s vira mensagem clara na interface. Opções: limitar equipamentos, `labeling` com limite de tempo, estratégia por blocos |
| E14 | Percentual de economia é relativo só ao custo programável, não à fatura inteira | B | `economia/4` | Documentado nos rótulos |
| E15 | Testes de interface no navegador (Playwright) foram manuais, fora da suíte | M | processo | Aberto; AppTest cobre a lógica das páginas, não o visual |

## 4. Correções feitas nesta rodada (sem tocar o Prolog)

- `explicar.py`: o posto tarifário só é citado quando o aparelho fica inteiro em um posto nos dois horários (antes dizia "mesmo posto" para um ar-condicionado de 3 h que atravessa postos).
- `explicar.py`: habitual que cruza a meia-noite não gera mais afirmação de economia por aparelho; ganhou teste.
- `explicar.py`: alternativas descartadas mostram o nome do equipamento, não o id.
- `app.py`: texto do conflito mínimo agora diz que é mínimo **por inclusão** e que podem existir outros.
- Documentação: esquemas JSON completos, cadeia "falha vira infactível", predicados faltantes, divergência puro × clpfd, interface de 3 páginas, contagem de testes.

## 5. Atualização de documentos

Docs 16 e 17 não precisaram de ajuste (ver E10). Docs 00, 22 e 28 e o README passaram a registrar **128** testes (23 em `test_planejamento.py`).

## 6. Backlog de melhorias priorizado

**P1 — corrige resultado ou falha**
1. Granularidade de 15 min (ou 10) parametrizada no Prolog — resolve E3, e facilita E2/E7.
2. Estratégia de escala (E13): limite de equipamentos na interface ou busca com tempo máximo que devolve a melhor solução encontrada, marcada como "não provada ótima".
3. Habitual que cruza a meia-noite: invalidar também o `custo_rs` por tarefa no Prolog (E2).

**P2 — robustez**
4. Validar minutos das faixas e `incompativeis` no motor (E4, E5).
5. Comando de CLI para planejar o cenário novo (E9).
6. Tarefas que atravessam a meia-noite (E7).
7. Acentuação dos textos do motor (E6).

**P3 — produto**
8. Salvar e comparar vários cenários.
9. Exportar o plano (PDF/CSV).
10. Incluir testes de navegador na suíte (E15) e fixar a faixa do Streamlit (E12).
11. Alinhar `puro` ao `clpfd` para L < 0 (E1).

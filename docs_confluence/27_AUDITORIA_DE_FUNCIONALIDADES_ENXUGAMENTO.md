# 27 — Auditoria de funcionalidades: o que foi removido e por quê

> Princípio: cada campo, indicador, gráfico ou botão precisa (1) influenciar um cálculo ou (2) ajudar o usuário a decidir como economizar. Existir na base de dados não basta.
> Onde este documento contradiz os docs 12, 14, 17, 20, 21 e 26, **vale este**. Testes: 105 pytest + plunit passando.

## 1. Critérios aplicados a cada elemento

Influencia cálculo? · Ajuda a decidir? · É usado em outra funcionalidade? · Melhora a experiência? · Há alternativa mais simples? Antes de remover, foram verificadas as dependências em Prolog, Python, UI, dados e testes.

## 2. Removido

| Elemento | Motivo (verificado no código) | Onde |
|---|---|---|
| **Classe de eficiência (A+++, A, B…)** e o selo colorido | Nenhum cálculo, plano ou recomendação usa; só era exibida. Saiu da UI, do cadastro, do importador PBE e do CSV | `app.py`, `store.py`, `inmetro.py`, `datasets/catalogo_equipamentos.csv` |
| **Capacidade** (434 L etc.) e **data de atualização** do catálogo | Sem uso em cálculo ou decisão; a potência (W ou kWh/mês) já basta | idem |
| **Categoria "Limitado"** | O motor tratava igual a "flexível": o que restringe é a **janela de horário**, não a categoria. Agora só **Programável** e **Carga fixa**. Dados antigos com "limitado" continuam aceitos e são exibidos como Programável | `app.py`, `store.py`, `seed.py`, CSV |
| **Campos `ponta_ini_min`/`ponta_fim_min` da residência** | Código morto: o cenário sempre envia as faixas reais (`postos.py`). O motor mantém a entrada antiga só por compatibilidade (testes plunit) | `store.py` |
| **Histórico de planejamentos** (`dados/historico/`) | Gravado a cada plano, mas nenhuma tela ou comando lia; só crescia | `store.py`, `cli.py`, `app.py` |
| **Seletor "Motor de cálculo (puro)"** | É ferramenta de verificação/estudo, trava com muitos aparelhos e não ajuda o usuário; segue disponível na CLI (`--motor puro`) e nos testes | `app.py` |
| **Expander "Programação habitual (comparação)"** | Repetia o gráfico de custo habitual × otimizado; ficou só o aviso se o horário habitual violar restrições | `app.py` |
| **Gráfico "kWh por posto: habitual × otimizado"** (Planejar) | Redundante com o gráfico de custo por aparelho e com o Resumo | `app.py` |
| **Rodapé técnico** (motor, ms, inferências) | Informação técnica sem uso para o usuário | `app.py` |
| **Cartão "Equipamentos: 4"** (Visão geral) | Contagem sem relação com economia | `app.py` |
| **Cartão "Consumo na ponta"** (Visão geral e Consumo mensal) | Duplicava a barra por posto; em Consumo mensal também duplicava a Visão geral | `app.py` |
| **Resumo do mês dentro de "Consumo mensal"** | Repetição da Visão geral; a página agora só mostra o impacto do aparelho novo | `app.py` |
| **Coluna "Selecionada"** (tabela de bandeiras) | A bandeira escolhida já aparece no contexto e no cartão de custo | `app.py` |
| **Fonte repetida no diálogo de adicionar** | Já existe no Catálogo | `app.py` |

## 3. Simplificado

| Antes | Depois |
|---|---|
| Consumo mensal: tabela Atual / Com aparelho / Diferença por posto (mostrava "+0,0 kWh") | Só o **acréscimo**, e apenas nos postos em que o aparelho realmente consome |
| Custo por bandeira: Atual / Com aparelho / Diferença | Só o **acréscimo por bandeira** |
| Visão geral: 4 cartões | 3 cartões: **consumo, custo e economia possível** |

## 4. Acrescentado (oportunidade de economia)

- **"Economia possível no mês"** na Visão geral (verde): soma, nos dias úteis e fins de semana, da economia do plano frente ao horário habitual. Mostra "n/d" se os aparelhos não tiverem horário habitual. (`mensal.estimar_mes` → `economia_rs`.)

## 5. Mantido (e por quê)

| Elemento | Justificativa |
|---|---|
| Potência, duração, janela, dias, quantidade, categoria Programável/Carga fixa | Entradas do motor |
| Horário habitual | Base do cálculo da economia |
| Limite de potência, distribuidora, modalidade, bandeira, mês | Entradas do cálculo de custo |
| Custo por bandeira (Visão geral) | Ajuda a prever o risco de a bandeira mudar |
| Gráfico de custo habitual × otimizado, linha do tempo 24 h, Resumo | Mostram **o que fazer** e **quanto se economiza** |
| "Por que horários mais baratos foram descartados" | Explica restrições que impedem economia maior |
| Comparar tarifas e "Tarifas usadas e vigência" | Decisão convencional × branca e transparência da conta |
| Catálogo (potência, uso típico, fonte) | Dá valores reais de referência para cadastrar |
| Avisos e fontes dos dados | Transparência (aproximações, "sem tributos") |

## 6. Compatibilidade

- Arquivos `dados/` antigos continuam abrindo: campos extras no JSON são ignorados e `limitado` é tratado como programável. A pasta `dados/historico/` antiga pode ser apagada.
- Testes ajustados: removidos os de histórico; o de catálogo agora garante que `classe_eficiencia`, `capacidade` e `data_atualizacao` não existem mais.

## 7. Candidatos para revisão futura

Hora de início habitual como campo obrigatório de qualidade para a economia; unificar "Comparar tarifas" e "Configurações" se a modalidade passar a ser escolhida automaticamente; remover `feriados` da CLI se ninguém usar.

/*  Testes do motor Prolog (plunit).
    Executar:  swipl -q -g run_tests -t halt tests/prolog/test_motor.pl
*/
:- use_module(library(plunit)).
:- ensure_loaded('../../prolog/main').

% ------------------------------------------------------------ utilitarios
tarifa_branca(_{branca: _{fora_ponta: 0.65, intermediario: 0.95, ponta: 1.40}}).

eq(Id, P, Dur, Ini, Fim, _{id: Id, potencia_w: P, categoria: flexivel,
                           duracao_min: Dur, janela_ini_min: Ini, janela_fim_min: Fim}).

geladeira(_{id: geladeira, potencia_w: 150, categoria: fixo}).

% Exemplo de referencia (secao 4 da especificacao).
ref_eqs([G, L, A, C]) :-
    geladeira(G),
    eq(maquina_lavar,   1000, 120,  480, 1320, L),
    eq(ar_condicionado,  900, 240, 1080, 1380, A),
    eq(chuveiro,        5500,  30, 1140, 1260, C).

req(Mod, Lim, Eqs, Req) :-
    tarifa_branca(TB),
    (   Mod == branca -> Tar = TB.put(convencional, 0.80) ; Tar = _{convencional: 0.80} ),
    Req = _{modalidade: Mod, tarifa: Tar, limite_potencia_w: Lim, equipamentos: Eqs}.

resolve_req(Req, Motor, R) :-
    carrega(Req), prepara_precos,
    tarefas(Ts), pares_incompativeis(Ts, Pares), limite_efetivo(L),
    resolve(Motor, Ts, L, Pares, R).

starts(Prog, Pairs) :- findall(Id-S, member(inicio(Id,S), Prog), Pairs).

:- begin_tests(tempo).

test(duracao_arredonda_para_cima) :-
    duracao_slots(30, 1), duracao_slots(31, 2), duracao_slots(45, 2),
    duracao_slots(120, 4), duracao_slots(1, 1).
test(janela_so_encolhe) :-
    janela_slots(490, 1320, 17, 44),        % 08:10 -> slot 17 ; 22:00 -> 44
    janela_slots(480, 1440, 16, 48),
    janela_slots(480, 1335, 16, 44).        % 22:15 -> piso = 44
test(hhmm) :-
    hhmm(0, '00:00'), hhmm(17, '08:30'), hhmm(48, '24:00').

:- end_tests(tempo).

:- begin_tests(tarifas).

test(postos_dia_util, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, 8000, E, R), carrega(R),
    posto_slot(33, fora_ponta), posto_slot(34, intermediario),
    posto_slot(35, intermediario), posto_slot(36, ponta), posto_slot(41, ponta),
    posto_slot(42, intermediario), posto_slot(43, intermediario),
    posto_slot(44, fora_ponta).
test(fim_de_semana_sem_ponta, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, 8000, E, R0), R = R0.put(dia, fim_semana), carrega(R),
    forall(between(0, 47, S), posto_slot(S, fora_ponta)).
test(bandeira_soma_ao_preco, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, 8000, E, R0), R = R0.put(bandeira_adicional, 0.05), carrega(R),
    prepara_precos,
    preco_slot(40, 1450000), preco_slot(0, 700000).

:- end_tests(tarifas).

:- begin_tests(otimizacao).

% Solucao conhecida, verificavel a mao: 1 tarefa de 1 h na janela 17:00-23:00.
% Mais barato = 22:00-23:00 (slots 44,45, fora de ponta): 2 * 1000 * 650000.
test(caso_minimo_conhecido, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    eq(t, 1000, 60, 1020, 1380, E), req(branca, null, [E], R),
    forall(member(M, [clpfd, puro]),
           ( resolve_req(R, M, ok(Prog, Custo, _)),
             Prog == [inicio(t, 44)], Custo =:= 1300000000 )).

test(exemplo_de_referencia, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, 7000, E, R),
    forall(member(M, [clpfd, puro]),
           ( resolve_req(R, M, ok(Prog, Custo, _)),
             starts(Prog, P),
             P == [ar_condicionado-38, chuveiro-38, maquina_lavar-16],
             Custo =:= 18220000000 )).

test(valor_em_reais_confere) :-
    rs(18220000000, X), abs(X - 9.11) < 1.0e-9.

test(pura_e_clpfd_equivalentes, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E),
    forall(member(Lim, [null, 8000, 7000, 6900, 6600]),
           ( req(branca, Lim, E, R),
             resolve_req(R, clpfd, A), resolve_req(R, puro, B),
             (   A = ok(P1, C1, _), B = ok(P2, C2, _) -> P1 == P2, C1 =:= C2
             ;   A == infactivel, B == infactivel ) )).

test(equivalencia_com_incompatibilidade, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, 8000, E, R0),
    R = R0.put(incompativeis, [[maquina_lavar, ar_condicionado]]),
    resolve_req(R, clpfd, ok(P1, C1, _)), resolve_req(R, puro, ok(P2, C2, _)),
    P1 == P2, C1 =:= C2,
    \+ ( member(inicio(maquina_lavar, SA), P1), member(inicio(ar_condicionado, SB), P1),
         sobrepoe(SA, 4, SB, 8) ).

test(determinismo, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, 7000, E, R),
    resolve_req(R, clpfd, ok(P1, _, _)), resolve_req(R, clpfd, ok(P2, _, _)),
    P1 == P2.

test(tarifa_convencional_nao_gera_economia, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs([G, L, A, C]),
    L1 = L.put(habitual_inicio_min, 1140), A1 = A.put(habitual_inicio_min, 1140),
    C1 = C.put(habitual_inicio_min, 1170),
    req(convencional, 8000, [G, L1, A1, C1], R),
    % todas as programacoes validas tem o MESMO custo
    carrega(R), prepara_precos, tarefas(Ts), pares_incompativeis(Ts, Pa), limite_efetivo(Lm),
    findall(Cu, ( programa_puro(Ts, Lm, Pa, P), custo_programacao(Ts, P, Cu) ), Cs),
    sort(Cs, [_]),
    executa(R, Resp),
    Resp.economia.rs =:= 0.0.

test(economia_so_quando_habitual_valido, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs([G, L, A, C]),
    L1 = L.put(habitual_inicio_min, 1140), A1 = A.put(habitual_inicio_min, 1140),
    C1 = C.put(habitual_inicio_min, 1170),
    req(branca, 7000, [G, L1, A1, C1], R),       % habitual excede 7 kW: invalido
    executa(R, Resp),
    Resp.habitual.valida == false,
    Resp.economia.rs == null,
    req(branca, 8000, [G, L1, A1, C1], R2),      % habitual valido
    executa(R2, Resp2),
    Resp2.habitual.valida == true,
    abs(Resp2.economia.rs - 1.5) < 1.0e-9.

test(bandeira_nao_muda_horarios, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, 7000, E, R0), R1 = R0.put(bandeira_adicional, 0.08),
    resolve_req(R0, clpfd, ok(P0, C0, _)), resolve_req(R1, clpfd, ok(P1, C1, _)),
    P0 == P1, C1 > C0.

test(sem_limite_permite_sobreposicao_total, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, null, E, R),
    resolve_req(R, clpfd, ok(P, _, _)), starts(P, S),
    memberchk(chuveiro-SC, S), memberchk(ar_condicionado-SA, S),
    sobrepoe(SC, 1, SA, 8).

:- end_tests(otimizacao).

:- begin_tests(bordas).

test(janela_exata_da_duracao, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    eq(t, 1000, 120, 480, 600, E), req(branca, null, [E], R),   % 08:00-10:00, 2 h
    resolve_req(R, clpfd, ok([inicio(t, 16)], _, _)),
    resolve_req(R, puro,  ok([inicio(t, 16)], _, _)).

test(termina_no_ultimo_slot_do_dia, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    eq(t, 1000, 60, 1380, 1440, E), req(branca, null, [E], R),  % 23:00-24:00
    resolve_req(R, clpfd, ok([inicio(t, 46)], _, _)).

test(duracao_com_arredondamento, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    eq(t, 1000, 45, 480, 1320, E), req(branca, null, [E], R),   % 45 min -> 2 slots
    carrega(R), tarefas([tarefa(t, 1000, 2, 16, 44)]).

test(dia_sem_uso_nao_gera_tarefa, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    eq(t, 1000, 60, 480, 1320, E0), E = E0.put(dias, [fim_semana]),
    req(branca, null, [E], R), carrega(R), tarefas([]).

test(sem_tarefas_programaveis, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    geladeira(G), req(branca, 1000, [G], R),
    resolve_req(R, clpfd, ok([], 0, _)).

:- end_tests(bordas).

:- begin_tests(infactibilidade).

test(limite_apertado_ar_e_chuveiro_em_conflito, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, 6000, E, R),
    forall(member(M, [clpfd, puro]), resolve_req(R, M, infactivel)),
    carrega(R), prepara_precos, tarefas(Ts), pares_incompativeis(Ts, Pa), limite_efetivo(L),
    diagnostico(Ts, L, Pa, diag(_, Rel, Nuc)),
    msort(Nuc, [ar_condicionado, chuveiro]),
    memberchk(relaxar(limite_potencia), Rel),
    memberchk(remover(chuveiro), Rel),
    memberchk(remover(ar_condicionado), Rel),
    \+ memberchk(remover(maquina_lavar), Rel).

test(janela_menor_que_duracao, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    eq(t, 1000, 120, 480, 540, E), req(branca, null, [E], R),   % janela 1 h, ciclo 2 h
    resolve_req(R, clpfd, infactivel),
    carrega(R), tarefas(Ts), diagnostico(Ts, sem_limite, [], diag(Dir, _, [t])),
    memberchk(janela_menor_que_duracao(t, 4, 2), Dir).

test(potencia_individual_acima_do_limite, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, 5000, E, R),                        % chuveiro 5,5 kW
    resolve_req(R, clpfd, infactivel),
    carrega(R), tarefas(Ts), limite_efetivo(L),
    diagnostico(Ts, L, [], diag(Dir, _, [chuveiro])),
    memberchk(potencia_individual_excede_limite(chuveiro, 5500, 4850), Dir).

test(carga_fixa_maior_que_limite, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, 100, E, R),                          % geladeira 150 W
    resolve_req(R, clpfd, infactivel),
    carrega(R), tarefas(Ts), limite_efetivo(L),
    diagnostico(Ts, L, [], diag(Dir, _, [])),
    memberchk(carga_fixa_excede_limite(-50), Dir).

test(incompatibilidade_forcada, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    % duas tarefas de 30 min, ambas com janela de um unico slot (08:00-08:30)
    eq(a, 1000, 30, 480, 510, A), eq(b, 1000, 30, 480, 510, B),
    req(branca, null, [A, B], R0), R = R0.put(incompativeis, [[a, b]]),
    forall(member(M, [clpfd, puro]), resolve_req(R, M, infactivel)),
    carrega(R), tarefas(Ts), pares_incompativeis(Ts, Pa),
    diagnostico(Ts, sem_limite, Pa, diag(_, Rel, _)),
    memberchk(relaxar(incompatibilidades), Rel).

:- end_tests(infactibilidade).

:- begin_tests(validacao).

test(viola_e_valida, [nondet, setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, 7000, E, R), carrega(R),
    valida([inicio(ar_condicionado,38), inicio(chuveiro,38), inicio(maquina_lavar,16)]),
    % lavar as 19:00 junto com ar e chuveiro: 7,55 kW > 7 kW
    viola([inicio(ar_condicionado,38), inicio(chuveiro,38), inicio(maquina_lavar,38)],
          potencia_excedida(_, 7550, 7000)),
    % chuveiro fora da janela 19:00-21:00
    viola([inicio(ar_condicionado,38), inicio(chuveiro,10), inicio(maquina_lavar,16)],
          fora_da_janela(chuveiro, 10, 38, 42)),
    % falta equipamento
    viola([inicio(chuveiro,38)], falta_horario(ar_condicionado)).

:- end_tests(validacao).

:- begin_tests(explicacao).

% Tres cargas de 3 kW, limite 4 kW, janela 20:00-22:00: so 2 slots baratos
% (21:00, 21:30). A tarefa 'a' fica num slot de ponta; os horarios mais baratos
% sao rejeitados pelo limite de potencia.
test(descartadas_citam_potencia, [nondet, setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    eq(a, 3000, 30, 1200, 1320, A), eq(b, 3000, 30, 1200, 1320, B), eq(c, 3000, 30, 1200, 1320, C),
    req(branca, 4000, [A, B, C], R),
    executa(R, Resp), Resp.status == ok,
    member(D, Resp.alternativas_descartadas),
    D.equipamento == a,
    member(M, D.motivos),
    sub_atom(M, _, _, _, 'Potencia simultanea').

:- end_tests(explicacao).

:- begin_tests(entrada).

test(modalidade_invalida, [throws(erro_entrada(_))]) :-
    carrega(_{modalidade: xpto, tarifa: _{}, equipamentos: []}).
test(duracao_invalida, [throws(erro_entrada(_)), cleanup(limpa_fatos)]) :-
    eq(t, 1000, 0, 480, 600, E), req(branca, null, [E], R), carrega(R).
test(janela_invertida, [throws(erro_entrada(_)), cleanup(limpa_fatos)]) :-
    eq(t, 1000, 60, 700, 600, E), req(branca, null, [E], R), carrega(R).
test(id_duplicado, [throws(erro_entrada(_)), cleanup(limpa_fatos)]) :-
    eq(t, 1000, 60, 480, 600, E), req(branca, null, [E, E], R), carrega(R).
test(tarifa_branca_incompleta, [throws(erro_entrada(_)), cleanup(limpa_fatos)]) :-
    carrega(_{modalidade: branca, tarifa: _{branca: _{ponta: 1.0}}, equipamentos: []}).

:- end_tests(entrada).

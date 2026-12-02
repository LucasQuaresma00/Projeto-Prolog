/*  otimizacao.pl -- Otimizacao CLP(FD) e diagnostico de infactibilidade.

    Modelo:  min  sum_i custo_i(S_i)
    onde custo_i(S_i) = element(S_i - Lo_i + 1, TabelaCustos_i)   (tabela pre-calculada
    por slot de inicio, a partir das tarifas), sujeito as restricoes de restricoes.pl.

    Desempate deterministico (reprodutibilidade): entre solucoes de mesmo custo
    minimo escolhe-se a lexicograficamente menor em (S_1, S_2, ...), tarefas em
    ordem de Id.
*/

:- use_module(library(clpfd)).

custo_vars([], [], []).
custo_vars([T|Ts], [t(_,S,_)|Vs], [C|Cs]) :-
    T = tarefa(_, _, D, Lo, Hi),
    Max is Hi - D,
    findall(Ci, ( between(Lo, Max, Sx), custo_inicio(T, Sx, Ci) ), Tab),
    Idx #= S - Lo + 1,
    element(Idx, Tab, C),
    custo_vars(Ts, Vs, Cs).

modelo_custo(Ts, L, Pares, Ss, Custo) :-
    restricoes(Ts, L, Pares, Vs, Ss),
    custo_vars(Ts, Vs, Cs),
    sum(Cs, #=, Custo).

% otimiza_clp(+Ts, +L, +Pares, -Prog, -Custo)
% Fase 1: branch & bound (labeling min) acha o custo otimo.
% Fase 2: fixa o custo e rotula em ordem lexicografica crescente (desempate).
otimiza_clp(Ts, L, Pares, Prog, Custo) :-
    modelo_custo(Ts, L, Pares, S1, C1),
    once(labeling([ff, min(C1)], S1)),
    Custo = C1,
    modelo_custo(Ts, L, Pares, S2, C2),
    C2 #= Custo,
    once(labeling([leftmost, up], S2)),
    maplist(prog_item, Ts, S2, Prog).

prog_item(tarefa(Id,_,_,_,_), S, inicio(Id, S)).

factivel(Ts, L, Pares) :-
    \+ \+ ( restricoes(Ts, L, Pares, _, Ss), once(labeling([ff], Ss)) ).

% ------------------------------------------------------------ diagnostico
% diagnostico(+Ts, +L, +Pares, -Diag)  Diag = diag(Diretas, Relaxamentos, Nucleo)
%   Diretas      : causas detectadas por verificacao direta (regras);
%   Relaxamentos : relaxar qual restricao restaura a factibilidade;
%   Nucleo       : subconjunto MINIMO de equipamentos mutuamente incompativeis
%                  (filtro por delecao: remove-se cada tarefa e testa-se de novo).
diagnostico(Ts, L, Pares, diag(Diretas, Relax, Nucleo)) :-
    findall(M, causa_direta(Ts, L, M), Diretas),
    findall(R, relaxamento(Ts, L, Pares, R), Relax),
    nucleo_minimo(Ts, L, Pares, Nucleo).

causa_direta(_, L, carga_fixa_excede_limite(L)) :-
    L \== sem_limite, L < 0.
causa_direta(Ts, _, janela_menor_que_duracao(Id, D, J)) :-
    member(tarefa(Id,_,D,Lo,Hi), Ts),
    J is Hi - Lo, J < D.
causa_direta(Ts, L, potencia_individual_excede_limite(Id, P, L)) :-
    L \== sem_limite, L >= 0,
    member(tarefa(Id,P,_,_,_), Ts),
    P > L.

relaxamento(Ts, L, Pares, relaxar(limite_potencia)) :-
    L \== sem_limite, factivel(Ts, sem_limite, Pares).
relaxamento(Ts, L, Pares, relaxar(incompatibilidades)) :-
    Pares \== [], factivel(Ts, L, []).
relaxamento(Ts, L, Pares, remover(Id)) :-
    member(tarefa(Id,_,_,_,_), Ts),
    exclude(mesmo_id(Id), Ts, Resto),
    factivel(Resto, L, Pares).

mesmo_id(Id, tarefa(Id,_,_,_,_)).

% Invariante de reduz/5: Core U Pendentes e infactivel.
nucleo_minimo(Ts, L, Pares, Nucleo) :-
    reduz(Ts, [], L, Pares, Nucleo0),
    maplist(id_de, Nucleo0, Nucleo).

id_de(tarefa(Id,_,_,_,_), Id).

reduz([], Core, _, _, Core).
reduz([T|Ts], Core, L, Pares, Out) :-
    append(Core, Ts, Resto),
    (   factivel(Resto, L, Pares)
    ->  reduz(Ts, [T|Core], L, Pares, Out)      % sem T fica factivel: T e necessario
    ;   reduz(Ts, Core, L, Pares, Out)          % T dispensavel
    ).

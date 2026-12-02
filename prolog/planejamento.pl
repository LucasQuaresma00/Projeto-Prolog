/*  planejamento.pl -- Versao "pura" (generate-and-test com poda): recursao
    sobre a lista de tarefas, between/3 + backtracking para explorar horarios,
    negacao (\+) para eliminar combinacoes invalidas.

    Serve (a) para demonstrar backtracking/recursao/negacao e (b) como oraculo
    de equivalencia para a versao CLP(FD) (otimizacao.pl).
    Complexidade exponencial no numero de tarefas: use em instancias pequenas.
*/

% programa_puro(+Tarefas, +Limite, +Pares, -Prog)  -- gera TODAS as programacoes validas
programa_puro(Ts, L, Pares, Prog) :-
    gera(Ts, L, Pares, [], Rev),
    reverse(Rev, Acc),
    maplist(a_inicio, Acc, Prog).

a_inicio(a(Id, S, _, _), inicio(Id, S)).

gera([], _, _, Acc, Acc).
gera([tarefa(Id, P, D, Lo, Hi)|Ts], L, Pares, Acc, Out) :-
    Max is Hi - D,
    between(Lo, Max, S),                       % backtracking sobre horarios
    cabe_potencia(L, P, S, D, Acc),
    \+ conflito_par(Id, S, D, Pares, Acc),     % negacao: nao ha conflito
    gera(Ts, L, Pares, [a(Id,S,D,P)|Acc], Out).

cabe_potencia(sem_limite, _, _, _, _) :- !.
cabe_potencia(L, P, S, D, Acc) :-
    L >= 0, P =< L,
    Fim is S + D - 1,
    \+ ( between(S, Fim, Sl),
         potencia_acc(Acc, Sl, W0),
         W0 + P > L ).

potencia_acc([], _, 0).
potencia_acc([a(_,S,D,P)|R], Sl, W) :-
    potencia_acc(R, Sl, W0),
    (   Sl >= S, Sl < S + D -> W is W0 + P ; W = W0 ).

conflito_par(Id, S, D, Pares, Acc) :-
    member(a(Id2,S2,D2,_), Acc),
    (   memberchk(Id-Id2, Pares) ; memberchk(Id2-Id, Pares) ),
    sobrepoe(S, D, S2, D2).

% melhor_puro(+Ts, +L, +Pares, -Prog, -Custo, -NSolucoes)
% Enumera todo o espaco, guarda a de menor custo. Em empate vale a primeira
% encontrada = lexicograficamente menor em (inicio da tarefa 1, tarefa 2, ...),
% o mesmo desempate usado pela versao CLP(FD).
melhor_puro(Ts, L, Pares, Prog, Custo, N) :-
    Estado = melhor(inf, none, 0),
    (   programa_puro(Ts, L, Pares, P),
        custo_programacao(Ts, P, C),
        arg(3, Estado, N0), N1 is N0 + 1, nb_setarg(3, Estado, N1),
        arg(1, Estado, B),
        (   B == inf -> true ; C < B ),
        nb_setarg(1, Estado, C),
        nb_setarg(2, Estado, P),
        fail
    ;   true
    ),
    Estado = melhor(Custo, Prog, N),
    Custo \== inf.

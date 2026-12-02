/*  restricoes.pl -- Restricoes CLP(FD) do problema de escalonamento.

    Variaveis: S_i = slot de inicio da tarefa i, S_i in Lo_i..(Hi_i - D_i).
    Restricoes:
      * janela de horario  -> dominio de S_i (negacao de horarios proibidos
                              = remocao de valores do dominio);
      * duracao/contiguidade-> tarefa ocupa [S_i, S_i + D_i) sem interrupcao;
      * potencia simultanea -> cumulative/2 com limite = limite - cargas fixas;
      * compatibilidade     -> disjuncao  S_a + D_a #=< S_b  #\/  S_b + D_b #=< S_a.
*/

:- use_module(library(clpfd)).

% restricoes(+Tarefas, +Limite, +Pares, -Vars, -Starts)
% Falha se a instancia for trivialmente infactivel (janela < duracao etc.).
restricoes(Ts, Limite, Pares, Vs, Ss) :-
    cria_vars(Ts, Vs, Ss, Tasks),
    posta_potencia(Limite, Tasks),
    posta_incompativeis(Pares, Vs).

cria_vars([], [], [], []).
cria_vars([tarefa(Id, P, D, Lo, Hi)|Ts], [t(Id,S,D)|Vs], [S|Ss], [task(S,D,E,P,Id)|Tk]) :-
    Max is Hi - D,
    Lo =< Max,                          % a janela comporta a duracao
    S in Lo..Max,
    E #= S + D,
    cria_vars(Ts, Vs, Ss, Tk).

posta_potencia(sem_limite, _) :- !.
posta_potencia(L, Tasks) :-
    L >= 0,
    forall(member(task(_,_,_,P,_), Tasks), P =< L),
    cumulative(Tasks, [limit(L)]).

posta_incompativeis([], _).
posta_incompativeis([A-B|Ps], Vs) :-
    (   memberchk(t(A,SA,DA), Vs), memberchk(t(B,SB,DB), Vs)
    ->  SA + DA #=< SB #\/ SB + DB #=< SA
    ;   true ),
    posta_incompativeis(Ps, Vs).

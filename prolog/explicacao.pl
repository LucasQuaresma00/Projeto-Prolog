/*  explicacao.pl -- Justificativas em linguagem natural geradas pelo motor.

    - motivo_texto/2        : traduz violacoes/causas em frases;
    - descartadas/3         : para cada equipamento, horarios da janela MAIS
                              BARATOS que o escolhido e a regra que os rejeitou
                              (reaproveita viola/2 -- negacao e unificacao).
*/

kw(W, S) :- X is W / 1000.0, format(atom(S), '~2f kW', [X]).

motivo_texto(falta_horario(Id), T) :-
    rotulo(Id, R), format(atom(T), '~w nao possui horario na programacao.', [R]).
motivo_texto(fora_da_janela(Id, S, Lo, Hi), T) :-
    rotulo(Id, R), hhmm(S, HS), hhmm(Lo, HLo), hhmm(Hi, HHi),
    format(atom(T), '~w iniciando as ~w ultrapassa a janela permitida (~w a ~w).', [R, HS, HLo, HHi]).
motivo_texto(potencia_excedida(Slot, W, L), T) :-
    hhmm(Slot, H), kw(W, KW), kw(L, KL),
    format(atom(T), 'Potencia simultanea de ~w as ~w excede o limite de ~w.', [KW, H, KL]).
motivo_texto(simultaneos_incompativeis(A, B), T) :-
    rotulo(A, RA), rotulo(B, RB),
    format(atom(T), '~w e ~w sao incompativeis e funcionariam ao mesmo tempo.', [RA, RB]).
motivo_texto(janela_menor_que_duracao(Id, D, J), T) :-
    rotulo(Id, R),
    format(atom(T), '~w precisa de ~d intervalos de 30 min, mas a janela permitida tem apenas ~d.', [R, D, J]).
motivo_texto(potencia_individual_excede_limite(Id, P, L), T) :-
    rotulo(Id, R),
    format(atom(T), '~w consome ~d W, acima dos ~d W disponiveis (limite menos cargas fixas).', [R, P, L]).
motivo_texto(carga_fixa_excede_limite(L), T) :-
    format(atom(T), 'As cargas fixas (ex.: geladeira) ja excedem o limite de potencia informado (sobra ~d W).', [L]).
motivo_texto(relaxar(limite_potencia), 'Aumentar o limite de potencia simultanea tornaria o problema factivel.').
motivo_texto(relaxar(incompatibilidades), 'Remover as incompatibilidades entre equipamentos tornaria o problema factivel.').
motivo_texto(remover(Id), T) :-
    rotulo(Id, R), format(atom(T), 'Retirar ~w do planejamento tornaria o problema factivel.', [R]).

% descartadas(+Ts, +Prog, -Lista)
% Lista de d(Id, Slot, Custo, Motivos) com ate 3 alternativas mais baratas que a
% escolhida, para cada tarefa, e os motivos pelos quais foram rejeitadas.
descartadas(Ts, Prog, Lista) :-
    findall(D, ( member(T, Ts), descartadas_tarefa(T, Prog, D) ), L0),
    append(L0, Lista).

descartadas_tarefa(T, Prog, Ds) :-
    T = tarefa(Id, _, Dur, Lo, Hi),
    memberchk(inicio(Id, Sesc), Prog),
    custo_inicio(T, Sesc, Cesc),
    Max is Hi - Dur,                         % so alternativas DENTRO da janela
    findall(C-S,
            ( between(Lo, Max, S), S =\= Sesc,
              custo_inicio(T, S, C), C < Cesc ),
            Cand0),
    sort(Cand0, Cand),                       % mais barato primeiro, depois slot
    take(3, Cand, Top),
    findall(d(Id, S, C, Motivos),
            ( member(C-S, Top),
              substitui(Prog, Id, S, Prog2),
              findall(M, viola(Prog2, M), Vs0), sort(Vs0, Vs),
              primeiros_por_tipo(Vs, Vs1),
              maplist(motivo_texto, Vs1, Motivos) ),
            Ds).

substitui([], _, _, []).
substitui([inicio(Id,_)|R], Id, S, [inicio(Id,S)|R]) :- !.
substitui([X|R], Id, S, [X|R2]) :- substitui(R, Id, S, R2).

% Mantem apenas a primeira violacao de cada tipo (evita repetir um slot por linha).
primeiros_por_tipo(Vs, Out) :- pt(Vs, [], Out).
pt([], _, []).
pt([V|R], Vistos, Out) :-
    functor(V, F, _),
    (   memberchk(F, Vistos) -> pt(R, Vistos, Out)
    ;   Out = [V|Out1], pt(R, [F|Vistos], Out1) ).

take(0, _, []) :- !.
take(_, [], []) :- !.
take(N, [X|Xs], [X|Ys]) :- N1 is N - 1, take(N1, Xs, Ys).

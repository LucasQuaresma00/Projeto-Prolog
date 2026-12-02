/*  regras.pl -- Regras do dominio: tempo, tarifas, custo e validacao.

    Programacao = lista de termos inicio(Id, Slot).
    Tarefa      = tarefa(Id, PotW, DurSlots, JanelaLo, JanelaHiExclusivo).
*/

% ---------------------------------------------------------------- tempo
% Regra explicita de arredondamento: duracao e arredondada PARA CIMA ao
% multiplo de 30 min (conservador para o limite de potencia).
duracao_slots(DurMin, N) :-
    minutos_por_slot(M),
    N is (DurMin + M - 1) // M.

% Janela [IniMin, FimMin): inicio arredondado para cima, fim para baixo
% (a janela so pode encolher, nunca crescer).
janela_slots(IniMin, FimMin, Lo, Hi) :-
    minutos_por_slot(M), slots_por_dia(Max),
    Lo is (IniMin + M - 1) // M,
    Hi0 is FimMin // M,
    Hi is min(Hi0, Max).

slot_de_minuto(Min, Slot) :-            % piso
    minutos_por_slot(M),
    Slot is Min // M.

hhmm(Slot, Atom) :-
    minutos_por_slot(M),
    Min is Slot * M, H is Min // 60, Mi is Min mod 60,
    pad2(H, SH), pad2(Mi, SM),
    format(atom(Atom), '~w:~w', [SH, SM]).

pad2(N, S) :- N < 10, !, format(atom(S), '0~d', [N]).
pad2(N, S) :- format(atom(S), '~d', [N]).

sobrepoe(S1, D1, S2, D2) :-
    S1 < S2 + D2,
    S2 < S1 + D1.

% ------------------------------------------------------------- tarefas
% Equipamentos programaveis usados no dia de referencia.
tarefa_programavel(tarefa(Id, P, D, Lo, Hi)) :-
    equipamento(Id, _, P, Cat), Cat \== fixo,
    uso(Id, DurMin, IniMin, FimMin, Dias),
    tipo_dia(Dia), memberchk(Dia, Dias),
    duracao_slots(DurMin, D),
    janela_slots(IniMin, FimMin, Lo, Hi).

tarefas(Ts) :-                          % ordem canonica: por Id
    findall(T, tarefa_programavel(T), L),
    sort(L, Ts).

carga_fixa_total(W) :-
    findall(P, carga_fixa(_, P), Ps),
    sum_list(Ps, W).

% Limite disponivel para as tarefas = limite do usuario - cargas fixas.
% Pode ser negativo (carga fixa maior que o limite).
limite_efetivo(sem_limite) :- \+ limite_potencia(_), !.
limite_efetivo(L) :-
    limite_potencia(W), carga_fixa_total(F),
    L is W - F.

% Pares incompativeis restritos as tarefas presentes, A @< B.
pares_incompativeis(Ts, Pares) :-
    findall(A-B,
            ( member(tarefa(A,_,_,_,_), Ts),
              member(tarefa(B,_,_,_,_), Ts),
              A @< B,
              ( incompativel(A, B) ; incompativel(B, A) ) ),
            L),
    sort(L, Pares).

rotulo(Id, R) :-
    (   equipamento(Id, Nome, _, _) -> format(atom(R), '~w (~w)', [Nome, Id])
    ;   R = Id ).

% -------------------------------------------------------------- tarifas
% Postos tarifarios (Tarifa Branca): vem dos fatos faixa(Posto, Ini, Fim) --
% dados da distribuidora (nada fixo no codigo). O que nao esta em nenhuma faixa
% e fora de ponta. Em fim de semana nao ha ponta/intermediario: tudo fora de ponta.
posto_slot(Slot, Posto) :-
    tipo_dia(Dia),
    (   modalidade(branca), Dia == util,
        faixa(P, Ini, Fim), Slot >= Ini, Slot < Fim
    ->  Posto = P
    ;   Posto = fora_ponta
    ).

% Preco do slot = tarifa base (convencional ou do posto) + adicional da bandeira.
% A bandeira e constante no mes: afeta o valor do custo, nao a escolha de horarios.
preco_slot(Slot, Preco) :-
    bandeira_adicional(B),
    (   modalidade(convencional)
    ->  tarifa_convencional(Base)
    ;   posto_slot(Slot, Posto), tarifa_branca(Posto, Base)
    ),
    Preco is Base + B.

prepara_precos :-
    retractall(preco_c(_,_)),
    slots_por_dia(N), N1 is N - 1,
    forall(between(0, N1, S),
           ( preco_slot(S, P), assertz(preco_c(S, P)) )).

% Custo interno de uma tarefa iniciando em S: soma P*preco sobre os slots ocupados.
custo_inicio(tarefa(_, P, D, _, _), S, Custo) :-
    Fim is S + D - 1,
    findall(C, ( between(S, Fim, Sl), preco_c(Sl, Pr), C is P * Pr ), Cs),
    sum_list(Cs, Custo).

custo_fixo(Custo) :-
    carga_fixa_total(W),
    slots_por_dia(N), N1 is N - 1,
    findall(C, ( between(0, N1, Sl), preco_c(Sl, Pr), C is W * Pr ), Cs),
    sum_list(Cs, Custo).

custo_programacao(Ts, Prog, Custo) :-
    foldl(soma_custo(Prog), Ts, 0, Custo).

soma_custo(Prog, T, A0, A) :-
    T = tarefa(Id, _, _, _, _),
    memberchk(inicio(Id, S), Prog),
    custo_inicio(T, S, C),
    A is A0 + C.

% ------------------------------------------------------------ validacao
potencia_no_slot([], _, 0).
potencia_no_slot([inicio(Id, S)|R], Slot, W) :-
    potencia_no_slot(R, Slot, W0),
    tarefa_programavel(tarefa(Id, P, D, _, _)),
    (   Slot >= S, Slot < S + D -> W is W0 + P ; W = W0 ).

% viola(+Prog, -Motivo): enumera (por backtracking) as violacoes.
viola(Prog, falta_horario(Id)) :-
    tarefa_programavel(tarefa(Id, _, _, _, _)),
    \+ memberchk(inicio(Id, _), Prog).
viola(Prog, fora_da_janela(Id, S, Lo, Hi)) :-
    member(inicio(Id, S), Prog),
    tarefa_programavel(tarefa(Id, _, D, Lo, Hi)),
    (   S < Lo ; S + D > Hi ).
viola(Prog, potencia_excedida(Slot, W, L)) :-
    limite_potencia(L),
    carga_fixa_total(F),
    slots_por_dia(N), N1 is N - 1,
    between(0, N1, Slot),
    potencia_no_slot(Prog, Slot, W0),
    W is W0 + F, W > L.
viola(Prog, simultaneos_incompativeis(A, B)) :-
    ( incompativel(A, B) ; incompativel(B, A) ), A @< B,
    member(inicio(A, SA), Prog), member(inicio(B, SB), Prog),
    tarefa_programavel(tarefa(A, _, DA, _, _)),
    tarefa_programavel(tarefa(B, _, DB, _, _)),
    sobrepoe(SA, DA, SB, DB).

valida(Prog) :- \+ viola(Prog, _).

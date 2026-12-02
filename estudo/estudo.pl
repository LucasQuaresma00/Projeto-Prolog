/*  estudo.pl -- Roteiro de ESTUDO do motor Prolog, passo a passo.

    Carrega um cenario JSON e mostra cada etapa do calculo (as mesmas que o
    motor faz por dentro), para voce comparar com a conta feita a mao.

    Uso (na raiz do projeto):
        swipl -q -s estudo/estudo.pl
        ?- carregar('estudo/cenario_demo.json').
        ?- passo(1).  ?- passo(2).  ...  ?- passo(8).
        ?- tudo.                      % roda os 8 passos
        ?- custos(ar_condicionado).   % tabela de custo por horario de inicio
        ?- quanto(ar_condicionado, 36, R).   % custo em R$ de um horario especifico

    Para mudar um parametro, edite uma COPIA do JSON e rode carregar/1 de novo.
*/
:- ensure_loaded('../prolog/main.pl').
:- use_module(library(http/json)).
:- discontiguous passo/1.

carregar(Arquivo) :-
    setup_call_cleanup(open(Arquivo, read, S, [encoding(utf8)]),
                       json_read_dict(S, Req, [value_string_as(atom)]),
                       close(S)),
    carrega(Req), prepara_precos,
    nb_setval(req, Req),
    format("Cenario '~w' carregado.~n", [Arquivo]).

tudo :- forall(between(1, 8, N), passo(N)).

banner(T) :- format("~n==================== ~w ====================~n", [T]).

% ---------------------------------------------------------------- PASSO 1
passo(1) :-
    banner('PASSO 1 - Dados de entrada e conversao de unidades'),
    limite_potencia(L), format("limite de potencia da casa : ~w W~n", [L]),
    format("modalidade / dia           : "), modalidade(M), tipo_dia(D), format("~w / ~w~n", [M, D]),
    forall(tarifa_branca(P, I),
           ( R is I / 1.0e6, format("tarifa ~w: ~w (interno) = ~4f R$/kWh~n", [P, I, R]) )),
    bandeira_adicional(B), format("bandeira (adicional)       : ~w (interno)~n", [B]),
    forall(faixa(P, Ini, Fim),
           ( hhmm(Ini, A), hhmm(Fim, Z), format("faixa ~w: slots ~w..~w (~w ate ~w, fim exclusivo)~n", [P, Ini, Fim, A, Z]) )),
    format("~nequipamento           W   categoria   dur(min) janela(min)    habitual~n"),
    forall(equipamento(Id, _, W, Cat),
           ( (  uso(Id, Dur, JI, JF, _) -> true ; Dur = '-', JI = '-', JF = '-' ),
             ( habitual(Id, H) -> true ; H = '-' ),
             format("~w~t~20|~w~t~26|~w~t~38|~w~t~47|~w-~w~t~62|slot ~w~n", [Id, W, Cat, Dur, JI, JF, H]) )).

% ---------------------------------------------------------------- PASSO 2
passo(2) :-
    banner('PASSO 2 - Tarefas: duracao em slots e inicios possiveis'),
    tarefas(Ts),
    format("tarefa              P(W)  D(slots)  janela[Lo,Hi)   inicios possiveis~n"),
    forall(member(tarefa(Id, P, D, Lo, Hi), Ts),
           ( Max is Hi - D, N is Max - Lo + 1,
             format("~w~t~20|~w~t~26|~w~t~36|[~w,~w)~t~50|~w..~w  (~w opcoes)~n", [Id, P, D, Lo, Hi, Lo, Max, N]) )),
    format("~nRegras: D = ceil(dur/30) ; Lo = ceil(ini/30) ; Hi = floor(fim/30) ; ultimo inicio = Hi - D~n").

% ---------------------------------------------------------------- PASSO 3
passo(3) :-
    banner('PASSO 3 - Preco de cada slot (posto + bandeira)'),
    format("slot  hora   posto           preco interno   R$/kWh~n"),
    forall(between(0, 47, S),
           ( hhmm(S, H), posto_slot(S, Po), preco_c(S, Pr), R is Pr / 1.0e6,
             format("~t~w~3|  ~w  ~w~t~22|~t~w~14+   ~4f~n", [S, H, Po, Pr, R]) )).

% ---------------------------------------------------------------- PASSO 4
passo(4) :-
    banner('PASSO 4 - Custo de cada tarefa em cada horario de inicio'),
    tarefas(Ts),
    forall(member(tarefa(Id, _, _, _, _), Ts), custos(Id)).

custos(IdAlvo) :-
    tarefas(Ts), memberchk(tarefa(IdAlvo, P, D, Lo, Hi), Ts),
    T = tarefa(IdAlvo, P, D, Lo, Hi), Max is Hi - D,
    findall(C-S, ( between(Lo, Max, S), custo_inicio(T, S, C) ), L),
    min_member(Min-_, L),
    format("~n~w  (~w W, ~w slots)~n inicio  hora       custo interno      R$~n", [IdAlvo, P, D]),
    forall(member(C-S, L),
           ( hhmm(S, H), rs(C, R), ( C =:= Min -> Mk = '  <== menor' ; Mk = '' ),
             format("  ~t~w~3| ~w   ~t~w~16+   ~t~4f~10+~w~n", [S, H, C, R, Mk]) )).

quanto(Id, S, R) :-
    tarefas(Ts), memberchk(tarefa(Id, P, D, Lo, Hi), Ts),
    custo_inicio(tarefa(Id, P, D, Lo, Hi), S, C), rs(C, R).

% ---------------------------------------------------------------- PASSO 5
passo(5) :-
    banner('PASSO 5 - Limite efetivo de potencia'),
    limite_potencia(L), carga_fixa_total(F), limite_efetivo(Ef),
    format("limite da casa      = ~w W~ncargas fixas        = ~w W~nlimite efetivo     = ~w - ~w = ~w W~n", [L, F, L, F, Ef]),
    tarefas(Ts),
    forall(member(tarefa(Id, P, _, _, _), Ts),
           ( P =< Ef -> format("  ~w (~w W) cabe sozinho~n", [Id, P]) ; format("  ~w (~w W) NAO cabe -> infactivel~n", [Id, P]) )).

% ---------------------------------------------------------------- PASSO 6
passo(6) :-
    banner('PASSO 6 - Otimizacao (CLP(FD)): menor custo respeitando restricoes'),
    tarefas(Ts), limite_efetivo(L), pares_incompativeis(Ts, Pa),
    (   otimiza_clp(Ts, L, Pa, Prog, Custo)
    ->  rs(Custo, R),
        forall(member(inicio(Id, S), Prog),
               ( memberchk(tarefa(Id, P, D, _, _), Ts), E is S + D, hhmm(S, A), hhmm(E, Z),
                 tarefa_T(Ts, Id, T), custo_inicio(T, S, C), rs(C, Rc),
                 format("  ~w~t~20| ~w - ~w  (~w W, ~w slots)  custo ~4f~n", [Id, A, Z, P, D, Rc]) )),
        format("custo programavel total = ~w (interno) = R$ ~4f~n", [Custo, R]),
        nb_setval(prog, Prog), nb_setval(custo_prog, Custo)
    ;   format("INFACTIVEL~n")
    ).

tarefa_T(Ts, Id, T) :- member(T, Ts), T = tarefa(Id, _, _, _, _), !.

% ---------------------------------------------------------------- PASSO 7
passo(7) :-
    banner('PASSO 7 - Carga fixa (geladeira) o dia todo'),
    carga_fixa_total(W), custo_fixo(C), rs(C, R),
    format("potencia fixa = ~w W ligada nos 48 slots~n", [W]),
    format("custo fixo = soma(W x preco_do_slot) = ~w (interno) = R$ ~4f~n", [C, R]),
    K is W * 24 / 1000.0, format("energia fixa = ~w W x 24 h / 1000 = ~3f kWh~n", [W, K]).

% ---------------------------------------------------------------- PASSO 8
passo(8) :-
    banner('PASSO 8 - Totais e kWh por posto'),
    nb_getval(custo_prog, CP), custo_fixo(CF), CT is CP + CF,
    rs(CP, RP), rs(CF, RF), rs(CT, RT),
    format("programavel R$ ~4f + fixo R$ ~4f = TOTAL R$ ~4f~n", [RP, RF, RT]),
    nb_getval(prog, Prog), tarefas(Ts),
    forall(member(Po, [ponta, intermediario, fora_ponta]),
           ( kwh_posto(Ts, Prog, Po, K), format("kWh em ~w: ~4f~n", [Po, K]) )).

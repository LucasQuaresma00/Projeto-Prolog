/*  main.pl -- Ponto de entrada do motor.

    Uso (stdin = JSON do cenario, stdout = JSON do resultado):
        swipl -q -s prolog/main.pl -g main -t halt < cenario.json

    Esta camada apenas (1) converte o JSON em FATOS Prolog, (2) chama o motor
    (planejamento.pl / otimizacao.pl) e (3) serializa o resultado. Nenhuma
    decisao de planejamento e tomada fora do Prolog.

    Entrada (campos opcionais com padrao):
      motor: "clpfd" | "puro"            (clpfd)
      dia: "util" | "fim_semana"         (util)
      modalidade: "convencional" | "branca"
      tarifa: { convencional: R$/kWh,
                branca: {fora_ponta, intermediario, ponta}: R$/kWh,
                faixas: [{posto, ini_min, fim_min}] (ponta/intermediario; o resto e fora_ponta) }  (TE+TUSD, normalizados)
      bandeira_adicional: R$/kWh         (0)
      limite_potencia_w: inteiro | null
      equipamentos: [ {id, nome, potencia_w, categoria, duracao_min,
                       janela_ini_min, janela_fim_min, dias, habitual_inicio_min} ]
      incompativeis: [ [idA, idB], ... ]
*/

:- use_module(library(http/json)).
:- use_module(library(lists)).
:- use_module(library(apply)).
:- use_module(library(aggregate)).
:- use_module(library(clpfd)).

:- ensure_loaded(fatos).
:- ensure_loaded(regras).
:- ensure_loaded(restricoes).
:- ensure_loaded(planejamento).
:- ensure_loaded(otimizacao).
:- ensure_loaded(explicacao).

% ================================================================ entrada
main :-
    set_stream(user_input,  encoding(utf8)),
    set_stream(user_output, encoding(utf8)),
    catch(( json_read_dict(user_input, Req, [value_string_as(atom)]),
            executa(Req, Resp) ),
          E, resposta_erro(E, Resp)),
    json_write_dict(user_output, Resp, [width(0)]),
    nl.

resposta_erro(erro_entrada(Msg), _{status: erro, tipo: entrada, mensagem: M}) :- !,
    format(atom(M), '~w', [Msg]).
resposta_erro(E, _{status: erro, tipo: interno, mensagem: M}) :-
    message_to_codes_(E, M).

message_to_codes_(E, M) :-
    catch(( message_to_string_(E, M) ), _, format(atom(M), '~q', [E])).
message_to_string_(E, M) :-
    '$messages':translate_message(E, Lines, []),
    with_output_to(atom(M), print_message_lines(current_output, '', Lines)).

erro(Fmt, Args) :- format(atom(M), Fmt, Args), throw(erro_entrada(M)).

opt(Dict, Key, Def, V) :- ( get_dict(Key, Dict, V0), V0 \== null -> V = V0 ; V = Def ).

% ================================================ JSON -> fatos Prolog
carrega(Req) :-
    limpa_fatos,
    opt(Req, dia, util, Dia),
    ( memberchk(Dia, [util, fim_semana]) -> true ; erro('dia invalido: ~w', [Dia]) ),
    assertz(tipo_dia(Dia)),
    opt(Req, modalidade, convencional, Mod),
    ( memberchk(Mod, [convencional, branca]) -> true ; erro('modalidade invalida: ~w', [Mod]) ),
    assertz(modalidade(Mod)),
    carrega_tarifa(Mod, Req),
    opt(Req, bandeira_adicional, 0, B),
    preco_int(B, Bi), assertz(bandeira_adicional(Bi)),
    (   opt(Req, limite_potencia_w, null, Lim), Lim \== null
    ->  ( number(Lim), Lim > 0 -> true ; erro('limite_potencia_w deve ser positivo', []) ),
        LimI is round(Lim), assertz(limite_potencia(LimI))
    ;   true ),
    opt(Req, equipamentos, [], Eqs),
    maplist(carrega_equip, Eqs),
    opt(Req, incompativeis, [], Inc),
    maplist(carrega_incompativel, Inc).

preco_int(V, I) :-
    (   number(V), V >= 0 -> true ; erro('preco invalido: ~w', [V]) ),
    escala_preco(E), I is round(V * E).

carrega_tarifa(convencional, Req) :-
    opt(Req, tarifa, _{}, T),
    (   get_dict(convencional, T, V) -> preco_int(V, P), assertz(tarifa_convencional(P))
    ;   erro('tarifa.convencional ausente', []) ).
carrega_tarifa(branca, Req) :-
    opt(Req, tarifa, _{}, T),
    (   get_dict(branca, T, Br) -> true ; erro('tarifa.branca ausente', []) ),
    forall(member(Posto, [fora_ponta, intermediario, ponta]),
           (   get_dict(Posto, Br, V) -> preco_int(V, P), assertz(tarifa_branca(Posto, P))
           ;   erro('tarifa.branca.~w ausente', [Posto]) )),
    (   get_dict(faixas, T, Fx), is_list(Fx)
    ->  maplist(carrega_faixa, Fx)
    ;   % compatibilidade: so a ponta e informada; intermediario = 1 h antes/depois
        opt(T, ponta_ini_min, 1080, PI), opt(T, ponta_fim_min, 1260, PF),
        slot_de_minuto(PI, SI), slot_de_minuto(PF, SF),
        (   SI < SF, SI >= 2, SF =< 46 -> true
        ;   erro('janela de ponta invalida (precisa caber no dia com 1 h de margem)', []) ),
        A is SI - 2, B is SF + 2,
        assertz(faixa(ponta, SI, SF)),
        assertz(faixa(intermediario, A, SI)),
        assertz(faixa(intermediario, SF, B)) ),
    faixas_sem_sobreposicao.

carrega_faixa(F) :-
    (   get_dict(posto, F, Posto), memberchk(Posto, [ponta, intermediario]) -> true
    ;   erro('faixa: posto deve ser ponta ou intermediario', []) ),
    (   get_dict(ini_min, F, I), get_dict(fim_min, F, Fm), integer(I), integer(Fm),
        I >= 0, Fm =< 1440, I < Fm -> true
    ;   erro('faixa de ~w invalida', [Posto]) ),
    slot_de_minuto(I, SI), slot_de_minuto(Fm, SF),
    assertz(faixa(Posto, SI, SF)).

faixas_sem_sobreposicao :-
    (   faixa(_, I1, F1), faixa(_, I2, F2), (I1,F1) \== (I2,F2), I1 < F2, I2 < F1
    ->  erro('faixas de posto se sobrepoem', [])
    ;   true ).

carrega_equip(E) :-
    (   get_dict(id, E, Id) -> true ; erro('equipamento sem id', []) ),
    (   equipamento(Id, _, _, _) -> erro('id duplicado: ~w', [Id]) ; true ),
    opt(E, nome, Id, Nome),
    (   get_dict(potencia_w, E, PotW), number(PotW), PotW > 0 -> true
    ;   erro('~w: potencia_w deve ser positiva', [Id]) ),
    P is round(PotW),
    opt(E, categoria, flexivel, Cat),
    (   categoria_valida(Cat) -> true ; erro('~w: categoria invalida ~w', [Id, Cat]) ),
    assertz(equipamento(Id, Nome, P, Cat)),
    (   Cat == fixo
    ->  assertz(carga_fixa(Id, P))
    ;   carrega_uso(Id, E)
    ).

carrega_uso(Id, E) :-
    (   get_dict(duracao_min, E, Dur), integer(Dur), Dur > 0 -> true
    ;   erro('~w: duracao_min deve ser inteiro positivo', [Id]) ),
    opt(E, janela_ini_min, 0, Ini), opt(E, janela_fim_min, 1440, Fim),
    (   integer(Ini), integer(Fim), Ini >= 0, Fim =< 1440, Ini < Fim -> true
    ;   erro('~w: janela invalida (~w a ~w min)', [Id, Ini, Fim]) ),
    opt(E, dias, [util, fim_semana], Dias),
    (   is_list(Dias), forall(member(D, Dias), memberchk(D, [util, fim_semana])) -> true
    ;   erro('~w: dias invalidos', [Id]) ),
    assertz(uso(Id, Dur, Ini, Fim, Dias)),
    (   get_dict(habitual_inicio_min, E, H), H \== null, integer(H)
    ->  slot_de_minuto(H, SH), assertz(habitual(Id, SH))
    ;   true ).

carrega_incompativel([A, B]) :- !, assertz(incompativel(A, B)).
carrega_incompativel(X) :- erro('incompatibilidade invalida: ~w', [X]).

% ===================================================== orquestracao
executa(Req, Resp) :-
    carrega(Req),
    prepara_precos,
    tarefas(Ts), length(Ts, NT),
    pares_incompativeis(Ts, Pares),
    limite_efetivo(L),
    opt(Req, motor, clpfd, Motor),
    ( memberchk(Motor, [clpfd, puro]) -> true ; erro('motor invalido: ~w', [Motor]) ),
    statistics(inferences, I0), statistics(cputime, T0),
    resolve(Motor, Ts, L, Pares, R),
    statistics(inferences, I1), statistics(cputime, T1),
    DI is I1 - I0, Ms is round((T1 - T0) * 1000),
    Stats0 = _{motor: Motor, inferencias: DI, tempo_ms: Ms, tarefas: NT},
    (   R = ok(Prog, Custo, N)
    ->  ( Motor == puro -> Stats = Stats0.put(solucoes_validas, N) ; Stats = Stats0 ),
        resposta_ok(Ts, Prog, Custo, Stats, Resp)
    ;   resposta_infactivel(Ts, L, Pares, Stats0, Resp)
    ).

resolve(clpfd, Ts, L, Pares, R) :-
    (   otimiza_clp(Ts, L, Pares, Prog, Custo) -> R = ok(Prog, Custo, 0) ; R = infactivel ).
resolve(puro, Ts, L, Pares, R) :-
    (   melhor_puro(Ts, L, Pares, Prog, Custo, N) -> R = ok(Prog, Custo, N) ; R = infactivel ).

% ===================================================== saida (JSON)
rs(Interno, Rs) :- escala_custo(E), Rs is Interno / (E * 1.0).

programa_json(Ts, Prog, Lista) :-
    findall(J,
            ( member(inicio(Id, S), Prog),
              memberchk(tarefa(Id, P, D, _, _), Ts),
              equipamento(Id, Nome, _, _),
              custo_inicio(tarefa(Id,P,D,0,0), S, C), rs(C, CR),
              Fim is S + D,
              hhmm(S, HI), hhmm(Fim, HF),
              EKwh is P * D / 2000.0,
              J = _{id: Id, nome: Nome, inicio_slot: S, inicio: HI, fim: HF,
                    potencia_w: P, duracao_slots: D,
                    energia_kwh: EKwh, custo_rs: CR} ),
            Lista).

consumo_kwh(Ts, Kwh) :-
    findall(E, ( member(tarefa(_,P,D,_,_), Ts), E is P * D / 2000.0 ), Es),
    sum_list(Es, Kwh).

% kWh por posto tarifario (um dia): programavel (conforme a programacao) + fixo.
consumo_por_posto(Ts, Prog, Mapa) :-
    findall(Po-K, ( member(Po, [ponta, intermediario, fora_ponta]),
                    kwh_posto(Ts, Prog, Po, K) ), Ps),
    dict_pairs(Mapa, _, Ps).

kwh_posto(Ts, Prog, Po, K) :-
    findall(E, ( member(inicio(Id, S), Prog), memberchk(tarefa(Id, P, D, _, _), Ts),
                 Fim is S + D - 1, between(S, Fim, Sl), posto_slot(Sl, Po),
                 E is P / 2000.0 ), Es),
    sum_list(Es, KP),
    carga_fixa_total(WF),
    findall(x, ( between(0, 47, Sl), posto_slot(Sl, Po) ), Ns), length(Ns, N),
    K is KP + WF * N / 2000.0.

resposta_ok(Ts, Prog, Custo, Stats, Resp) :-
    programa_json(Ts, Prog, PJ),
    custo_fixo(CF), carga_fixa_total(WF),
    Tot is Custo + CF,
    rs(Custo, CustoR), rs(CF, CFR), rs(Tot, TotR),
    consumo_kwh(Ts, KwhP), KwhF is WF * 24 / 1000.0,
    descartadas(Ts, Prog, Desc),
    maplist(descartada_json, Desc, DescJ),
    habitual_json(Ts, Custo, Hab, Eco),
    consumo_por_posto(Ts, Prog, CPosto),
    Resp = _{ status: ok,
              consumo_por_posto_kwh: CPosto,
              programacao: PJ,
              custo_programavel_rs: CustoR,
              custo_fixo_rs: CFR,
              custo_total_rs: TotR,
              custo_interno: Custo,
              consumo_programavel_kwh: KwhP,
              consumo_fixo_kwh: KwhF,
              habitual: Hab,
              economia: Eco,
              alternativas_descartadas: DescJ,
              estatisticas: Stats,
              observacao: 'Estimativa de custo de energia (TE+TUSD+bandeira); nao inclui tributos nem outras cobrancas.' }.

descartada_json(d(Id, S, C, Motivos), _{equipamento: Id, inicio: H, custo_rs: CR, motivos: Motivos}) :-
    hhmm(S, H), rs(C, CR).

habitual_json(Ts, Custo, Hab, Eco) :-
    Ts \== [],
    forall(member(tarefa(Id,_,_,_,_), Ts), habitual(Id, _)), !,
    findall(inicio(Id, S), ( member(tarefa(Id,_,_,_,_), Ts), habitual(Id, S) ), PH),
    findall(V, viola(PH, V), Vs0), sort(Vs0, Vs),
    maplist(motivo_texto, Vs, Motivos),
    (   forall(member(tarefa(Id,_,D,_,_), Ts),
               ( memberchk(inicio(Id,S), PH), S >= 0, S + D =< 48 ))
    ->  custo_programacao(Ts, PH, CH), rs(CH, CHR)
    ;   CH = null, CHR = null ),
    programa_json(Ts, PH, PHJ),
    Hab = _{ valida: Valida, custo_programavel_rs: CHR, violacoes: Motivos, programacao: PHJ },
    ( Vs == [] -> Valida = true ; Valida = false ),
    economia(Valida, CH, Custo, Eco).
habitual_json(_, _, null, null).

economia(true, CH, Custo, Eco) :- integer(CH), !,
    Dif is CH - Custo,
    (   Dif > 0
    ->  rs(Dif, DR), Pct is Dif * 100.0 / CH,
        Eco = _{ rs: DR, percentual_sobre_custo_programavel: Pct,
                 mensagem: 'Economia estimada em relacao a programacao habitual (um dia).' }
    ;   Eco = _{ rs: 0.0, percentual_sobre_custo_programavel: 0.0,
                 mensagem: 'Sem economia: a programacao habitual ja tem o menor custo possivel nesta tarifa (ou a tarifa nao diferencia horarios).' }
    ).
economia(_, _, _, _{ rs: null, percentual_sobre_custo_programavel: null,
                     mensagem: 'Economia nao calculada: a programacao habitual viola restricoes ou esta incompleta.' }).

resposta_infactivel(Ts, L, Pares, Stats, Resp) :-
    diagnostico(Ts, L, Pares, diag(Dir, Rel, Nuc)),
    maplist(motivo_texto, Dir, DirT),
    maplist(motivo_texto, Rel, RelT),
    maplist(rotulo, Nuc, NucT),
    Resp = _{ status: infactivel,
              mensagem: 'Nao existe programacao que satisfaca todas as restricoes.',
              causas_diretas: DirT,
              relaxamentos_que_resolvem: RelT,
              conflito_minimal: NucT,
              estatisticas: Stats }.

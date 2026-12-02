/*  fatos.pl -- Base de conhecimento (fatos dinamicos) e constantes do modelo.

    O cenario de cada planejamento e carregado como FATOS Prolog (ver main.pl).
    Convencoes de unidade (tudo inteiro, para uso com CLP(FD)):

      * Tempo    : o dia tem 48 intervalos ("slots") de 30 min. Slot 0 = 00:00-00:30.
      * Potencia : watts inteiros.
      * Preco    : unidade de 1e-6 R$/kWh (0,8765 R$/kWh = 876500). Escala fina para
                 nao arredondar adicionais de bandeira (ex.: 0,01885 R$/kWh).
      * Custo    : custo_interno = W * preco por slot.
                   Prova: 1 W durante 1 slot = 0,0005 kWh; * 1e-6 R$/kWh = 5e-10 R$
                   => R$ = custo_interno / 2_000_000_000   (escala_custo/1).
*/

minutos_por_slot(30).
slots_por_dia(48).
escala_preco(1000000).        % R$/kWh * 1e6 -> preco inteiro
escala_custo(2000000000).     % custo_interno / escala_custo = R$

categoria_valida(flexivel).   % janela ampla (ex.: maquina de lavar)
categoria_valida(limitado).   % janela restrita (ex.: ar-condicionado)
categoria_valida(fixo).       % carga continua, nao programavel (ex.: geladeira)

% equipamento(Id, Nome, PotenciaW, Categoria)
:- dynamic equipamento/4.
% uso(Id, DuracaoMin, JanelaIniMin, JanelaFimMin, Dias)   Dias subconjunto de [util,fim_semana]
:- dynamic uso/5.
% carga_fixa(Id, PotenciaMediaW)  -- derivada de equipamentos de categoria 'fixo'
:- dynamic carga_fixa/2.
% limite_potencia(W)  -- limite de potencia simultanea informado pelo usuario
:- dynamic limite_potencia/1.
% incompativel(IdA, IdB)  -- nao podem funcionar ao mesmo tempo
:- dynamic incompativel/2.
% modalidade(convencional | branca) e tipo_dia(util | fim_semana)
:- dynamic modalidade/1.
:- dynamic tipo_dia/1.
% tarifa_convencional(Preco) ; tarifa_branca(Posto, Preco) ; faixa(Posto, SlotIni, SlotFimExclusivo)  (Posto = ponta|intermediario; o resto e fora_ponta)
:- dynamic tarifa_convencional/1.
:- dynamic tarifa_branca/2.
:- dynamic faixa/3.
% bandeira_adicional(Preco)  -- adicional da bandeira do mes de referencia
:- dynamic bandeira_adicional/1.
% habitual(Id, Slot)  -- horario de inicio habitual (para comparacao)
:- dynamic habitual/2.
% cache de precos por slot (preenchido por prepara_precos/0)
:- dynamic preco_c/2.

limpa_fatos :-
    retractall(equipamento(_,_,_,_)),
    retractall(uso(_,_,_,_,_)),
    retractall(carga_fixa(_,_)),
    retractall(limite_potencia(_)),
    retractall(incompativel(_,_)),
    retractall(modalidade(_)),
    retractall(tipo_dia(_)),
    retractall(tarifa_convencional(_)),
    retractall(tarifa_branca(_,_)),
    retractall(faixa(_,_,_)),
    retractall(bandeira_adicional(_)),
    retractall(habitual(_,_)),
    retractall(preco_c(_,_)).

"""
Motor de progressão — 100% automático, a partir do PDF de vagas + vagas estaduais.

Regra de progressão anual
-------------------------
Cada unidade (escola ou CEI) oferece uma sequência de séries. A ÚLTIMA série que
ela oferece é "terminal": os alunos dela precisam ir para a próxima série em outra
unidade.  Ex.: escola até o 5º ano  -> 5º vai para o 6º ano;  até o 4º -> 5º ano;
até o 8º -> 9º ano;  CEI até GT 3 -> GT 4;  GT 5 -> 1º ano.
Sequência: GT 0..GT 5, 1º..9º ANO, 1º ANO DO ENSINO MÉDIO.
9º ANO -> 1º ANO DO ENSINO MÉDIO: sempre em escola ESTADUAL, a mais próxima com vaga para a turma inteira.

Alocação
--------
* A turma inteira vai para a MESMA escola (nunca é dividida).
* Vagas do ANO SEGUINTE (projeção): a série de destino se renova, pois os alunos de hoje
  avançam. Capacidade total (ocupadas + não ocupadas) da série, menos os alunos da série
  anterior que sobem DENTRO da própria escola.  Vagas estaduais = as informadas à mão.
* Prioridade (duas fases):
    FASE 1 — só escolas ESTADUAIS: 1) mesmo bairro  2) bairro próximo  3) mais distante
    FASE 2 — só para as turmas que não couberam em nenhuma vaga estadual: escolas MUNICIPAIS
              4) mesmo bairro  5) bairro próximo.   Municipal distante NUNCA é sugerida.
  Ou seja: as vagas estaduais são usadas primeiro; a municipal só entra depois e sempre perto.
* Ao alocar uma turma, as vagas usadas são descontadas para as próximas.
* Escolhas manuais (`escolhas`): a pessoa pode trocar a escola de destino de qualquer turma antes de gerar o
  Excel. As escolhas são aplicadas primeiro (descontando as vagas) e o restante segue a regra acima.
* Projeção de salas: `conversoes` (opcional) lista salas que mudam de série no ano seguinte; sem ela nada muda.
"""
from .bairros import get_bairro_escola, get_bairros_proximos, distancias_bairro
from .parser_vagas_pdf import normalizar_serie, EM1

SEQUENCIA = [f'GT {i}' for i in range(0, 6)] + [f'{i}º ANO' for i in range(1, 10)] + [EM1]
SO_ESTADUAIS = {EM1}          # séries que só existem em escola estadual (9º ano -> 1º ano do ensino médio)
# Fase 1 = estaduais (qualquer distância, do mais perto ao mais longe) · Fase 2 = municipais (só perto)
TIPOS_TIER = {('ESTADUAL', 'mesmo'): 1, ('ESTADUAL', 'proximo'): 2, ('ESTADUAL', 'distante'): 3,
              ('MUNICIPAL', 'mesmo'): 4, ('MUNICIPAL', 'proximo'): 5, ('MUNICIPAL', 'distante'): 6}
FASE_DO_TIPO = {'ESTADUAL': 1, 'MUNICIPAL': 2}
MUNICIPAL_MAX_DISTANCIA = ('mesmo', 'proximo')      # municipal "distante" não entra nas sugestões automáticas
ROTULO_PROX = {'mesmo': 'Mesmo bairro', 'proximo': 'Bairro próximo', 'distante': 'Bairro distante'}


def proxima_serie(serie: str):
    s = normalizar_serie(serie)
    if s in SEQUENCIA:
        i = SEQUENCIA.index(s)
        if i + 1 < len(SEQUENCIA):
            return SEQUENCIA[i + 1]
    return None


# ── vagas -----------------------------------------------------------
def _serie_anterior(serie: str):
    s = normalizar_serie(serie)
    if s in SEQUENCIA:
        i = SEQUENCIA.index(s)
        return SEQUENCIA[i - 1] if i > 0 else None
    return None


def chave_turma(escola: str, serie: str, turma: str, turno: str):
    """Identifica uma turma (= uma sala em um turno) dentro do PDF."""
    return (escola, normalizar_serie(serie), turma, turno)


def montar_capacidades(vagas_mun: dict, vagas_est: list, inativas=(), conversoes=None) -> list:
    """
    Uma linha por (escola, série, turno).
      total       = capacidade da série no ANO SEGUINTE (vagas existentes das salas que a atendem;
                    salas convertidas pela Projeção entram na série nova e saem da antiga)
      ocupadas / livres_hoje = situação de HOJE no PDF (informativo)
      fluxo       = alunos da série anterior que sobem para cá, na própria escola
      disponiveis = vagas do ANO SEGUINTE  = total − fluxo   (é o que a IA usa)
    conversoes: lista de {escola, serie, turma, turno, serie_nova, vagas_novas} (vem da Projeção).
    Sem conversões o resultado é idêntico ao da versão anterior.
    """
    inativas = set(inativas or [])
    conv = {chave_turma(c['escola'], c['serie'], c['turma'], c['turno']): c for c in (conversoes or [])}
    cap = []
    for escola, series in vagas_mun.items():
        if escola in inativas:
            continue
        bairro = get_bairro_escola(escola)
        agg = {}                                   # HOJE:    serie -> turno -> {e,o,d}
        proj = {}                                  # PROJETADO: serie -> turno -> vagas
        for serie, turmas in series.items():
            for t in turmas:
                a = agg.setdefault(normalizar_serie(serie), {}).setdefault(
                    t['turno'], {'e': 0, 'o': 0, 'd': 0})
                a['e'] += t['vagas_existentes']
                a['o'] += t['vagas_ocupadas']
                a['d'] += t['vagas_disponiveis']
                c = conv.get(chave_turma(escola, serie, t['turma'], t['turno']))
                destino, vagas = (normalizar_serie(c['serie_nova']), c['vagas_novas']) if c \
                    else (normalizar_serie(serie), t['vagas_existentes'])
                p = proj.setdefault(destino, {})
                p[t['turno']] = p.get(t['turno'], 0) + vagas
        for serie, turnos in proj.items():
            anterior = _serie_anterior(serie)
            for turno, total in turnos.items():
                hoje = agg.get(serie, {}).get(turno, {'o': 0, 'd': 0})
                fluxo = 0 if not anterior else agg.get(anterior, {}).get(turno, {}).get('o', 0)
                cap.append({'escola': escola, 'tipo': 'MUNICIPAL', 'bairro': bairro,
                            'serie': serie, 'turno': turno,
                            'total': total, 'ocupadas': hoje['o'], 'livres_hoje': hoje['d'],
                            'fluxo': fluxo, 'disponiveis': max(0, total - fluxo)})

    somados = {}
    for v in (vagas_est or []):
        n = int(v.get('vagas') or 0)
        if n <= 0 or not v.get('escola') or not v.get('serie'):
            continue
        chave = (v['escola'], normalizar_serie(v['serie']))
        somados[chave] = somados.get(chave, 0) + n
    for (escola, serie), n in somados.items():
        cap.append({'escola': escola, 'tipo': 'ESTADUAL', 'bairro': get_bairro_escola(escola),
                    'serie': serie, 'turno': 'QUALQUER',
                    'total': None, 'ocupadas': None, 'livres_hoje': None,
                    'fluxo': 0, 'disponiveis': n})
    return cap


def detectar_turmas(vagas_mun: dict, inativas=(), abertas=()) -> list:
    """Turmas da série final de cada unidade -> precisam de vaga na série seguinte."""
    inativas = set(inativas or [])
    itens = []
    for escola, series in vagas_mun.items():
        if escola in inativas:
            continue
        por_serie = {}
        for serie, turmas in series.items():
            por_serie.setdefault(normalizar_serie(serie), []).extend(turmas)
        for serie, turmas in por_serie.items():
            destino = proxima_serie(serie)
            if not destino or destino in por_serie or (escola, destino) in abertas:
                continue                      # não é a série final da unidade
            for t in turmas:
                if t['vagas_ocupadas'] > 0:
                    itens.append({'escola_origem': escola, 'bairro_origem': get_bairro_escola(escola),
                                  'turma': t['turma'], 'serie_atual': serie, 'serie_destino': destino,
                                  'turno': t['turno'], 'total_alunos': t['vagas_ocupadas']})
    return itens


# ── alocação --------------------------------------------------------
def _proximidade(bairro_origem, bairro_destino, vizinhos, dist):
    """('mesmo'|'proximo'|'distante', rank). Distantes são ordenados pelo nº de bairros de separação."""
    if bairro_origem and bairro_destino == bairro_origem:
        return 'mesmo', 0
    if bairro_destino in vizinhos:
        return 'proximo', vizinhos.index(bairro_destino) + 1
    saltos = dist.get(bairro_destino)
    return 'distante', (saltos * 100 if saltos else 9999)


def id_turma(t: dict) -> str:
    """Identificador estável de uma turma a realocar (usado pelas escolhas manuais)."""
    return f"{t['escola_origem']}|{t['serie_atual']}|{t['turma']}|{t['turno']}"


def chave_opcao(escola: str, turno: str) -> str:
    return f'{escola}||{turno}'


def processar(vagas_mun: dict, vagas_est: list, inativas=(), conversoes=None, escolhas=None, alteradas=None) -> dict:
    """
    escolhas:  {id_turma: {'escola': ..., 'turno': ...} | None}.  Turmas "travadas" no destino indicado
               (None = turma SEM destino). Turmas fora do dicionário seguem a regra automática
               (estadual primeiro, municipal só perto e só depois).
    alteradas: ids que a pessoa trocou à mão (só para contar/destacar). Se omitido, toda escolha conta como alterada.
    """
    cap = montar_capacidades(vagas_mun, vagas_est, inativas, conversoes)
    usadas = {}
    abertas = {(c['escola'], normalizar_serie(c['serie_nova'])) for c in (conversoes or []) if c.get('abre_serie')}
    itens = detectar_turmas(vagas_mun, inativas, abertas)
    escolhas = escolhas or {}
    alteradas = set(escolhas) if alteradas is None else set(alteradas)
    por_chave = {(c['escola'], c['serie'], c['turno']): c for c in cap}
    contexto = {}                                  # origem -> (vizinhos, distâncias), calculado uma vez

    def ctx(origem):
        if origem not in contexto:
            contexto[origem] = (get_bairros_proximos(origem), distancias_bairro(origem))
        return contexto[origem]

    def monta(c, t, restante):
        vizinhos, dist = ctx(t['bairro_origem'])
        prox, rank = _proximidade(t['bairro_origem'], c['bairro'], vizinhos, dist)
        turno_ok = c['turno'] in (t['turno'], 'QUALQUER')
        return {
            'escola': c['escola'], 'tipo': c['tipo'], 'bairro': c['bairro'] or 'não identificado',
            'turno': c['turno'], 'vagas_disponiveis': restante, 'proximidade': prox,
            'proximidade_rotulo': ROTULO_PROX[prox], 'turno_diferente': not turno_ok,
            'mesmo_bairro': prox == 'mesmo',
            '_chave': (c['escola'], c['serie'], c['turno']),
            '_ordem': (TIPOS_TIER[(c['tipo'], prox)], rank, not turno_ok, -restante),
        }

    def candidatos(t, fase):
        """Escolas da série de destino permitidas NESTA fase (1 = estadual, 2 = municipal perto), da melhor à pior."""
        lista = []
        for c in cap:
            if c['serie'] != t['serie_destino'] or c['escola'] == t['escola_origem']:
                continue
            if FASE_DO_TIPO[c['tipo']] != fase:
                continue
            restante = c['disponiveis'] - usadas.get((c['escola'], c['serie'], c['turno']), 0)
            if restante <= 0:
                continue
            m = monta(c, t, restante)
            if c['tipo'] == 'MUNICIPAL' and m['proximidade'] not in MUNICIPAL_MAX_DISTANCIA:
                continue
            lista.append(m)
        lista.sort(key=lambda x: x['_ordem'])
        return lista

    limpar = lambda c: {k: v for k, v in c.items() if not k.startswith('_')}
    for t in itens:
        t['id'] = id_turma(t)
        t.update(escola_sugerida=None, sugestoes=[], status='sem_vaga', manual=t['id'] in alteradas, excede=0, fixa=False)

    # ── A) escolhas manuais primeiro (descontam as vagas) ───────────────
    manuais = []
    for t in itens:
        if t['id'] not in escolhas:
            continue
        t['fixa'] = True
        e = escolhas[t['id']]
        if not e:
            continue                                   # a pessoa deixou a turma sem destino
        c = por_chave.get((e.get('escola'), t['serie_destino'], e.get('turno')))
        if not c or c['escola'] == t['escola_origem']:
            t['fixa'] = t['manual'] = False            # escolha inválida (série não existe lá): volta ao automático
            continue
        restante = c['disponiveis'] - usadas.get((c['escola'], c['serie'], c['turno']), 0)
        t['escola_sugerida'] = limpar(monta(c, t, restante))
        t['status'] = 'ok'
        usadas[(c['escola'], c['serie'], c['turno'])] = usadas.get((c['escola'], c['serie'], c['turno']), 0) + t['total_alunos']
        manuais.append((t, (c['escola'], c['serie'], c['turno']), c['disponiveis']))
    for t, chave, disp in manuais:                     # quanto a escolha manual passa da vaga (permitido, mas avisado)
        t['excede'] = max(0, usadas[chave] - disp) if t['manual'] else 0

    # ── B) automático: fase 1 (estaduais), depois fase 2 (municipais perto) ──
    for fase in (1, 2):
        pend = [t for t in itens if t['status'] != 'ok' and not t['fixa']]

        def melhor_opcao(t):
            cabem = [c['_ordem'][0] for c in candidatos(t, fase) if c['vagas_disponiveis'] >= t['total_alunos']]
            return min(cabem) if cabem else 99
        # quem tem a MELHOR opção (ex.: estadual no próprio bairro) é atendido primeiro; empate: turma maior primeiro
        for t in pend:
            t['_prio'] = melhor_opcao(t)
        pend.sort(key=lambda t: (t['_prio'], -t['total_alunos'], t['escola_origem'], t['turma']))
        for t in pend:
            lista = candidatos(t, fase)
            cabem = [c for c in lista if c['vagas_disponiveis'] >= t['total_alunos']]
            if cabem:
                esc = cabem[0]
                usadas[esc['_chave']] = usadas.get(esc['_chave'], 0) + t['total_alunos']
                t['escola_sugerida'] = limpar(esc)
                t['status'] = 'ok'
                t['sugestoes'] = [limpar(c) for c in cabem[1:4]]
        for t in pend:
            t.pop('_prio', None)

    # turmas sem lugar para a turma inteira: mostra as maiores vagas que sobraram (estadual e municipal perto)
    for t in itens:
        if t['status'] != 'ok':
            restos = candidatos(t, 1) + candidatos(t, 2)
            t['sugestoes'] = [limpar(c) for c in sorted(restos, key=lambda x: -x['vagas_disponiveis'])[:3]]
    # turmas escolhidas à mão: mostra as melhores alternativas dentro da regra (estaduais antes das municipais)
    for t in itens:
        if t['fixa'] and t['escola_sugerida']:
            alt = [c for f in (1, 2) for c in candidatos(t, f)
                   if c['vagas_disponiveis'] >= t['total_alunos'] and c['escola'] != t['escola_sugerida']['escola']]
            t['sugestoes'] = [limpar(c) for c in alt[:3]]

    # ── C) opções para a troca manual: toda escola que oferece a série de destino ─────────
    for t in itens:
        atual = (t['escola_sugerida']['escola'], t['escola_sugerida']['turno']) if t['escola_sugerida'] else None
        ops = []
        for c in cap:
            if c['serie'] != t['serie_destino'] or c['escola'] == t['escola_origem']:
                continue
            if t['serie_destino'] in SO_ESTADUAIS and c['tipo'] != 'ESTADUAL':
                continue
            livres = c['disponiveis'] - usadas.get((c['escola'], c['serie'], c['turno']), 0)
            if atual == (c['escola'], c['turno']):
                livres += t['total_alunos']            # a própria turma sai dali se a pessoa trocar
            m = monta(c, t, livres)
            ops.append({'chave': chave_opcao(c['escola'], c['turno']), 'escola': c['escola'], 'tipo': c['tipo'],
                        'bairro': m['bairro'], 'turno': c['turno'], 'livres': livres,
                        'cabe': livres >= t['total_alunos'], 'proximidade': m['proximidade'],
                        'proximidade_rotulo': m['proximidade_rotulo'],
                        'atual': atual == (c['escola'], c['turno']), '_o': m['_ordem']})
        ops.sort(key=lambda o: (o['tipo'] != 'ESTADUAL', o['_o']))
        for o in ops:
            o.pop('_o')
        t['opcoes'] = ops

    itens.sort(key=lambda t: (t['escola_origem'], t['serie_atual'], t['turma']))

    destinos = []
    for c in cap:
        alocados = usadas.get((c['escola'], c['serie'], c['turno']), 0)
        destinos.append({**c, 'alocados': alocados, 'restantes': c['disponiveis'] - alocados})

    alocadas = [t for t in itens if t['status'] == 'ok']
    resumo = {
        'turmas': len(itens), 'alunos': sum(t['total_alunos'] for t in itens),
        'turmas_alocadas': len(alocadas),
        'alunos_alocados': sum(t['total_alunos'] for t in alocadas),
        'estadual': sum(1 for t in alocadas if t['escola_sugerida']['tipo'] == 'ESTADUAL'),
        'municipal': sum(1 for t in alocadas if t['escola_sugerida']['tipo'] == 'MUNICIPAL'),
        'sem_vaga': len(itens) - len(alocadas),
        'alunos_sem_vaga': sum(t['total_alunos'] for t in itens if t['status'] != 'ok'),
        'escolas_origem': len({t['escola_origem'] for t in itens}),
        'alteradas_manual': sum(1 for t in itens if t['manual'] and t['fixa']),
        'excedem_vaga': sum(1 for t in itens if t['excede']),
        'vagas_estaduais_restantes': sum(max(0, d['restantes']) for d in destinos if d['tipo'] == 'ESTADUAL'),
        'vagas_estaduais_total': sum(d['disponiveis'] for d in destinos if d['tipo'] == 'ESTADUAL'),
    }
    return {'turmas': itens, 'destinos': destinos, 'resumo': resumo}

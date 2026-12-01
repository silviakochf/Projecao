"""
Leitor da planilha de VAGAS ESTADUAIS (substitui o cadastro "um por um" do passo 2).

Aceita dois formatos de .xlsx:

1) LISTA  — uma aba com uma linha por estudante e as colunas "Unidade Escolar" e "Etapa"
   (é o formato de "Resumo_estudantes_por_escola_e_ano.xlsx", aba "Dados").
   O sistema CONTA quantos estudantes há em cada escola/etapa; cada contagem vira a quantidade
   de vagas daquela escola estadual naquela série.
2) MATRIZ — uma aba com as escolas nas linhas e as séries nas colunas (números já prontos),
   cabeçalho na forma "Unidade Escolar | 1º ANO | 6º ANO | ...".

Privacidade: só as CONTAGENS saem desta função. Nome, CPF e data de nascimento dos estudantes
são ignorados (nem chegam a ser guardados) e nada é salvo no servidor.
"""
import io
import re
import unicodedata

from openpyxl import load_workbook

from .bairros import get_bairro_escola
from .parser_vagas_pdf import normalizar_serie

SERIES_VALIDAS = {f'GT {i}' for i in range(6)} | {f'{i}º ANO' for i in range(1, 10)} | {'1º ANO DO ENSINO MÉDIO'}
COL_ESCOLA = ('UNIDADE ESCOLAR', 'ESCOLA', 'ESCOLA ESTADUAL', 'UNIDADE')
COL_ETAPA = ('ETAPA', 'SERIE', 'SÉRIE', 'ANO')


def _sem_acento(s) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', str(s)) if not unicodedata.combining(c))


def _chave_escola(nome: str) -> str:
    """Une grafias diferentes da mesma escola (E.E.B / EEB, acentos, pontos, espaços)."""
    return re.sub(r'[^A-Z0-9]+', ' ', _sem_acento(nome).upper()).strip()


def _cab(valor) -> str:
    return _sem_acento(valor or '').upper().strip()


def _achar_cabecalho(ws, max_linhas=8):
    """(linha, col_escola, col_etapa) de uma aba em formato LISTA, ou None."""
    for r, linha in enumerate(ws.iter_rows(min_row=1, max_row=max_linhas, values_only=True), 1):
        cabs = [_cab(v) for v in linha]
        ce = next((i for i, c in enumerate(cabs) if c in {_cab(x) for x in COL_ESCOLA}), None)
        ct = next((i for i, c in enumerate(cabs) if c in {_cab(x) for x in COL_ETAPA}), None)
        if ce is not None and ct is not None and ce != ct:
            return r, ce, ct
    return None


def _ler_lista(ws, linha_cab, ce, ct, contagem, nomes, ignoradas):
    lidas = 0
    for linha in ws.iter_rows(min_row=linha_cab + 1, values_only=True):
        if ce >= len(linha) or ct >= len(linha):
            continue
        escola, etapa = linha[ce], linha[ct]
        if not escola or not etapa:
            continue
        serie = normalizar_serie(str(etapa))
        if serie not in SERIES_VALIDAS:
            ignoradas[str(etapa).strip()] = ignoradas.get(str(etapa).strip(), 0) + 1
            continue
        k = _chave_escola(str(escola))
        nomes.setdefault(k, {}).setdefault(re.sub(r'\s+', ' ', str(escola)).strip(), 0)
        nomes[k][re.sub(r'\s+', ' ', str(escola)).strip()] += 1
        contagem[(k, serie)] = contagem.get((k, serie), 0) + 1
        lidas += 1
    return lidas


def _ler_matriz(ws, contagem, nomes, ignoradas):
    """Escolas nas linhas, séries nas colunas. Devolve (linhas_lidas, formulas_sem_valor)."""
    for r, linha in enumerate(ws.iter_rows(min_row=1, max_row=12, values_only=True), 1):
        series = {i: normalizar_serie(str(v)) for i, v in enumerate(linha) if v and
                  normalizar_serie(str(v)) in SERIES_VALIDAS}
        if len(series) >= 1 and _cab(linha[0]) in {_cab(x) for x in COL_ESCOLA}:
            break
    else:
        return 0, 0
    lidas = vazias = 0
    for linha in ws.iter_rows(min_row=r + 1, values_only=True):
        escola = linha[0] if linha else None
        if not escola or _cab(escola).startswith(('TOTAL', 'OBS')):
            continue
        for i, serie in series.items():
            v = linha[i] if i < len(linha) else None
            if v is None:
                vazias += 1
                continue
            try:
                n = int(float(v))
            except (TypeError, ValueError):
                continue
            if n <= 0:
                continue
            k = _chave_escola(str(escola))
            nome = re.sub(r'\s+', ' ', str(escola)).strip()
            nomes.setdefault(k, {}).setdefault(nome, 0)
            nomes[k][nome] += n
            contagem[(k, serie)] = contagem.get((k, serie), 0) + n
            lidas += n
    return lidas, vazias


def ler_vagas_estaduais_xlsx(conteudo: bytes) -> dict:
    """
    Lê o .xlsx e devolve:
      {'estaduais': [{escola, serie, vagas, bairro}], 'total': n, 'escolas': n, 'formato': 'lista'|'matriz',
       'sem_bairro': [...], 'series_ignoradas': {...}, 'aviso': str|None}
    Levanta ValueError (mensagem em português) se não achar nada utilizável.
    """
    try:
        wb = load_workbook(io.BytesIO(conteudo), data_only=True, read_only=True)
    except Exception as e:
        raise ValueError(f'Não consegui abrir o arquivo como .xlsx ({e})')

    contagem, nomes, ignoradas = {}, {}, {}
    formato, aviso = None, None

    # 1) formato LISTA (uma linha por estudante) — preferido, pois não depende de fórmulas calculadas
    for ws in wb.worksheets:
        achou = _achar_cabecalho(ws)
        if achou:
            n = _ler_lista(ws, *achou, contagem, nomes, ignoradas)
            if n:
                formato = 'lista'
                break

    # 2) formato MATRIZ (totais já prontos)
    if not formato:
        vazias = 0
        for ws in wb.worksheets:
            n, v = _ler_matriz(ws, contagem, nomes, ignoradas)
            vazias += v
            if n:
                formato = 'matriz'
                break
        if not formato:
            if vazias:
                raise ValueError('A planilha tem fórmulas sem resultado salvo. Abra o arquivo no Excel, salve de novo '
                                 'e envie outra vez (ou envie a aba com a lista de estudantes).')
            raise ValueError('Não encontrei vagas. A planilha precisa ter as colunas "Unidade Escolar" e "Etapa" '
                             '(uma linha por estudante) ou uma tabela com escolas nas linhas e séries nas colunas.')

    estaduais, sem_bairro = [], []
    for (k, serie), n in sorted(contagem.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        # nome exibido = a grafia mais frequente daquela escola
        escola = max(nomes[k].items(), key=lambda kv: kv[1])[0]
        bairro = get_bairro_escola(escola)
        if not bairro and escola not in sem_bairro:
            sem_bairro.append(escola)
        estaduais.append({'escola': escola, 'serie': serie, 'vagas': n, 'bairro': bairro})

    if ignoradas:
        aviso = 'Etapas não reconhecidas (ignoradas): ' + ', '.join(f'{k} ({v})' for k, v in ignoradas.items())
    return {'estaduais': estaduais, 'total': sum(e['vagas'] for e in estaduais),
            'escolas': len({e['escola'] for e in estaduais}), 'formato': formato,
            'sem_bairro': sem_bairro, 'series_ignoradas': ignoradas, 'aviso': aviso}

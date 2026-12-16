import json
import pandas as pd

def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))

def areas(path):
    raw = read_json(path)
    out = {}
    for group in (raw if isinstance(raw,list) else [raw]):
        for string, businesses in group.items():
            for name, description in businesses.items():
                key = (string,name)
                if key in out or not isinstance(description,str) or not description.strip(): raise ValueError(f'Área inválida ou duplicada: {key}')
                out[key] = dict(STRING=string,NEGOCIO=name,DESCRICAO=description)
    if not out: raise ValueError('Catálogo vazio')
    return out

def areas_funcionamento_bancario(path):

    raw = read_json(path)
    out = {}

    if not isinstance(raw, list):
        raise ValueError(
            "O catálogo de Funcionamento Bancário deve ser uma lista."
        )

    campos = [
        "ID_NEGOCIO",
        "NEGOCIO",
        "LOCALIDADE",
        "MUNICIPIO",
        "ESTADO"
    ]

    for area in raw:

        for campo in campos:
            if campo not in area:
                raise ValueError(
                    f"Campo obrigatório ausente: {campo}"
                )

        id_negocio = str(area["ID_NEGOCIO"]).strip()

        if area["ID_NEGOCIO"] is None or not id_negocio:
            raise ValueError("ID_NEGOCIO vazio.")

        if id_negocio in out:
            raise ValueError(
                f"ID_NEGOCIO duplicado: {id_negocio}"
            )

        out[id_negocio] = {
            "ID_NEGOCIO": id_negocio,
            "NEGOCIO": area["NEGOCIO"],
            "LOCALIDADE": area["LOCALIDADE"],
            "MUNICIPIO": area["MUNICIPIO"],
            "ESTADO": area["ESTADO"]
        }

    if not out:
        raise ValueError(
            "Catálogo de Funcionamento Bancário vazio."
        )

    return out

def taxonomy(path, columns, special=False):
    df = pd.read_excel(path, dtype=str).fillna('')
    missing = set(columns.values())-set(df.columns)
    if missing: raise ValueError(f'Colunas ausentes em {path.name}: {missing}')
    out = {}
    for row in df.to_dict('records'):
        macro = row[columns['macro']].strip(); micro = row[columns['micro']].strip()
        if not macro or not micro: raise ValueError('Macro/micro vazio; preencha células mescladas na origem')
        entry = out.setdefault(macro, {'DESCRICAO':'','MICROASSUNTOS':{}})
        if 'description' in columns:
            desc = row[columns['description']].strip()
            if entry['DESCRICAO'] and desc and entry['DESCRICAO'] != desc: raise ValueError(f'Descrições conflitantes: {macro}')
            entry['DESCRICAO'] = desc or entry['DESCRICAO']
        topics = entry['MICROASSUNTOS'].setdefault(micro,[])
        if special:
            topic = row[columns['topic']].strip()
            if topic and topic not in topics: topics.append(topic)
    if not out: raise ValueError('Taxonomia vazia')
    return out

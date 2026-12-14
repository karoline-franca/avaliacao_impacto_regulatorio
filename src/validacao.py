FB = "FUNCIONAMENTO BANCARIO"


def words(text, low, high):
    if not isinstance(text, str) or not low <= len(text.split()) <= high:
        raise ValueError(f"Texto deve ter {low} a {high} palavras")


def evidence(items, text):
    if not isinstance(items, list):
        raise ValueError("Evidências devem ser uma lista")

    if any(not isinstance(e, str) or not e.strip() for e in items):
        raise ValueError("Evidência inválida")


def interpretation(x, text):
    if not isinstance(x["ELEMENTOS"], list) or not x["ELEMENTOS"]:
        raise ValueError("Elementos ausentes")

    for e in x["ELEMENTOS"]:
        if not e["DESCRICAO"] or not e["EVIDENCIAS"]:
            raise ValueError("Elemento sem fundamentação")

        evidence(e["EVIDENCIAS"], text)


def general(x, tax, text):
    seen = set()

    for e in x["CLASSIFICACOES"]:
        macro = e["MACROASSUNTO"]

        if macro not in tax or macro in seen:
            raise ValueError(f"Macroassunto inválido: {macro}")

        seen.add(macro)

        for micro in e["MICROASSUNTOS"]:
            if micro not in tax[macro]["MICROASSUNTOS"]:
                raise ValueError(f"Microassunto inválido: {micro}")

        evidence(e["EVIDENCIAS"], text)

        if not e["EVIDENCIAS"]:
            raise ValueError("Classificação sem fundamentação")


def special(x, tax, text):
    flag = x["FUNCIONAMENTO_BANCARIO"]
    entries = x["ENQUADRAMENTOS"]

    if type(flag) is not bool or not isinstance(entries, list):
        raise ValueError("Classificação inválida")

    if flag != bool(entries):
        raise ValueError("Enquadramento inconsistente")

    for e in entries:
        macro = e["MACROASSUNTO"]
        micro = e["MICROASSUNTO"]

        topics = tax[macro]["MICROASSUNTOS"][micro]

        if not e["TOPICOS"] or any(t not in topics for t in e["TOPICOS"]):
            raise ValueError("Tópicos inválidos")

        evidence(e["EVIDENCIAS"], text)

        if not e["EVIDENCIAS"]:
            raise ValueError("Enquadramento sem fundamentação")

    if not x["FUNDAMENTACAO"].strip():
        raise ValueError("Fundamentação ausente")


def correlation(x, text, area):
    for key in ["FAVORAVEIS", "CONTRARIAS"]:
        if not isinstance(x[key], list):
            raise ValueError(f"Lista inválida: {key}")

        for e in x[key]:
            evidence([e["NORMA"], e["AREA"]], text)

    if not isinstance(x["LACUNAS"], list):
        raise ValueError("Lacunas inválidas")


def decision(x, text):
    if x["AVALIACAO_IMPACTO"] not in ("IMPACTA", "NAO_IMPACTA"):
        raise ValueError(
            f"Classificação inválida: {x['AVALIACAO_IMPACTO']!r}"
        )

    words(x["JUSTIFICATIVA"], 25, 40)
    evidence(x["EVIDENCIAS"], text)

    if x["AVALIACAO_IMPACTO"] == "IMPACTA" and not x["EVIDENCIAS"]:
        raise ValueError("Impacto sem fundamentação")
import unicodedata


FB = "FUNCIONAMENTO BANCARIO"


def normalize(text):
    if not isinstance(text, str):
        raise ValueError("Rótulo inválido")

    return " ".join(
        unicodedata.normalize("NFKD", text)
        .encode("ascii", "ignore")
        .decode()
        .upper()
        .split()
    )


def words(text, low, high):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Texto inválido ou vazio")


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
    names = {normalize(m): m for m in tax}

    if not isinstance(x["CLASSIFICACOES"], list):
        raise ValueError("Classificações inválidas")

    for e in x["CLASSIFICACOES"]:
        macro = names.get(normalize(e["MACROASSUNTO"]))

        if macro not in tax or macro in seen:
            raise ValueError(
                f"Macroassunto inválido: {e['MACROASSUNTO']}"
            )

        e["MACROASSUNTO"] = macro
        seen.add(macro)

        words(e["JUSTIFICATIVA"], 25, 40)
        evidence(e["EVIDENCIAS"], text)

        if not e["EVIDENCIAS"]:
            raise ValueError("Classificação sem evidências")


def special(x, tax, text):
    if type(x["FUNCIONAMENTO_BANCARIO"]) is not bool:
        raise ValueError("Classificação inválida")

    words(x["FUNDAMENTACAO"], 25, 40)
    evidence(x["EVIDENCIAS"], text)

    if x["FUNCIONAMENTO_BANCARIO"] and not x["EVIDENCIAS"]:
        raise ValueError("Enquadramento sem fundamentação")


def correlation(x, text, area):
    for key in ["FAVORAVEIS", "CONTRARIAS"]:
        if not isinstance(x[key], list):
            raise ValueError(f"Lista inválida: {key}")

        for e in x[key]:
            evidence([e["NORMA"], e["AREA"]], text)

    if not isinstance(x["LACUNAS"], list):
        raise ValueError("Lacunas inválidas")


def decision(x, text):
    classe = normalize(x["AVALIACAO_IMPACTO"]).replace(" ", "_")

    if classe not in ("IMPACTA", "NAO_IMPACTA"):
        raise ValueError(f"Classificação inválida: {classe}")

    x["AVALIACAO_IMPACTO"] = classe

    words(x["JUSTIFICATIVA"], 25, 40)
    evidence(x["EVIDENCIAS"], text)

    if classe == "IMPACTA" and not x["EVIDENCIAS"]:
        raise ValueError("Impacto sem fundamentação")
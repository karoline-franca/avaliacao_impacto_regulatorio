import json
import logging

import pandas as pd
from tqdm import tqdm

from .utils import (
    areas,
    areas_funcionamento_bancario,
    taxonomy,
    read_json
)

from . import validacao as v

COLS = [
    "ID_NORMA",
    "RESUMO",
    "MACROASSUNTO",
    "STRING",
    "NEGOCIO",
    "ID_NEGOCIO",
    "LOCALIDADE",
    "MUNICIPIO",
    "ESTADO",
    "AVALIACAO_IMPACTO",
    "JUSTIFICATIVA"
]

class Pipeline:

    def __init__(self, root, config, llm):

        self.root = root
        self.cfg = config
        self.llm = llm

        d = root / "data"
        self.normas = read_json(
            d / "normas_triadas.json"
        )

        self.areas = areas(
            d / "catalogo_areas.json"
        )

        self.fb = areas_funcionamento_bancario(
            d / "areas_funcionamento_bancario.json"
        )

        self.general = taxonomy(
            d / "taxonomia_assuntos.xlsx",
            config["columns"]["geral"]
        )

        self.special = taxonomy(
            d / "taxonomia_funcionamento_bancario.xlsx",
            config["columns"]["fb"],
            True
        )

        if v.FB not in self.general:
            raise ValueError(
                "Funcionamento Bancário ausente "
                "da taxonomia geral."
            )

        if config["fb_mode"] not in ("exclusive", "mixed"):
            raise ValueError(
                "Modo de Funcionamento Bancário inválido."
            )

        if config["revision"] not in (
            "all",
            "conditional",
            "none"
        ):
            raise ValueError(
                "Estratégia de revisão inválida."
            )

        logging.info(
            "Normas carregadas: %s",
            len(self.normas)
        )

        logging.info(
            "Áreas do catálogo geral: %s",
            len(self.areas)
        )

        logging.info(
            "Áreas de Funcionamento Bancário: %s",
            len(self.fb)
        )

    def process(self, id, text):

        call = self.llm.call

        interp = call(
            "01_interpretacao_norma",
            {
                "INTEIRO_TEOR": text
            },
            lambda x: v.interpretation(x, text)
        )

        base = {
            "INTERPRETACAO": interp
        }

        g = call(
            "02_classificacao_assuntos",
            {
                **base,
                "TAXONOMIA": self.general
            },
            lambda x: v.general(
                x,
                self.general,
                text
            )
        )

        f = call(
            "03_classificacao_funcionamento_bancario",
            {
                **base,
                "DEFINICAO": self.general[v.FB],
                "TAXONOMIA": self.special
            },
            lambda x: v.special(
                x,
                self.special,
                text
            )
        )

        original_g = any(
            e["MACROASSUNTO"] == v.FB
            for e in g["CLASSIFICACOES"]
        )

        original_f = f["FUNCIONAMENTO_BANCARIO"]

        if original_g != original_f:

            f = call(
                "04_consolidacao_classificacao",
                {
                    "INTEIRO_TEOR": text,
                    "GERAL": g,
                    "ESPECIALIZADA": f,
                    "TAXONOMIA": self.special
                },
                lambda x: v.special(
                    x,
                    self.special,
                    text
                )
            )

        summary = call(
            "05_resumo_norma",
            {
                "INTEIRO_TEOR": text
            },
            lambda x: v.words(
                x["RESUMO"],
                40,
                50
            )
        )["RESUMO"]

        def evaluate(f, force=False):

            subjects = [
                e
                for e in g["CLASSIFICACOES"]
                if e["MACROASSUNTO"] != v.FB
            ]

            macros = [
                e["MACROASSUNTO"]
                for e in subjects
            ]

            is_fb = f["FUNCIONAMENTO_BANCARIO"]

            if is_fb:
                macros.append(v.FB)

            if not macros:
                raise ValueError(
                    "Nenhum macroassunto válido."
                )

            macroassunto = "; ".join(macros)

            rows = []
            audit = []

            if is_fb:

                logging.info(
                    "Norma %s enquadrada em "
                    "Funcionamento Bancário.",
                    id
                )

                justificativa = (
                    "A norma foi enquadrada na taxonomia "
                    "especializada de Funcionamento Bancário "
                    "e sua distribuição a esta área decorre "
                    "da regra institucional de encaminhamento "
                    "aplicável às áreas do catálogo específico."
                )

                v.words(
                    justificativa,
                    25,
                    40
                )

                for id_negocio, area in self.fb.items():

                    rows.append({
                        "ID_NORMA": id,
                        "RESUMO": summary,
                        "MACROASSUNTO": macroassunto,
                        "STRING": None,
                        "NEGOCIO": area["NEGOCIO"],
                        "ID_NEGOCIO": id_negocio,
                        "LOCALIDADE": area["LOCALIDADE"],
                        "MUNICIPIO": area["MUNICIPIO"],
                        "ESTADO": area["ESTADO"],
                        "AVALIACAO_IMPACTO": "IMPACTA",
                        "JUSTIFICATIVA": justificativa
                    })

                    audit.append({
                        "ID_NORMA": id,
                        "STRING": None,
                        "NEGOCIO": area["NEGOCIO"],
                        "ID_NEGOCIO": id_negocio,
                        "LOCALIDADE": area["LOCALIDADE"],
                        "MUNICIPIO": area["MUNICIPIO"],
                        "ESTADO": area["ESTADO"],
                        "TIPO_DISTRIBUICAO":
                            "FUNCIONAMENTO_BANCARIO",
                        "CORRELACAO": None,
                        "INICIAL": "IMPACTA",
                        "FINAL": "IMPACTA"
                    })

                logging.info(
                    "Norma %s distribuída automaticamente "
                    "para %s negócios de Funcionamento Bancário.",
                    id,
                    len(self.fb)
                )

                if self.cfg["fb_mode"] == "exclusive":

                    return rows, audit

            for key, area in self.areas.items():

                string = key[0]
                negocio = key[1]

                ctx = {
                    **base,
                    "ASSUNTOS": subjects,
                    "AREA": area
                }

                corr = call(
                    "06_correlacao_norma_area",
                    ctx,
                    lambda x: v.correlation(
                        x,
                        text,
                        area
                    )
                )

                decision = call(
                    "07_avaliacao_impacto",
                    {
                        **ctx,
                        "CORRELACAO": corr
                    },
                    lambda x: v.decision(
                        x,
                        text
                    )
                )

                initial = decision.copy()

                review = (
                    force

                    or self.cfg["revision"] == "all"

                    or (
                        self.cfg["revision"] == "conditional"

                        and (
                            corr["LACUNAS"]

                            or (
                                corr["FAVORAVEIS"]

                                and (
                                    corr["CONTRARIAS"]

                                    or decision[
                                        "AVALIACAO_IMPACTO"
                                    ] == "NAO_IMPACTA"
                                )
                            )
                        )
                    )
                )

                if review:

                    decision = call(
                        "08_revisao_impacto",
                        {
                            **ctx,
                            "CORRELACAO": corr,
                            "DECISAO": decision,
                            "INTEIRO_TEOR": text
                        },
                        lambda x: v.decision(
                            x,
                            text
                        )
                    )

                audit.append({
                    "ID_NORMA": id,
                    "STRING": string,
                    "NEGOCIO": negocio,
                    "ID_NEGOCIO": None,
                    "LOCALIDADE": None,
                    "MUNICIPIO": None,
                    "ESTADO": None,
                    "TIPO_DISTRIBUICAO": "CONVENCIONAL",
                    "CORRELACAO": json.dumps(
                        corr,
                        ensure_ascii=False
                    ),
                    "INICIAL": initial[
                        "AVALIACAO_IMPACTO"
                    ],
                    "FINAL": decision[
                        "AVALIACAO_IMPACTO"
                    ]
                })

                v.words(
                    decision["JUSTIFICATIVA"],
                    25,
                    40
                )

                rows.append({
                    "ID_NORMA": id,
                    "RESUMO": summary,
                    "MACROASSUNTO": macroassunto,
                    "STRING": string,
                    "NEGOCIO": negocio,
                    "ID_NEGOCIO": None,
                    "LOCALIDADE": None,
                    "MUNICIPIO": None,
                    "ESTADO": None,
                    "AVALIACAO_IMPACTO": decision[
                        "AVALIACAO_IMPACTO"
                    ],
                    "JUSTIFICATIVA": decision[
                        "JUSTIFICATIVA"
                    ]
                })

            return rows, audit

        rows, audit = evaluate(f)
        possui_impacto = any(
            r["AVALIACAO_IMPACTO"] == "IMPACTA"
            for r in rows
        )

        if not possui_impacto:

            logging.warning(
                "Norma %s sem negócios impactados. "
                "Iniciando reavaliação de cobertura.",
                id
            )

            f = call(
                "09_reavaliacao_cobertura",
                {
                    "INTEIRO_TEOR": text,
                    "GERAL": g,
                    "ESPECIALIZADA": f,
                    "TAXONOMIA": self.special
                },
                lambda x: v.special(
                    x,
                    self.special,
                    text
                )
            )

            rows, audit_reavaliacao = evaluate(
                f,
                force=True
            )

            for item in audit:
                item["ETAPA_AVALIACAO"] = "INICIAL"

            for item in audit_reavaliacao:
                item["ETAPA_AVALIACAO"] = "REAVALIACAO"

            audit.extend(audit_reavaliacao)

        else:

            for item in audit:
                item["ETAPA_AVALIACAO"] = "INICIAL"

        possui_impacto = any(
            r["AVALIACAO_IMPACTO"] == "IMPACTA"
            for r in rows
        )

        exception = None

        if not possui_impacto:

            exception = (
                "Sem destinatários: "
                "revisão humana obrigatória."
            )

        theme = {
            "ID_NORMA": id,
            "GERAL": json.dumps(
                g,
                ensure_ascii=False
            ),
            "FB_GERAL": original_g,
            "FB_ESPECIALIZADO": original_f,
            "FB_FINAL": f["FUNCIONAMENTO_BANCARIO"],
            "DETALHES": json.dumps(
                f,
                ensure_ascii=False
            )
        }

        return rows, audit, theme, exception

    def run(self, ids=None):

        rows = []
        audit = []
        themes = []
        exceptions = []

        normas_processar = (
            ids
            if ids is not None
            else self.normas
        )

        for id in tqdm(
            normas_processar,
            desc="Normas"
        ):

            try:

                r, a, t, e = self.process(
                    id,
                    self.normas[id]
                )

                rows.extend(r)
                audit.extend(a)
                themes.append(t)

                if e:

                    exceptions.append({
                        "ID_NORMA": id,
                        "MOTIVO": e
                    })

            except Exception as exc:

                logging.exception(
                    "Falha na norma %s",
                    id
                )

                exceptions.append({
                    "ID_NORMA": id,
                    "MOTIVO": str(exc)
                })

        df = pd.DataFrame(
            rows,
            columns=COLS
        )

        df_convencional = df[
            df["ID_NEGOCIO"].isna()
        ]

        df_fb = df[
            df["ID_NEGOCIO"].notna()
        ]

        if df_convencional.duplicated(
            subset=[
                "ID_NORMA",
                "STRING",
                "NEGOCIO"
            ]
        ).any():

            raise ValueError(
                "Duplicidade encontrada nos resultados "
                "do catálogo geral."
            )

        if df_fb.duplicated(
            subset=[
                "ID_NORMA",
                "ID_NEGOCIO"
            ]
        ).any():

            raise ValueError(
                "Duplicidade encontrada nos resultados "
                "de Funcionamento Bancário."
            )

        path = (
            self.root
            / "outputs"
            / "avaliacoes_impacto.xlsx"
        )

        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        df_themes = pd.DataFrame(themes)

        df_audit = pd.DataFrame(audit)

        df_exceptions = pd.DataFrame(
            exceptions,
            columns=[
                "ID_NORMA",
                "MOTIVO"
            ]
        )

        with pd.ExcelWriter(
            path,
            engine="openpyxl"
        ) as writer:

            frames = [
                (
                    "AVALIACOES_IMPACTO",
                    df
                ),
                (
                    "CLASSIFICACAO_TEMATICA",
                    df_themes
                ),
                (
                    "AUDITORIA",
                    df_audit
                ),
                (
                    "EXCECOES",
                    df_exceptions
                )
            ]

            for name, frame in frames:

                frame.to_excel(
                    writer,
                    sheet_name=name,
                    index=False
                )

                ws = writer.sheets[name]
                ws.freeze_panes = "A2"
                ws.auto_filter.ref = ws.dimensions

                for row in ws.iter_rows():

                    for cell in row:

                        if cell.data_type == "f":

                            cell.data_type = "s"

        logging.info(
            "Total de avaliações: %s",
            len(df)
        )

        logging.info(
            "Avaliações convencionais: %s",
            len(df_convencional)
        )

        logging.info(
            "Distribuições de Funcionamento Bancário: %s",
            len(df_fb)
        )

        logging.info(
            "Total de negócios impactados por norma: %s",
            (
                df["AVALIACAO_IMPACTO"] == "IMPACTA"
            ).sum()
        )

        logging.info(
            "Total de avaliações negativas: %s",
            (
                df["AVALIACAO_IMPACTO"] == "NAO_IMPACTA"
            ).sum()
        )

        logging.info(
            "Total de exceções: %s",
            len(exceptions)
        )

        logging.info(
            "Arquivo exportado: %s",
            path
        )

        return path, exceptions
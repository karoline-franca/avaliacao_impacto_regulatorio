import logging

from concurrent.futures import ThreadPoolExecutor, as_completed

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
                "Funcionamento Bancário ausente da taxonomia geral"
            )

        self.workers_normas = config["max_workers_normas"]
        self.workers_areas = config["max_workers_areas"]

        if min(self.workers_normas, self.workers_areas) < 1:
            raise ValueError("Número de workers inválido")


    def avaliar_area(
        self,
        id_norma,
        text,
        summary,
        macros,
        subjects,
        interp,
        area,
        force=False
    ):

        call = self.llm.call

        ctx = {
            "INTERPRETACAO": interp,
            "ASSUNTOS": subjects,
            "AREA": area
        }

        def validar(x):
            v.correlation(x, text, area)
            v.decision(x, text)

        result = call(
            "06_correlacao_norma_area",
            ctx,
            validar
        )

        corr = {
            key: result[key]
            for key in ["FAVORAVEIS", "CONTRARIAS", "LACUNAS"]
        }

        decision = {
            key: result[key]
            for key in [
                "AVALIACAO_IMPACTO",
                "JUSTIFICATIVA",
                "EVIDENCIAS"
            ]
        }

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
                            or decision["AVALIACAO_IMPACTO"]
                            == "NAO_IMPACTA"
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
                lambda x: v.decision(x, text)
            )

        return {
            "ID_NORMA": id_norma,
            "RESUMO": summary,
            "MACROASSUNTO": "; ".join(macros),
            "STRING": area["STRING"],
            "NEGOCIO": area["NEGOCIO"],
            "ID_NEGOCIO": None,
            "AVALIACAO_IMPACTO": decision["AVALIACAO_IMPACTO"],
            "JUSTIFICATIVA": decision["JUSTIFICATIVA"]
        }


    def distribuir_fb(self, id_norma, summary):

        justificativa = (
            "A norma foi enquadrada na taxonomia especializada "
            "de Funcionamento Bancário e sua distribuição a esta "
            "área decorre da regra institucional de encaminhamento "
            "aplicável às áreas do catálogo específico."
        )

        return [
            {
                "ID_NORMA": id_norma,
                "RESUMO": summary,
                "MACROASSUNTO": v.FB,
                "STRING": None,
                "NEGOCIO": area["NEGOCIO"],
                "ID_NEGOCIO": area["ID_NEGOCIO"],
                "AVALIACAO_IMPACTO": "IMPACTA",
                "JUSTIFICATIVA": justificativa
            }
            for area in self.fb.values()
        ]


    def avaliar_areas(
        self,
        id_norma,
        text,
        summary,
        subjects,
        interp,
        force=False
    ):

        macros = [
            e["MACROASSUNTO"]
            for e in subjects
        ]

        if not macros:
            raise ValueError("Nenhum macroassunto válido")

        futures = {
            self.executor_areas.submit(
                self.avaliar_area,
                id_norma,
                text,
                summary,
                macros,
                subjects,
                interp,
                area,
                force
            ): key
            for key, area in self.areas.items()
        }

        rows = []
        errors = []

        for future in as_completed(futures):

            try:
                rows.append(future.result())

            except Exception as exc:

                key = futures[future]

                logging.error(
                    "Norma %s | Área %s | %s",
                    id_norma,
                    key,
                    exc
                )

                errors.append(key)

        if errors:
            raise RuntimeError(
                f"{len(errors)} áreas não avaliadas na norma {id_norma}"
            )

        return rows


    def process(self, id_norma, text):

        call = self.llm.call

        interp = call(
            "01_interpretacao_norma",
            {"INTEIRO_TEOR": text},
            lambda x: v.interpretation(x, text)
        )

        base = {"INTERPRETACAO": interp}

        g = call(
            "02_classificacao_assuntos",
            {
                **base,
                "TAXONOMIA": self.general
            },
            lambda x: v.general(x, self.general, text)
        )

        f = call(
            "03_classificacao_funcionamento_bancario",
            {
                **base,
                "DEFINICAO": self.general[v.FB],
                "TAXONOMIA": self.special
            },
            lambda x: v.special(x, self.special, text)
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
                lambda x: v.special(x, self.special, text)
            )

        summary = call(
            "05_resumo_norma",
            {"INTEIRO_TEOR": text},
            lambda x: v.words(x["RESUMO"], 40, 50)
        )["RESUMO"]

        if f["FUNCIONAMENTO_BANCARIO"]:

            return self.distribuir_fb(
                id_norma,
                summary
            )

        subjects = [
            e for e in g["CLASSIFICACOES"]
            if e["MACROASSUNTO"] != v.FB
        ]

        rows = self.avaliar_areas(
            id_norma,
            text,
            summary,
            subjects,
            interp
        )

        if not any(
            r["AVALIACAO_IMPACTO"] == "IMPACTA"
            for r in rows
        ):

            f = call(
                "09_reavaliacao_cobertura",
                {
                    "INTEIRO_TEOR": text,
                    "GERAL": g,
                    "ESPECIALIZADA": f,
                    "TAXONOMIA": self.special
                },
                lambda x: v.special(x, self.special, text)
            )

            if f["FUNCIONAMENTO_BANCARIO"]:

                return self.distribuir_fb(
                    id_norma,
                    summary
                )

            rows = self.avaliar_areas(
                id_norma,
                text,
                summary,
                subjects,
                interp,
                force=True
            )

        if not any(
            r["AVALIACAO_IMPACTO"] == "IMPACTA"
            for r in rows
        ):

            logging.warning(
                "Norma %s sem áreas impactadas",
                id_norma
            )

        return rows


    def run(self, ids=None):

        ids = list(
            ids if ids is not None else self.normas
        )

        rows = []
        errors = []

        with ThreadPoolExecutor(
            max_workers=self.workers_areas
        ) as executor_areas:

            self.executor_areas = executor_areas

            with ThreadPoolExecutor(
                max_workers=self.workers_normas
            ) as executor_normas:

                futures = {
                    executor_normas.submit(
                        self.process,
                        id_norma,
                        self.normas[id_norma]
                    ): id_norma
                    for id_norma in ids
                }

                for future in tqdm(
                    as_completed(futures),
                    total=len(futures),
                    desc="Normas processadas"
                ):

                    id_norma = futures[future]

                    try:
                        rows.extend(future.result())

                    except Exception as exc:

                        logging.exception(
                            "Falha na norma %s",
                            id_norma
                        )

                        errors.append({
                            "ID_NORMA": id_norma,
                            "MOTIVO": str(exc)
                        })

        if not rows:
            raise RuntimeError(
                "Nenhuma norma processada. Consulte os logs."
            )

        df = pd.DataFrame(
            rows,
            columns=COLS
        ).astype("string")

        df_fb = df[df["ID_NEGOCIO"].notna()]
        df_conv = df[df["ID_NEGOCIO"].isna()]

        if df_fb.duplicated(
            ["ID_NORMA", "ID_NEGOCIO"]
        ).any():

            raise ValueError(
                "Duplicidade no catálogo de Funcionamento Bancário"
            )

        if df_conv.duplicated(
            ["ID_NORMA", "STRING", "NEGOCIO"]
        ).any():

            raise ValueError(
                "Duplicidade no catálogo convencional"
            )

        df = df.sort_values(
            ["ID_NORMA", "STRING", "NEGOCIO", "ID_NEGOCIO"]
        ).reset_index(drop=True)

        path = (
            self.root
            / "outputs"
            / "avaliacoes_impacto.parquet"
        )

        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        df.to_parquet(
            path,
            engine="pyarrow",
            compression="snappy",
            index=False
        )

        return path, errors
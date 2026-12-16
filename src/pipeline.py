import logging

from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

try:
    from tqdm import tqdm
except ImportError:
    def tqdm(items, **kwargs):
        return items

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

        self.general = {
            v.FB if v.normalize(k) == v.FB else k: value
            for k, value in self.general.items()
        }

        if v.FB not in self.general:
            raise ValueError(
                "Funcionamento Bancário ausente da taxonomia geral"
            )

        logging.info(
            "Taxonomia geral: %d macros | FB: %d macros, %d micros, %d exigências",
            len(self.general),
            len(self.special),
            sum(len(m["MICROASSUNTOS"]) for m in self.special.values()),
            sum(len(t) for m in self.special.values() for t in m["MICROASSUNTOS"].values())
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
            "ASSUNTOS": [
                {**e, **self.general[e["MACROASSUNTO"]]} for e in subjects
            ],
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
                    "DECISAO": decision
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


    def distribuir_fb(self, id_norma, summary, fundamento):

        justificativa = fundamento["FUNDAMENTACAO"]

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


    def contexto_fb(self, text):
        return {
            "INTEIRO_TEOR": text,
            "DEFINICAO": self.general[v.FB],
            "TAXONOMIA": self.special
        }

    def registrar_fb(self, id_norma, stage, resultado):
        logging.info(
            "Norma %s | %s | FUNCIONAMENTO_BANCARIO=%s | %s",
            id_norma, stage, resultado["FUNCIONAMENTO_BANCARIO"],
            resultado["FUNDAMENTACAO"]
        )

    def classificar_norma(self, id_norma, text):
        call = self.llm.call
        ctx = self.contexto_fb(text)
        f = call(
            "03_classificacao_funcionamento_bancario",
            ctx,
            lambda x: v.special(x, self.special, text)
        )
        self.registrar_fb(id_norma, "03", f)

        if f["FUNCIONAMENTO_BANCARIO"]:
            return f, [], None

        interp = call(
            "01_interpretacao_norma",
            {"INTEIRO_TEOR": text},
            lambda x: v.interpretation(x, text)
        )
        g = call(
            "02_classificacao_assuntos",
            {"INTERPRETACAO": interp, "TAXONOMIA": self.general},
            lambda x: v.general(x, self.general, text)
        )
        macros = [e["MACROASSUNTO"] for e in g["CLASSIFICACOES"]]
        logging.info("Norma %s | 02 | %s", id_norma, macros)

        if v.FB in macros:
            f = call(
                "04_consolidacao_classificacao",
                {**ctx, "GERAL": g, "ESPECIALIZADA": f},
                lambda x: v.special(x, self.special, text)
            )
            self.registrar_fb(id_norma, "04", f)

        if f["FUNCIONAMENTO_BANCARIO"]:
            return f, [], interp

        subjects = [e for e in g["CLASSIFICACOES"] if e["MACROASSUNTO"] != v.FB]

        if not subjects:
            tax = {k: value for k, value in self.general.items() if k != v.FB}
            g = call(
                "02_classificacao_assuntos",
                {"INTERPRETACAO": interp, "TAXONOMIA": tax},
                lambda x: v.general(x, tax, text)
            )
            subjects = g["CLASSIFICACOES"]

        if not subjects:
            raise ValueError("Nenhum macroassunto válido")

        return f, subjects, interp

    def process(self, id_norma, text):

        call = self.llm.call
        f, subjects, interp = self.classificar_norma(id_norma, text)

        summary = call(
            "05_resumo_norma",
            {"INTEIRO_TEOR": text},
            lambda x: v.words(x["RESUMO"], 40, 50)
        )["RESUMO"]

        if f["FUNCIONAMENTO_BANCARIO"]:
            return self.distribuir_fb(id_norma, summary, f)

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
                    **self.contexto_fb(text),
                    "GERAL": subjects,
                    "ESPECIALIZADA": f
                },
                lambda x: v.special(x, self.special, text)
            )

            self.registrar_fb(id_norma, "09", f)

            if f["FUNCIONAMENTO_BANCARIO"]:
                return self.distribuir_fb(id_norma, summary, f)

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

        logging.info("Normas solicitadas: %d | falhas: %d", len(ids), len(errors))

        if errors:
            logging.warning("O resultado contém somente normas processadas integralmente.")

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

        logging.info(
            "Normas FB: %d | Normas convencionais: %d",
            df_fb["ID_NORMA"].nunique(), df_conv["ID_NORMA"].nunique()
        )

        df.to_parquet(
            path,
            engine="pyarrow",
            compression="snappy",
            index=False
        )

        return path, errors
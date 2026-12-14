import unittest
import tempfile
import shutil
import json

from pathlib import Path

import pandas as pd
import yaml

from src.pipeline import Pipeline
from src.llm import LLM


class FakeSDK:

    def get_completion(
        self,
        system_prompt,
        user_prompt,
        temperature
    ):

        c = json.loads(user_prompt)
        s = system_prompt

        if "Extraia exaustivamente" in s:

            return {
                "ELEMENTOS": [{
                    "DIMENSAO": "OBJETO",
                    "DESCRICAO": c["INTEIRO_TEOR"],
                    "EVIDENCIAS": [c["INTEIRO_TEOR"]]
                }]
            }

        if "Classifique todos" in s:

            t = c["INTERPRETACAO"]["ELEMENTOS"][0]["DESCRICAO"]

            return {
                "CLASSIFICACOES": [{
                    "MACROASSUNTO": (
                        "FUNCIONAMENTO BANCÁRIO"
                        if "governança" in t
                        else "CRÉDITO"
                    ),
                    "MICROASSUNTOS": [],
                    "EVIDENCIAS": [t]
                }]
            }

        if "Avalie independentemente" in s:

            t = c["INTERPRETACAO"]["ELEMENTOS"][0]["DESCRICAO"]

            yes = "governança" in t

            return {
                "FUNCIONAMENTO_BANCARIO": yes,
                "ENQUADRAMENTOS": [{
                    "MACROASSUNTO": "Institucional",
                    "MICROASSUNTO": "Governança",
                    "TOPICOS": ["Gestão"],
                    "EVIDENCIAS": [t]
                }] if yes else [],
                "FUNDAMENTACAO": "Teste sintético"
            }

        if "Resuma o inteiro" in s:

            return {
                "RESUMO": " ".join(["resumo"] * 45)
            }

        if "Compare norma e área" in s:

            return {
                "FAVORAVEIS": [],
                "CONTRARIAS": [],
                "LACUNAS": []
            }

        if "Classifique IMPACTA" in s:

            return {
                "AVALIACAO_IMPACTO": (
                    "IMPACTA"
                    if c["AREA"]["STRING"] == "A"
                    else "NAO_IMPACTA"
                ),
                "JUSTIFICATIVA": " ".join(
                    ["justificativa"] * 30
                ),
                "EVIDENCIAS": [
                    c["INTERPRETACAO"]["ELEMENTOS"][0]["DESCRICAO"]
                ]
            }

        raise AssertionError("Etapa inesperada")


class TestPipeline(unittest.TestCase):

    def test_end_to_end(self):

        with tempfile.TemporaryDirectory() as tmp:

            root = Path(tmp)
            source = Path(__file__).resolve().parents[1]

            shutil.copytree(
                source / "prompts",
                root / "prompts"
            )

            d = root / "data"

            normas = {
                "N1": "Regula governança.",
                "N2": "Regula crédito."
            }

            catalogo_areas = [
                {
                    "A": {
                        "Crédito": "Operações de crédito"
                    },
                    "B": {
                        "Crédito": "Outras atividades"
                    }
                }
            ]

            areas_fb = [
                {
                    "ID_NEGOCIO": "9869",
                    "NEGOCIO": "AGENCIA",
                    "LOCALIDADE": "CENTRO",
                    "MUNICIPIO": "RIO DE JANEIRO",
                    "ESTADO": "RJ"
                },
                {
                    "ID_NEGOCIO": "9870",
                    "NEGOCIO": "AGENCIA",
                    "LOCALIDADE": "ICARAI",
                    "MUNICIPIO": "NITEROI",
                    "ESTADO": "RJ"
                }
            ]

            arquivos = [
                ("normas_triadas", normas),
                ("catalogo_areas", catalogo_areas),
                ("areas_funcionamento_bancario", areas_fb)
            ]

            for name, obj in arquivos:

                (d / f"{name}.json").write_text(
                    json.dumps(obj, ensure_ascii=False),
                    encoding="utf-8"
                )

            pd.DataFrame(
                [
                    [
                        "FUNCIONAMENTO BANCÁRIO",
                        "Institucional",
                        "Governança"
                    ],
                    [
                        "CRÉDITO",
                        "Crédito",
                        "Operações"
                    ]
                ],
                columns=[
                    "MACROASSUNTO",
                    "DESCRICAO",
                    "MICROASSUNTO"
                ]
            ).to_excel(
                d / "taxonomia_assuntos.xlsx",
                index=False
            )

            pd.DataFrame(
                [
                    ["Institucional", "Governança", "Gestão"]
                ],
                columns=[
                    "MACROASSUNTO",
                    "MICROASSUNTO",
                    "TOPICO"
                ]
            ).to_excel(
                d / "taxonomia_funcionamento_bancario.xlsx",
                index=False
            )

            cfg = yaml.safe_load(
                (source / "config.yml").read_text(
                    encoding="utf-8"
                )
            )

            cfg["fb_mode"] = "exclusive"
            cfg["revision"] = "conditional"

            pipeline = Pipeline(
                root,
                cfg,
                LLM(root, cfg, FakeSDK())
            )

            path, errors = pipeline.run()

            self.assertEqual(errors, [])
            self.assertTrue(path.exists())

            df = pd.read_excel(
                path,
                sheet_name="AVALIACOES_IMPACTO",
                dtype={"ID_NEGOCIO": str}
            )

            self.assertEqual(len(df), 4)

            df_fb = df[df["ID_NORMA"] == "N1"]

            self.assertEqual(len(df_fb), 2)

            self.assertEqual(
                set(df_fb["ID_NEGOCIO"]),
                {"9869", "9870"}
            )

            self.assertTrue(
                (df_fb["NEGOCIO"] == "AGENCIA").all()
            )

            self.assertTrue(
                (df_fb["AVALIACAO_IMPACTO"] == "IMPACTA").all()
            )

            self.assertTrue(
                df_fb["STRING"].isna().all()
            )

            self.assertEqual(
                set(df_fb["LOCALIDADE"]),
                {"CENTRO", "ICARAI"}
            )

            self.assertEqual(
                set(df_fb["MUNICIPIO"]),
                {"RIO DE JANEIRO", "NITEROI"}
            )

            self.assertTrue(
                (df_fb["ESTADO"] == "RJ").all()
            )

            self.assertFalse(
                df_fb.duplicated(
                    subset=["ID_NORMA", "ID_NEGOCIO"]
                ).any()
            )

            df_conv = df[df["ID_NORMA"] == "N2"]

            self.assertEqual(len(df_conv), 2)

            self.assertEqual(
                set(df_conv["STRING"]),
                {"A", "B"}
            )

            self.assertTrue(
                df_conv["ID_NEGOCIO"].isna().all()
            )

            self.assertEqual(
                df_conv.set_index("STRING")[
                    "AVALIACAO_IMPACTO"
                ].to_dict(),
                {
                    "A": "IMPACTA",
                    "B": "NAO_IMPACTA"
                }
            )

            self.assertFalse(
                df_conv.duplicated(
                    subset=["ID_NORMA", "STRING", "NEGOCIO"]
                ).any()
            )

            audit = pd.read_excel(
                path,
                sheet_name="AUDITORIA"
            )

            audit_fb = audit[audit["ID_NORMA"] == "N1"]

            self.assertEqual(len(audit_fb), 2)

            self.assertTrue(
                (
                    audit_fb["TIPO_DISTRIBUICAO"]
                    == "FUNCIONAMENTO_BANCARIO"
                ).all()
            )

            self.assertTrue(
                audit_fb["CORRELACAO"].isna().all()
            )

            _, errors = pipeline.run()

            self.assertEqual(errors, [])


if __name__ == "__main__":

    unittest.main()
import importlib.util
import json
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

import pandas as pd
import yaml

from src.pipeline import COLS, Pipeline
from src.validacao import FB


ROOT = Path(__file__).resolve().parents[1]


class FakeLLM:
    def __init__(self, first, general="CREDITO", review=False):
        self.first = first
        self.general = general
        self.review = review
        self.calls = defaultdict(list)

    def call(self, stage, context, validate):
        self.calls[stage].append(context)
        if stage.startswith(("03", "04", "09")):
            flag = self.first if stage.startswith("03") else self.review
            result = {
                "FUNCIONAMENTO_BANCARIO": flag,
                "FUNDAMENTACAO": "A norma trata de obrigações associadas às atividades descritas na taxonomia." if flag else "Não foi identificada relação substantiva com a taxonomia especializada.",
                "EVIDENCIAS": ["Obrigação normativa sintetizada"]
            }
        elif stage.startswith("01"):
            result = {"ELEMENTOS": [{"DESCRICAO": "Objeto", "EVIDENCIAS": ["Evidência"]}]}
        elif stage.startswith("02"):
            result = {"CLASSIFICACOES": [{"MACROASSUNTO": self.general, "EVIDENCIAS": ["Evidência"]}]}
        elif stage.startswith("05"):
            result = {"RESUMO": " ".join(["resumo"] * 45)}
        elif stage.startswith("06"):
            result = {
                "FAVORAVEIS": [], "CONTRARIAS": [], "LACUNAS": [],
                "AVALIACAO_IMPACTO": "IMPACTA" if context["AREA"]["STRING"] == "S1" else "NAO_IMPACTA",
                "JUSTIFICATIVA": " ".join(["fundamento"] * 30), "EVIDENCIAS": ["Evidência"]
            }
        else:
            raise AssertionError(stage)
        validate(result)
        return result


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        d = self.root / "data"
        d.mkdir()
        inputs = {
            "normas_triadas.json": {"001": "Inteiro teor da norma"},
            "catalogo_areas.json": [{"S1": {"AREA": "Crédito"}, "S2": {"AREA": "Marketing"}}],
            "areas_funcionamento_bancario.json": [
                {"ID_NEGOCIO": i, "NEGOCIO": "AGENCIA", "LOCALIDADE": "X", "MUNICIPIO": "Y", "ESTADO": "Z"}
                for i in ("001", "002")
            ]
        }
        for name, value in inputs.items():
            (d / name).write_text(json.dumps(value), encoding="utf-8")
        pd.DataFrame([
            {"MACROASSUNTO": "FUNCIONAMENTO BANCÁRIO", "MACROASSUNTO_DESCR": "Agências", "MICROASSUNTO": "Atendimento"},
            {"MACROASSUNTO": "CREDITO", "MACROASSUNTO_DESCR": "Operações de crédito", "MICROASSUNTO": "Financiamento"}
        ]).to_excel(d / "taxonomia_assuntos.xlsx", index=False)
        pd.DataFrame([
            {"MACROASSUNTO": "ATENDIMENTO", "MICROASSUNTO": "Agências", "EXIGENCIA": "Horário"}
        ]).to_excel(d / "taxonomia_funcionamento_bancario.xlsx", index=False)
        self.cfg = yaml.safe_load((ROOT / "config.yml").read_text(encoding="utf-8"))

    def test_fb_exclusivo(self):
        llm = FakeLLM(True)
        pipeline = Pipeline(self.root, self.cfg, llm)
        rows = pipeline.process("001", pipeline.normas["001"])
        self.assertEqual(list(llm.calls), ["03_classificacao_funcionamento_bancario", "05_resumo_norma"])
        self.assertEqual(llm.calls["03_classificacao_funcionamento_bancario"][0]["INTEIRO_TEOR"], pipeline.normas["001"])
        self.assertEqual({r["ID_NEGOCIO"] for r in rows}, {"001", "002"})
        self.assertTrue(all(r["STRING"] is None and r["MACROASSUNTO"] == FB and r["AVALIACAO_IMPACTO"] == "IMPACTA" for r in rows))

    def test_divergencia(self):
        llm = FakeLLM(False, "Funcionamento Bancário", True)
        pipeline = Pipeline(self.root, self.cfg, llm)
        rows = pipeline.process("001", pipeline.normas["001"])
        self.assertEqual(len(llm.calls["04_consolidacao_classificacao"]), 1)
        self.assertTrue(all(r["MACROASSUNTO"] == FB for r in rows))

    def test_convencional(self):
        from concurrent.futures import ThreadPoolExecutor
        llm = FakeLLM(False)
        pipeline = Pipeline(self.root, self.cfg, llm)
        with ThreadPoolExecutor(max_workers=2) as executor:
            pipeline.executor_areas = executor
            rows = pipeline.process("001", pipeline.normas["001"])
        self.assertEqual({(r["STRING"], r["NEGOCIO"]) for r in rows}, {("S1", "AREA"), ("S2", "AREA")})
        self.assertTrue(all(r["ID_NEGOCIO"] is None for r in rows))
        self.assertEqual({r["AVALIACAO_IMPACTO"] for r in rows}, {"IMPACTA", "NAO_IMPACTA"})
        assunto = llm.calls["06_correlacao_norma_area"][0]["ASSUNTOS"][0]
        self.assertIn("Financiamento", assunto["MICROASSUNTOS"])
        self.assertEqual(assunto["DESCRICAO"], "Operações de crédito")

    def test_run_misto(self):
        from unittest.mock import patch

        class MixedLLM(FakeLLM):
            def call(self, stage, context, validate):
                if stage.startswith("03"):
                    flag = "especial" in context["INTEIRO_TEOR"]
                    result = {
                        "FUNCIONAMENTO_BANCARIO": flag,
                        "FUNDAMENTACAO": "Fundamento normativo",
                        "EVIDENCIAS": ["Evidência"]
                    }
                    validate(result)
                    return result
                return super().call(stage, context, validate)

        pipeline = Pipeline(self.root, self.cfg, MixedLLM(False))
        pipeline.normas = {"001": "Norma especial", "002": "Norma convencional"}
        saved = []

        def capture(df, path, **kwargs):
            saved.append(df.copy())

        with patch.object(pd.DataFrame, "to_parquet", capture):
            _, errors = pipeline.run()

        self.assertFalse(errors)
        df = saved[0]
        self.assertEqual(list(df.columns), COLS)
        self.assertEqual(len(df), 4)
        self.assertTrue(df[df.ID_NORMA == "001"].STRING.isna().all())
        self.assertTrue(df[df.ID_NORMA == "002"].ID_NEGOCIO.isna().all())

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "pyarrow não instalado")
    def test_parquet(self):
        pipeline = Pipeline(self.root, self.cfg, FakeLLM(True))
        path, errors = pipeline.run()
        self.assertFalse(errors)
        df = pd.read_parquet(path)
        self.assertEqual(list(df.columns), COLS)
        self.assertEqual(len(df), 2)
        self.assertEqual(set(df.ID_NEGOCIO), {"001", "002"})


if __name__ == "__main__":
    unittest.main()

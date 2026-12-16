import argparse
import logging
from pathlib import Path

import yaml

from src.llm import LLM
from src.pipeline import Pipeline
from src.validacao import FB


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--id-norma", action="append")
    p.add_argument("--config", default="config.yml")
    p.add_argument("--somente-classificacao", action="store_true")
    args = p.parse_args()

    root = Path(__file__).resolve().parent
    (root / "logs").mkdir(exist_ok=True)
    logging.basicConfig(
        filename=root / "logs" / "execucao.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s"
    )
    cfg = yaml.safe_load((root / args.config).read_text(encoding="utf-8"))
    pipeline = Pipeline(root, cfg, LLM(root, cfg))

    if args.somente_classificacao:
        errors = 0
        for id_norma in args.id_norma or pipeline.normas:
            try:
                f, subjects, _ = pipeline.classificar_norma(id_norma, pipeline.normas[id_norma])
                macros = FB if f["FUNCIONAMENTO_BANCARIO"] else "; ".join(
                    e["MACROASSUNTO"] for e in subjects
                )
                print(f'{id_norma} | {macros} | {f["FUNDAMENTACAO"]}')
            except Exception as exc:
                logging.exception("Falha na norma %s", id_norma)
                print(f"{id_norma} | ERRO | {exc}")
                errors += 1
        return int(bool(errors))

    path, errors = pipeline.run(args.id_norma)
    print(f"{path} | exceções: {len(errors)}")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())

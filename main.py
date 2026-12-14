import argparse, logging
from pathlib import Path
import yaml
from src.llm import LLM
from src.pipeline import Pipeline

def main():
    p=argparse.ArgumentParser(); p.add_argument('--id-norma',action='append'); p.add_argument('--config',default='config.yml'); args=p.parse_args()
    root=Path(__file__).resolve().parent
    (root/'logs').mkdir(exist_ok=True)
    logging.basicConfig(filename=root/'logs'/'execucao.log',level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    cfg=yaml.safe_load((root/args.config).read_text(encoding='utf-8'))
    pipeline=Pipeline(root,cfg,LLM(root,cfg))
    path,errors=pipeline.run(args.id_norma); print(f'{path} | exceções: {len(errors)}')
    return int(bool(errors))
if __name__=='__main__': raise SystemExit(main())

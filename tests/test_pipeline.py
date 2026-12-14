import unittest, tempfile, shutil, json
from pathlib import Path
import pandas as pd
import yaml
from src.pipeline import Pipeline
from src.llm import LLM

class FakeSDK:
    def get_completion(self,system_prompt,user_prompt,temperature):
        c=json.loads(user_prompt); s=system_prompt
        if 'Extraia exaustivamente' in s: return {'ELEMENTOS':[{'DIMENSAO':'OBJETO','DESCRICAO':c['INTEIRO_TEOR'],'EVIDENCIAS':[c['INTEIRO_TEOR']]}]}
        if 'Classifique todos' in s:
            t=c['INTERPRETACAO']['ELEMENTOS'][0]['DESCRICAO']; return {'CLASSIFICACOES':[{'MACROASSUNTO':'FUNCIONAMENTO BANCÁRIO' if 'governança' in t else 'CRÉDITO','MICROASSUNTOS':[],'EVIDENCIAS':[t]}]}
        if 'Avalie independentemente' in s:
            t=c['INTERPRETACAO']['ELEMENTOS'][0]['DESCRICAO']; yes='governança' in t; return {'FUNCIONAMENTO_BANCARIO':yes,'ENQUADRAMENTOS':[{'MACROASSUNTO':'Institucional','MICROASSUNTO':'Governança','TOPICOS':['Gestão'],'EVIDENCIAS':[t]}] if yes else [],'FUNDAMENTACAO':'Teste sintético'}
        if 'Resuma o inteiro' in s: return {'RESUMO':' '.join(['resumo']*45)}
        if 'Compare norma e área' in s: return {'FAVORAVEIS':[],'CONTRARIAS':[],'LACUNAS':[]}
        if 'Classifique IMPACTA' in s: return {'AVALIACAO_IMPACTO':'IMPACTA' if c['AREA']['STRING']=='A' else 'NAO_IMPACTA','JUSTIFICATIVA':' '.join(['justificativa']*30),'EVIDENCIAS':[c['INTERPRETACAO']['ELEMENTOS'][0]['DESCRICAO']]}
        raise AssertionError('Etapa inesperada')

class TestPipeline(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=Path(__file__).resolve().parents[1]; shutil.copytree(source/'prompts',root/'prompts'); d=root/'data'; d.mkdir()
            for name,obj in [('normas_triadas',{'N1':'Regula governança.','N2':'Regula crédito.'}),('catalogo_areas',[{'A':{'Crédito':'Crédito'},'B':{'Crédito':'Outro'}}]),('areas_funcionamento_bancario',[{'B':{'Crédito':'Outro'}}])]: (d/(name+'.json')).write_text(json.dumps(obj),encoding='utf-8')
            pd.DataFrame([['FUNCIONAMENTO BANCÁRIO','Institucional','Governança'],['CRÉDITO','Crédito','Operações']],columns=['MACROASSUNTO','DESCRICAO','MICROASSUNTO']).to_excel(d/'taxonomia_assuntos.xlsx',index=False)
            pd.DataFrame([['Institucional','Governança','Gestão']],columns=['MACROASSUNTO','MICROASSUNTO','TOPICO']).to_excel(d/'taxonomia_funcionamento_bancario.xlsx',index=False)
            cfg=yaml.safe_load((source/'config.yml').read_text()); pipeline=Pipeline(root,cfg,LLM(root,cfg,FakeSDK())); path,errors=pipeline.run(); self.assertEqual(errors,[])
            df=pd.read_excel(path); self.assertEqual(len(df),3); self.assertEqual(df[df.ID_NORMA=='N1'].STRING.tolist(),['B']); self.assertEqual(df[df.ID_NORMA=='N2'].AVALIACAO_IMPACTO.tolist(),['IMPACTA','NAO_IMPACTA'])
            self.assertEqual(pipeline.run()[1],[])

import json, logging
from pathlib import Path
import pandas as pd
from tqdm import tqdm
from .utils import areas, taxonomy, read_json
from . import validacao as v

COLS=['ID_NORMA','RESUMO','MACROASSUNTO','STRING','NEGOCIO','AVALIACAO_IMPACTO','JUSTIFICATIVA']
class Pipeline:
    def __init__(self,root,config,llm):
        self.root,self.cfg,self.llm=root,config,llm
        d=root/'data'; self.normas=read_json(d/'normas_triadas.json')
        self.areas=areas(d/'catalogo_areas.json'); self.fb=areas(d/'areas_funcionamento_bancario.json')
        if not self.fb.keys() <= self.areas.keys(): raise ValueError('Catálogo especial contém áreas fora do geral')
        self.general=taxonomy(d/'taxonomia_assuntos.xlsx',config['columns']['geral'])
        self.special=taxonomy(d/'taxonomia_funcionamento_bancario.xlsx',config['columns']['fb'],True)
        if v.FB not in self.general: raise ValueError('Funcionamento Bancário ausente da taxonomia geral')
        if config['fb_mode'] not in ('exclusive','mixed') or config['revision'] not in ('all','conditional','none'): raise ValueError('Configuração inválida')
    def process(self,id,text):
        call=self.llm.call
        interp=call('01_interpretacao_norma',{'INTEIRO_TEOR':text},lambda x:v.interpretation(x,text))
        base={'INTERPRETACAO':interp}
        g=call('02_classificacao_assuntos',{**base,'TAXONOMIA':self.general},lambda x:v.general(x,self.general,text))
        f=call('03_classificacao_funcionamento_bancario',{**base,'DEFINICAO':self.general[v.FB],'TAXONOMIA':self.special},lambda x:v.special(x,self.special,text))
        original_g=any(e['MACROASSUNTO']==v.FB for e in g['CLASSIFICACOES']); original_f=f['FUNCIONAMENTO_BANCARIO']
        if original_g != original_f:
            f=call('04_consolidacao_classificacao',{'INTEIRO_TEOR':text,'GERAL':g,'ESPECIALIZADA':f,'TAXONOMIA':self.special},lambda x:v.special(x,self.special,text))
        summary=call('05_resumo_norma',{'INTEIRO_TEOR':text},lambda x:v.words(x['RESUMO'],40,50))['RESUMO']
        def evaluate(f, force=False):
            subjects=[e for e in g['CLASSIFICACOES'] if e['MACROASSUNTO']!=v.FB]
            macros=[e['MACROASSUNTO'] for e in subjects]+([v.FB] if f['FUNCIONAMENTO_BANCARIO'] else [])
            if not macros: raise ValueError('Nenhum macroassunto válido')
            rows=[]; audit=[]
            for key,area in self.areas.items():
                if f['FUNCIONAMENTO_BANCARIO'] and key in self.fb:
                    decision={'AVALIACAO_IMPACTO':'IMPACTA','JUSTIFICATIVA':'A norma foi enquadrada na taxonomia especializada de Funcionamento Bancário e sua distribuição a esta área decorre da regra institucional de encaminhamento aplicável às áreas do catálogo específico.'}
                elif f['FUNCIONAMENTO_BANCARIO'] and self.cfg['fb_mode']=='exclusive': continue
                else:
                    ctx={**base,'ASSUNTOS':subjects,'AREA':area}
                    corr=call('06_correlacao_norma_area',ctx,lambda x:v.correlation(x,text,area))
                    decision=call('07_avaliacao_impacto',{**ctx,'CORRELACAO':corr},lambda x:v.decision(x,text))
                    initial=decision
                    review=force or self.cfg['revision']=='all' or (self.cfg['revision']=='conditional' and (corr['LACUNAS'] or (corr['FAVORAVEIS'] and (corr['CONTRARIAS'] or decision['AVALIACAO_IMPACTO']=='NAO_IMPACTA'))))
                    if review:
                        decision=call('08_revisao_impacto',{**ctx,'CORRELACAO':corr,'DECISAO':decision,'INTEIRO_TEOR':text},lambda x:v.decision(x,text))
                    audit.append({'ID_NORMA':id,'STRING':key[0],'NEGOCIO':key[1],'CORRELACAO':json.dumps(corr,ensure_ascii=False),'INICIAL':initial['AVALIACAO_IMPACTO'],'FINAL':decision['AVALIACAO_IMPACTO']})
                v.words(decision['JUSTIFICATIVA'],25,40)
                rows.append(dict(ID_NORMA=id,RESUMO=summary,MACROASSUNTO='; '.join(macros),STRING=key[0],NEGOCIO=key[1],AVALIACAO_IMPACTO=decision['AVALIACAO_IMPACTO'],JUSTIFICATIVA=decision['JUSTIFICATIVA']))
            return rows,audit
        rows,audit=evaluate(f)
        if not any(r['AVALIACAO_IMPACTO']=='IMPACTA' for r in rows):
            f=call('09_reavaliacao_cobertura',{'INTEIRO_TEOR':text,'GERAL':g,'ESPECIALIZADA':f,'TAXONOMIA':self.special},lambda x:v.special(x,self.special,text))
            rows,audit=evaluate(f,True)
        exception=None if any(r['AVALIACAO_IMPACTO']=='IMPACTA' for r in rows) else 'Sem destinatários: revisão humana obrigatória'
        return rows,audit,{'ID_NORMA':id,'GERAL':json.dumps(g,ensure_ascii=False),'FB_GERAL':original_g,'FB_ESPECIALIZADO':original_f,'FB_FINAL':f['FUNCIONAMENTO_BANCARIO'],'DETALHES':json.dumps(f,ensure_ascii=False)},exception
    def run(self,ids=None):
        rows=[]; audit=[]; themes=[]; exceptions=[]
        for id in tqdm(ids if ids is not None else self.normas,desc='Normas'):
            try:
                r,a,t,e=self.process(id,self.normas[id]); rows.extend(r); audit.extend(a); themes.append(t)
                if e: exceptions.append({'ID_NORMA':id,'MOTIVO':e})
            except Exception as exc:
                logging.exception('Falha na norma %s',id); exceptions.append({'ID_NORMA':id,'MOTIVO':str(exc)})
        df=pd.DataFrame(rows,columns=COLS)
        if df.duplicated(['ID_NORMA','STRING','NEGOCIO']).any(): raise ValueError('Duplicidade na saída')
        path=self.root/'outputs'/'avaliacoes_impacto.xlsx'; path.parent.mkdir(exist_ok=True)
        with pd.ExcelWriter(path,engine='openpyxl') as writer:
            for name,frame in [('AVALIACOES_IMPACTO',df),('CLASSIFICACAO_TEMATICA',pd.DataFrame(themes)),('AUDITORIA',pd.DataFrame(audit)),('EXCECOES',pd.DataFrame(exceptions,columns=['ID_NORMA','MOTIVO']))]:
                frame.to_excel(writer,sheet_name=name,index=False)
                ws=writer.sheets[name]; ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
                for row in ws.iter_rows():
                    for cell in row:
                        if cell.data_type=='f': cell.data_type='s'
        return path,exceptions

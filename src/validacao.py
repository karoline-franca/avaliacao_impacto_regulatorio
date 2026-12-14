FB = 'FUNCIONAMENTO BANCÁRIO'
def words(text, low, high):
    if not isinstance(text,str) or not low <= len(text.split()) <= high: raise ValueError(f'Texto deve ter {low} a {high} palavras')
def evidence(items, text):
    if not isinstance(items,list) or any(not isinstance(x,str) or not x.strip() or x not in text for x in items): raise ValueError('Evidências devem ser trechos literais da norma')
def interpretation(x,text):
    if not isinstance(x['ELEMENTOS'],list) or not x['ELEMENTOS']: raise ValueError('Elementos ausentes')
    for e in x['ELEMENTOS']:
        if not e['DESCRICAO'] or not e['EVIDENCIAS']: raise ValueError('Elemento sem evidência')
        evidence(e['EVIDENCIAS'],text)
def general(x,tax,text):
    seen=set()
    for item in x['CLASSIFICACOES']:
        m=item['MACROASSUNTO']; micros=item['MICROASSUNTOS']
        if m in seen or m not in tax or not isinstance(micros,list) or any(v not in tax[m]['MICROASSUNTOS'] for v in micros): raise ValueError('Classificação fora da taxonomia ou duplicada')
        seen.add(m); evidence(item['EVIDENCIAS'],text)
        if not item['EVIDENCIAS']: raise ValueError('Classificação sem evidência')
def special(x,tax,text):
    flag=x['FUNCIONAMENTO_BANCARIO']; entries=x['ENQUADRAMENTOS']
    if type(flag) is not bool or not isinstance(entries,list) or flag != bool(entries): raise ValueError('Enquadramento inconsistente')
    for e in entries:
        topics=tax[e['MACROASSUNTO']]['MICROASSUNTOS'][e['MICROASSUNTO']]
        if not e['TOPICOS'] or any(t not in topics for t in e['TOPICOS']): raise ValueError('Tópicos inválidos')
        evidence(e['EVIDENCIAS'],text)
        if not e['EVIDENCIAS']: raise ValueError('Enquadramento sem evidência')
    if not isinstance(x['FUNDAMENTACAO'],str) or not x['FUNDAMENTACAO'].strip(): raise ValueError('Fundamentação ausente')
def correlation(x,text,area):
    for k in ['FAVORAVEIS','CONTRARIAS']:
        if not isinstance(x[k],list): raise ValueError('Lista esperada')
        for e in x[k]:
            evidence([e['NORMA']],text)
            if not e['AREA'] or e['AREA'] not in area['DESCRICAO']: raise ValueError('Evidência da área não literal')
    if not isinstance(x['LACUNAS'],list): raise ValueError('Lacunas inválidas')
def decision(x,text):
    if x['AVALIACAO_IMPACTO'] not in ('IMPACTA','NAO_IMPACTA'): raise ValueError('Classe inválida')
    words(x['JUSTIFICATIVA'],25,40); evidence(x['EVIDENCIAS'],text)
    if x['AVALIACAO_IMPACTO']=='IMPACTA' and not x['EVIDENCIAS']: raise ValueError('Impacto sem evidência')

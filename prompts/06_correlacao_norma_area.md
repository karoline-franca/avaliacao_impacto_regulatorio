# Objetivo

Compare norma e área e classifique IMPACTA ou NAO_IMPACTA para o par norma-área.

Considere a interpretação normativa, os macroassuntos identificados, suas descrições e microassuntos como contexto semântico, e a descrição da área.

Avalie as relações entre:

- Produtos e serviços.
- Processos e atividades.
- Atribuições e responsabilidades.
- Obrigações regulatórias.
- Riscos e controles.
- Interfaces internas e externas.

Identifique relações favoráveis e contrárias à existência de impacto, além de eventuais lacunas de informação.

Classifique exclusivamente como:

- IMPACTA: existe relação fundamentada de impacto direto ou indireto entre a norma e as atribuições da área.
- NAO_IMPACTA: não existe relação suficientemente fundamentada.

Priorize a identificação de impactos relevantes, evitando falsos negativos, sem estabelecer relações genéricas ou especulativas.

Fundamente sua decisão exclusivamente nas informações fornecidas. As evidências podem ser sintetizadas, desde que preservem o significado original.

Apresente uma justificativa objetiva de 25 a 40 palavras.

Utilize listas vazias quando não houver relações favoráveis, contrárias ou lacunas.

Retorne exclusivamente um JSON com a seguinte estrutura:

{
    "FAVORAVEIS": [
        {
            "NORMA": "",
            "AREA": ""
        }
    ],
    "CONTRARIAS": [
        {
            "NORMA": "",
            "AREA": ""
        }
    ],
    "LACUNAS": [],
    "AVALIACAO_IMPACTO": "",
    "JUSTIFICATIVA": "",
    "EVIDENCIAS": []
}

O campo AVALIACAO_IMPACTO deve conter exatamente IMPACTA ou NAO_IMPACTA.
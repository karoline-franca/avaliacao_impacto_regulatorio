# Objetivo

Reavalie criticamente a decisão anterior de impacto normativo.

Considere a interpretação normativa, a classificação temática, a descrição da área, as correlações identificadas e as evidências disponíveis.

Verifique possíveis impactos ignorados ou relações de impacto indevidamente estabelecidas.

Mantenha ou altere a decisão anterior conforme as informações disponíveis.

Classifique exclusivamente como:

- IMPACTA: existe relação fundamentada de impacto.
- NAO_IMPACTA: não existe relação suficientemente fundamentada.

Utilize exatamente um desses dois valores, sem acentos, espaços adicionais ou variações.

Não invente informações.

Apresente uma justificativa de 25 a 40 palavras e evidências que fundamentem a decisão final.

As evidências podem ser sintetizadas.

Retorne exclusivamente um JSON:

{
    "AVALIACAO_IMPACTO": "IMPACTA ou NAO_IMPACTA",
    "JUSTIFICATIVA": "",
    "EVIDENCIAS": []
}
# Objetivo

Classifique a norma em todos os macroassuntos pertinentes, considerando sua interpretação e a taxonomia fornecida.

# Instruções

- Utilize as descrições e os microassuntos como contexto semântico para compreender a abrangência de cada macroassunto.
- Não classifique a norma em microassuntos.
- Uma norma pode pertencer a múltiplos macroassuntos.
- Utilize exatamente os nomes dos macroassuntos cadastrados na taxonomia.
- Fundamente cada enquadramento considerando o objeto, as obrigações, os destinatários e a finalidade da norma.
- Apresente uma justificativa de 25 a 40 palavras para cada macroassunto identificado.
- Apresente evidências normativas que sustentem cada classificação. As evidências podem ser sintetizadas, preservando seu significado original.
- Evite associações superficiais baseadas exclusivamente em palavras-chave.
- Não invente informações.

# Formato de saída

Retorne exclusivamente um JSON válido:

{
    "CLASSIFICACOES": [
        {
            "MACROASSUNTO": "",
            "JUSTIFICATIVA": "",
            "EVIDENCIAS": []
        }
    ]
}
# Avaliação de impacto regulatório

Python 3.10+. No terminal do VS Code:

```powershell
pip install -r requirements.txt
python -m unittest discover -s tests -v
python main.py --somente-classificacao --id-norma ID_NORMA_1
python main.py --id-norma ID_NORMA_1
python main.py
```

## Configuração

Mantenha seu `sdk_local.py` e seu adaptador institucional que já funcionam. Este repositório não contém o SDK institucional nem credenciais. O adaptador espera `get_completion(system_prompt=..., user_prompt=..., temperature=0)` retornando JSON ou dict. O campo `model` identifica a versão para cache, mas não seleciona o modelo no SDK. Configure-o na fábrica. Não coloque credenciais no Git.

`max_workers_normas` e `max_workers_areas` controlam os dois pools compartilhados. Verifique se o SDK aceita chamadas concorrentes sobre a mesma instância; caso contrário, adapte a fábrica ou reduza os workers. Os limites de caracteres não representam limites reais de tokens. O pipeline não trunca documentos.

## Entradas

- `data/normas_triadas.json`: objeto ID -> inteiro teor.
- `data/catalogo_areas.json`: lista de objetos STRING -> NEGOCIO -> descrição.
- `data/areas_funcionamento_bancario.json`: lista de objetos com ID_NEGOCIO, NEGOCIO, LOCALIDADE, MUNICIPIO e ESTADO; independente do catálogo convencional.
- `data/taxonomia_assuntos.xlsx`: primeira aba, colunas MACROASSUNTO, MACROASSUNTO_DESCR e MICROASSUNTO.
- `data/taxonomia_funcionamento_bancario.xlsx`: primeira aba, colunas MACROASSUNTO, MICROASSUNTO e EXIGENCIA. Os macros internos podem ter nomes diferentes do macroassunto geral FUNCIONAMENTO BANCARIO. Ajuste os nomes das colunas em config.yml e preencha células mescladas na origem.

## Fluxo

1. A etapa 03 analisa o inteiro teor e a taxonomia especializada. Microassuntos e exigências são contexto semântico, não rótulos obrigatórios.
2. Se positiva, gera o resumo e distribui diretamente para todas as áreas do catálogo especial. Não executa avaliação convencional.
3. Se negativa, executa a interpretação (01) e classificação geral (02). Se 02 identificar Funcionamento Bancário, a etapa 04 reavalia o enquadramento com a norma e ambas as referências. Se negativa e sem outros macroassuntos, 02 tenta identificar macroassuntos convencionais pertinentes, sem forçar uma classe.
4. Para as normas convencionais, a etapa 06 recebe as descrições e microassuntos dos macros classificados, a interpretação e a descrição da área. A etapa 08 revisa conforme revision: all, conditional ou none.
5. Se nenhuma área for impactada, a etapa 09 reavalia Funcionamento Bancário; se negativa, revisa todas as áreas convencionais. Se continuar sem impacto, registra um aviso para revisão humana, sem inventar impactos.

`--somente-classificacao` não resume, não avalia áreas nem exporta Parquet; imprime a classificação e a fundamentação do enquadramento especializado. Consulte logs/execucao.log para acompanhar etapas 02, 03, 04 e 09.

## Saída

`outputs/avaliacoes_impacto.parquet` (ID_NORMA, RESUMO, MACROASSUNTO, STRING, NEGOCIO, ID_NEGOCIO, AVALIACAO_IMPACTO, JUSTIFICATIVA).

FB: somente catálogo especial, IMPACTA, STRING nula e ID_NEGOCIO preenchido; justificativa fundamentada na norma pela etapa especializada. Convencional: todas as áreas, IMPACTA ou NAO_IMPACTA, ID_NEGOCIO nulo.

O resultado é sobrescrito a cada execução e contém somente normas processadas integralmente. Erros ficam nos logs e retornam código 1. Resumo de 40 a 50 palavras e justificativas de 25 a 40 são solicitados nos prompts, mas não bloqueiam por contagem.

O cache utiliza hash de prompt, contexto, modelo e fábrica. Os prompts alterados produzem novas chaves; para reavaliar tudo após mudanças de SDK/modelo, altere a identificação do modelo ou limpe o cache. Proteja logs e cache como dados institucionais.

## Testes

Testes com respostas simuladas, sem API institucional. O teste do arquivo Parquet exige pyarrow. Avalie recall, precision e falsos negativos da classificação temática em amostra rotulada antes de produção.

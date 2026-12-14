# Avaliação de impacto regulatório

Python 3.10+. No terminal do VS Code:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m unittest discover -s tests -v
python main.py --id-norma ID_NORMA_1
python main.py
```

## Configuração
Edite `sdk_local.py` para instanciar seu SDK. O adaptador espera `get_completion(system_prompt=..., user_prompt=..., temperature=0)` retornando texto JSON ou dict; adapte `src/llm.py` se o SDK retornar um objeto. O campo model em config.yml identifica a versão para cache, não seleciona o modelo no SDK: configure o modelo na fábrica. Não coloque credenciais no Git. Use variáveis de ambiente conforme seu SDK.

## Entradas
- `data/normas_triadas.json`: objeto ID -> inteiro teor.
- `data/catalogo_areas.json` e `data/areas_funcionamento_bancario.json`: lista de objetos STRING -> NEGOCIO -> descrição. Catálogo especial deve ser subconjunto do geral pela chave composta.
- `data/taxonomia_assuntos.xlsx`: primeira aba, uma linha por macro/micro, colunas MACROASSUNTO, DESCRICAO, MICROASSUNTO.
- `data/taxonomia_funcionamento_bancario.xlsx`: primeira aba, uma linha por macro interno/micro/tópico, colunas MACROASSUNTO, MICROASSUNTO, TOPICO. Macros internos podem ter nomes diferentes de FUNCIONAMENTO BANCÁRIO. Ajuste nomes em config.yml; opcionalmente adicione description. Preencha células mescladas e desagregue listas em linhas antes da execução.

## Regras e operação
O fluxo exclusivo (default) exporta apenas destinatários do catálogo especial para normas FB. `fb_mode: mixed` avalia também as demais áreas. Não atribui negativos fictícios. `revision: all|conditional|none` controla revisão normal; cobertura sempre revisa todos os pares convencionais se necessário. Divergências temáticas são resolvidas pelo prompt 04. Sem destinatários, encaminha para revisão humana na aba EXCECOES. Falhas não viram negativos; a norma com erro não é exportada na aba principal e o processo retorna código 1 se houver exceções. A saída é sobrescrita a cada execução; arquive versões quando necessário.

Cache por hash do prompt, contexto e identificação do modelo; altere a identificação ou limpe cache ao trocar SDK/modelo. Cache e logs podem conter dados sensíveis: use armazenamento institucional protegido. Execução sequencial, sem concorrência. O limite max_chars é uma proteção aproximada, não contagem de tokens. Não há chunking automático: entradas acima do limite geram exceção, sem truncamento. As evidências literais são validadas, mas isso não comprova a correção semântica. A revisão recebe o inteiro teor para mitigar perdas da extração inicial. Não há garantia de ganho de recall sem avaliação com rótulos humanos.

## Saída
outputs/avaliacoes_impacto.xlsx: AVALIACOES_IMPACTO (sete colunas), CLASSIFICACAO_TEMATICA (inclui FB e tópicos em JSON), AUDITORIA, EXCECOES. Resumo 40–50 palavras; justificativa 25–40. Contagem por espaços. Excel tem limite de 32767 caracteres por célula; evidências completas permanecem no cache.

## Testes
Testes locais com SDK simulado, sem chamadas externas. Não representam validação de qualidade regulatória. Antes de produção, compare com o prompt original usando recall, precision, falsos negativos, custo e latência, agrupando por ID_NORMA.

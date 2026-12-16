import json, hashlib, time, importlib
from uuid import uuid4
from pathlib import Path

class LLM:
    def __init__(self, root, config, sdk=None):
        self.root, self.config = root, config
        if sdk is None:
            module, name = config['sdk_factory'].split(':')
            sdk = getattr(importlib.import_module(module), name)()
        self.sdk = sdk

    def call(self, stage, context, validate=lambda x: None):
        prompt = (self.root/'prompts'/f'{stage}.md').read_text(encoding='utf-8')
        payload = json.dumps(context, ensure_ascii=False, sort_keys=True)

        if len(payload) > self.config['max_chars']:
            raise ValueError(
                f'Contexto excede limite configurado: {stage} | '
                f'Tamanho recebido: {len(payload):,} caracteres | '
                f'Limite configurado: {self.config["max_chars"]:,} caracteres | '
                f'Não será truncado.'
            )
        key = hashlib.sha256(json.dumps([prompt,payload,self.config['model'],self.config['sdk_factory'],0],ensure_ascii=False).encode()).hexdigest()
        path = self.root/'cache'/f'{key}.json'
        path.parent.mkdir(exist_ok=True)
        if path.exists():
            try:
                result = json.loads(path.read_text(encoding='utf-8'))
                validate(result)
                return result
            except (ValueError, KeyError, TypeError):
                pass
        error = ''
        for attempt in range(self.config['max_attempts']):
            try:
                raw = self.sdk.get_completion(system_prompt=prompt,user_prompt=payload + ('\nCorrija a saída anterior: '+error if error else ''),temperature=0)
                if isinstance(raw,str):
                    raw = raw.strip()
                    if raw.startswith('```'):
                        raw = raw.split('\n',1)[1].rsplit('```',1)[0]
                    result = json.loads(raw)
                else:
                    result = raw
                if not isinstance(result,dict): raise ValueError('Esperado objeto JSON')
                validate(result)
                tmp = path.with_suffix(f'.{uuid4().hex}.tmp')
                tmp.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
                tmp.replace(path)
                return result
            except Exception as exc:
                error = str(exc)[:500]
                if attempt+1 < self.config['max_attempts']: time.sleep(1)
        raise RuntimeError(f'{stage}: {error}')

from scout.runenv import env, offline
import json
import os
import re
import time
from typing import Any
from openai import OpenAI
from pydantic import BaseModel, ValidationError
from scout.config import load_settings
from scout.schemas import LLMCall, RunTrace, schema_prompt

class BudgetExceeded(RuntimeError):
    pass

class BudgetGuard:
    def __init__(self, budgets: dict[str, int] | None = None, trace: RunTrace | None = None):
        self.budgets = budgets or load_settings()['budgets']
        self.trace = trace if trace is not None else RunTrace()
        self.reserve: dict[str, int] = {}  # held back for later stages, e.g. searches kept for evidence
    def check(self, kind: str) -> None:
        key, used = {'llm': ('max_llm_calls', len(self.trace.calls)), 'pages': ('max_pages', len(self.trace.pages)), 'searches': ('max_searches', len(self.trace.searches))}[kind]
        if used >= self.budgets[key] - self.reserve.get(key, 0):
            raise BudgetExceeded(f'{key} budget exceeded')

class MockProvider:
    def generate(self, task: str, user: str) -> dict[str, Any]:
        if task == 'signals':
            try:  # Daniel's D1 offline answers (scout/mock_signals.py), when present
                from scout.mock_signals import generate_signals
                return generate_signals(user)
            except ImportError:
                return {'keep': []}
        from scout.mock_data import generate
        return generate(task, user)

class Router:
    def __init__(self, settings: dict[str, Any] | None = None, guard: BudgetGuard | None = None):
        self.settings = settings or load_settings()
        self.guard = guard
    def _request(self, provider: str, model: str, system: str, user: str, task: str, json_mode: bool = True) -> tuple[str, int | None, int | None]:
        if provider == 'mock':
            return json.dumps(MockProvider().generate(task, user)), None, None
        config = self.settings['providers'][provider]
        key = env(config.get('api_key_env') or '')
        client = OpenAI(base_url=config['base_url'], api_key=key or 'ollama', timeout=30, max_retries=0)
        extra = {'response_format': {'type': 'json_object'}} if json_mode else {}
        result = client.chat.completions.create(model=model, messages=[{'role': 'system', 'content': system}, {'role': 'user', 'content': user}], **extra, temperature=0.0 if task in ('judge', 'discovery_extract', 'signals') else 0.3)
        usage = result.usage
        return result.choices[0].message.content or '', usage.prompt_tokens if usage else None, usage.completion_tokens if usage else None
    def call_json(self, tier: str, system: str, user: str, schema_model: type[BaseModel], trace: RunTrace, task: str = '') -> Any:
        instruction = system + '\nReturn only a JSON object matching this schema: ' + schema_prompt(schema_model)
        errors: list[str] = []
        for choice in self.settings['tiers'][tier]:
            provider, model = choice['provider'], choice['model']
            config = self.settings['providers'][provider]
            if provider not in ('ollama', 'mock') and not env(config.get('api_key_env') or ''):
                continue
            prompt = user
            json_mode = True
            for attempt in range(2):
                if self.guard:
                    self.guard.check('llm')
                start = time.monotonic()
                raw = ''
                record = LLMCall(provider=provider, model=model, tier=tier)
                try:
                    raw, tokens_in, tokens_out = (self._request(provider, model, instruction, prompt, task) if json_mode else self._request(provider, model, instruction, prompt, task, json_mode=False))
                    record.tokens_in = tokens_in if tokens_in is not None else max(1, (len(instruction) + len(prompt)) // 4)
                    record.tokens_out = tokens_out if tokens_out is not None else max(1, len(raw) // 4)
                    cleaned = re.sub(r'<think\b[^>]*>.*?</think\s*>', '', raw, flags=re.I | re.S).strip()
                    cleaned = re.sub(r'^```(?:json)?\s*|\s*```$', '', cleaned, flags=re.I)
                    pos = cleaned.find('{')
                    if pos < 0:
                        raise ValueError('No JSON object found')
                    obj, _ = json.JSONDecoder().raw_decode(cleaned[pos:])
                    result = schema_model.model_validate(obj)
                    record.ok = True
                    return result
                except (ValidationError, json.JSONDecodeError, ValueError) as exc:
                    message = re.sub(r'org_[A-Za-z0-9]+', 'org_…', str(exc))
                    record.error = message
                    errors.append(f'{provider}: {message}')
                    if attempt == 0:
                        prompt = user + '\nRepair your previous JSON. Validation error: ' + str(exc) + '\nPrevious response: ' + raw
                        continue
                    break
                except Exception as exc:
                    message = re.sub(r'org_[A-Za-z0-9]+', 'org_…', str(exc))
                    record.error = message
                    errors.append(f'{provider}: {message}')
                    status = getattr(exc, 'status_code', None)
                    if status == 400 and 'json' in str(exc).lower() and attempt == 0:
                        json_mode = False  # provider-side JSON mode rejected the output: ask again in plain mode, parse it ourselves
                        continue
                    if status in (500, 502, 503) and provider == 'gemini' and attempt == 0:
                        time.sleep(2.0)  # Gemini's free tier returns 503 when briefly overloaded
                        continue
                    if status == 429 and provider in ('groq', 'openrouter') and attempt == 0:
                        headers = getattr(getattr(exc, 'response', None), 'headers', {}) or {}
                        try:
                            delay = min(8.0, max(0.0, float(headers.get('retry-after', headers.get('Retry-After', 0)))))
                        except (TypeError, ValueError):
                            delay = 0.0
                        if delay:
                            time.sleep(delay)
                        continue
                    break
                finally:
                    record.latency_ms = round((time.monotonic() - start) * 1000, 2)
                    if not record.tokens_in:
                        record.tokens_in = max(1, (len(instruction) + len(prompt)) // 4)
                    if raw and not record.tokens_out:
                        record.tokens_out = max(1, len(raw) // 4)
                    trace.calls.append(record)
        raise RuntimeError('All providers failed or lack keys: ' + '; '.join(errors))

def main() -> None:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--ping', action='store_true')
    if parser.parse_args().ping:
        config = load_settings()
        router = Router(config)
        for provider, opts in config['providers'].items():
            if provider == 'mock' or (provider != 'ollama' and not env(opts.get('api_key_env') or '')):
                continue
            models = [x['model'] for tier in config['tiers'].values() for x in tier if x['provider'] == provider]
            if not models:
                continue
            try:
                router._request(provider, models[0], 'Return JSON.', 'Return an object with ok true.', 'ping')
                print(f'{provider}: ok')
            except Exception as exc:
                print(f'{provider}: {type(exc).__name__}: {exc}')

if __name__ == '__main__':
    main()

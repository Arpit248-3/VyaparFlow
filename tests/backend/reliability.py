"""Capture provider observations without recording inputs or response payloads."""

import json
from time import monotonic
from unittest.mock import patch

from pydantic import ValidationError

from backend import providers


class MeasuredProvider:
    def __init__(self, provider, schema, observations):
        self.provider = provider
        self.schema = schema
        self.observations = observations

    def generate(self, prompt, source, schema):
        started = monotonic()
        observation = {"model": self.provider.model, "schema_valid": False}
        post = providers.post

        def record_usage(*args, **kwargs):
            response = post(*args, **kwargs)
            raw_usage = response.get("usageMetadata") or response.get("usage") or {}
            for label, aliases in {
                "input_tokens": ("promptTokenCount", "prompt_tokens"),
                "output_tokens": ("candidatesTokenCount", "completion_tokens"),
                "total_tokens": ("totalTokenCount", "total_tokens"),
            }.items():
                for key in aliases:
                    if isinstance(raw_usage.get(key), int):
                        observation[label] = raw_usage[key]
                        break
            return response

        try:
            with patch.object(providers, "post", record_usage):
                raw = self.provider.generate(prompt, source, schema)
            if raw is None:
                observation["outcome"] = "no_output"
            else:
                try:
                    value = self.schema.model_validate_json(raw)
                    observation.update(outcome="valid", schema_valid=True, intent=value.intent)
                except ValidationError:
                    observation["outcome"] = "invalid_schema"
            return raw
        except Exception as error:
            observation["outcome"] = str(error) if str(error).startswith("HTTP ") else type(error).__name__
            raise
        finally:
            observation["ms"] = round((monotonic() - started) * 1000)
            self.observations.append(observation)


def record_evaluation(record_property, **result):
    record_property("evaluation", json.dumps(result, ensure_ascii=True))

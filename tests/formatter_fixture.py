"""Test-only Jinja formatter double; never import or initialize llama_cpp.

The application still selects the template, obtains BOS/EOS, renders and counts
the prompt, handles errors, and chooses context. The double models only the
subset of the upstream interface used by these artificial fixtures and is not
a replacement for the production chat formatter or a native integration test.
"""
from types import SimpleNamespace
from unittest.mock import patch

from jinja2 import StrictUndefined
from jinja2.sandbox import ImmutableSandboxedEnvironment
import Model_Loader


class FormatterFixture:
    def __init__(self, *, template, bos_token, eos_token, stop_token_ids):
        self.template = ImmutableSandboxedEnvironment(
            undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True
        ).from_string(template)
        self.bos_token = bos_token
        self.eos_token = eos_token
        self.stop_token_ids = stop_token_ids

    def __call__(self, *, messages, **kwargs):
        context = {
            "messages": messages, "bos_token": self.bos_token, "eos_token": self.eos_token,
            "add_generation_prompt": True, "tools": None, "tool_choice": None,
            "functions": None, "function_call": None,
        }
        context.update(kwargs)
        return SimpleNamespace(prompt=self.template.render(**context))

    def to_chat_handler(self):
        def handle(*, llama, messages, max_tokens, **kwargs):
            prompt = self(messages=messages, **kwargs).prompt
            tokens = llama.tokenize(prompt.encode("utf-8"), add_bos=False, special=True)
            return llama.create_completion(prompt=tokens, max_tokens=max_tokens)
        return handle


class FormatterFixtureMixin:
    def setUp(self):
        super().setUp()
        formatter = patch.object(Model_Loader, "_new_formatter", side_effect=FormatterFixture)
        self.formatter_factory = formatter.start()
        self.addCleanup(formatter.stop)

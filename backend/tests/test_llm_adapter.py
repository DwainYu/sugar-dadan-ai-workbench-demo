"""模型适配层：在 HTTP 传输边界模拟服务商的响应与故障，验证三种实现的行为一致。

这里的"假服务商"只替换网络传输；SDK 组装请求、解析响应、归类错误的代码都是真实执行的。
"""

import logging

import httpx2
import pytest

from app.config import MOCK_MODEL_NAME, Settings
from app.llm.anthropic_client import AnthropicClient
from app.llm.base import LLMRequest
from app.llm.errors import (
    LLMBadOutputError,
    LLMConfigError,
    LLMProviderError,
    LLMTimeoutError,
)
from app.llm.factory import create_llm_client
from app.llm.mock import MockLLMClient
from app.llm.openai_compatible_client import OpenAICompatibleClient
from app.llm.output import parse_json_object
from tests.support import (
    TEST_API_KEY,
    FakeProvider,
    anthropic_client,
    anthropic_error_response,
    anthropic_response,
    connection_refused,
    openai_client,
    openai_error_response,
    openai_response,
    timed_out,
)

REQUEST = LLMRequest(system="系统提示词", user="用户提示词", task="knowledge_answer")


class TestMock:
    def test_identifies_itself_as_mock_and_needs_no_key(self) -> None:
        client = MockLLMClient()
        assert client.provider == "mock"
        assert client.model == MOCK_MODEL_NAME
        assert client.is_mock is True

    def test_fault_timeout(self) -> None:
        with pytest.raises(LLMTimeoutError):
            MockLLMClient(fault="timeout").complete(REQUEST)

    def test_fault_provider_error(self) -> None:
        with pytest.raises(LLMProviderError) as caught:
            MockLLMClient(fault="provider_error").complete(REQUEST)
        assert caught.value.retryable is False

    def test_fault_malformed_output_is_rejected_by_the_parser(self) -> None:
        output = MockLLMClient(fault="malformed").complete(REQUEST)
        with pytest.raises(LLMBadOutputError):
            parse_json_object(output)


class TestOpenAICompatible:
    def test_sends_bearer_key_model_and_messages_and_returns_text(self) -> None:
        provider = FakeProvider(openai_response('{"answerable": true}'))

        text = openai_client(provider).complete(REQUEST)

        assert text == '{"answerable": true}'
        request = provider.requests[0]
        assert str(request.url) == "https://vendor.example.test/v1/chat/completions"
        assert request.headers["authorization"] == f"Bearer {TEST_API_KEY}"
        assert provider.last_body() == {
            "model": "vendor-model",
            "messages": [
                {"role": "system", "content": "系统提示词"},
                {"role": "user", "content": "用户提示词"},
            ],
        }

    @pytest.mark.parametrize(
        "base_url", ["https://vendor.example.test/v1", "https://vendor.example.test/v1/"]
    )
    def test_base_url_works_with_or_without_trailing_slash(self, base_url: str) -> None:
        provider = FakeProvider(openai_response("好"))
        client = OpenAICompatibleClient(
            api_key=TEST_API_KEY,
            model="vendor-model",
            base_url=base_url,
            timeout=5.0,
            transport=httpx2.MockTransport(provider),
        )

        client.complete(REQUEST)

        assert provider.requests[0].url.path == "/v1/chat/completions"

    def test_retries_once_after_a_transient_server_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        sleeps: list[float] = []
        monkeypatch.setattr("app.llm.retry.time.sleep", lambda seconds: sleeps.append(seconds))
        provider = FakeProvider(
            openai_error_response(503, "upstream unavailable"), openai_response("好")
        )

        assert openai_client(provider).complete(REQUEST) == "好"
        assert len(provider.requests) == 2
        assert sleeps, "重试之前应当等待片刻，而不是立刻再打一次"

    def test_configuration_errors_are_not_retried(self) -> None:
        provider = FakeProvider(openai_error_response(401, "invalid api key"))

        with pytest.raises(LLMProviderError) as caught:
            openai_client(provider).complete(REQUEST)

        assert caught.value.status_code == 401
        assert caught.value.retryable is False
        assert len(provider.requests) == 1

    def test_timeout_maps_to_llm_timeout_without_retry(self) -> None:
        provider = FakeProvider(timed_out())

        with pytest.raises(LLMTimeoutError):
            openai_client(provider).complete(REQUEST)

        assert len(provider.requests) == 1

    def test_connection_failure_maps_to_provider_error(self) -> None:
        with pytest.raises(LLMProviderError):
            openai_client(FakeProvider(connection_refused())).complete(REQUEST)

    def test_error_and_logs_never_contain_the_key(self, caplog: pytest.LogCaptureFixture) -> None:
        # 服务商把密钥回显在错误正文里：也不能进入异常信息或日志
        provider = FakeProvider(openai_error_response(401, f"invalid key {TEST_API_KEY}"))
        caplog.set_level(logging.WARNING, logger="app.llm")

        with pytest.raises(LLMProviderError) as caught:
            openai_client(provider).complete(REQUEST)

        assert TEST_API_KEY not in str(caught.value)
        assert TEST_API_KEY not in caplog.text


class TestAnthropic:
    def test_sends_key_version_model_and_messages_and_returns_text(self) -> None:
        provider = FakeProvider(anthropic_response('{"answerable": true}'))

        text = anthropic_client(provider).complete(REQUEST)

        assert text == '{"answerable": true}'
        request = provider.requests[0]
        assert request.url.path == "/v1/messages"
        assert request.headers["authorization"] == f"Bearer {TEST_API_KEY}"
        assert request.headers["anthropic-version"]
        body = provider.last_body()
        assert body["model"] == "claude-opus-5-5"
        assert body["system"] == "系统提示词"
        assert body["messages"] == [{"role": "user", "content": "用户提示词"}]

    def test_joins_text_blocks_in_order_and_skips_thinking(self) -> None:
        response = httpx2.Response(
            200,
            json={
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": "test-model",
                "content": [
                    {"type": "thinking", "thinking": "", "signature": ""},
                    {"type": "text", "text": "第一段"},
                    {"type": "text", "text": "第二段"},
                ],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )

        assert anthropic_client(FakeProvider(response)).complete(REQUEST) == "第一段\n第二段"

    def test_retries_once_after_rate_limit(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("app.llm.retry.time.sleep", lambda seconds: None)
        provider = FakeProvider(
            anthropic_error_response(429, "rate limited"), anthropic_response("好")
        )

        assert anthropic_client(provider).complete(REQUEST) == "好"
        assert len(provider.requests) == 2

    def test_refusal_maps_to_provider_error(self) -> None:
        provider = FakeProvider(anthropic_response("", stop_reason="refusal"))

        with pytest.raises(LLMProviderError):
            anthropic_client(provider).complete(REQUEST)

    def test_truncated_output_maps_to_bad_output(self) -> None:
        provider = FakeProvider(anthropic_response('{"answerable": tr', stop_reason="max_tokens"))

        with pytest.raises(LLMBadOutputError):
            anthropic_client(provider).complete(REQUEST)

    def test_timeout_maps_to_llm_timeout(self) -> None:
        with pytest.raises(LLMTimeoutError):
            anthropic_client(FakeProvider(timed_out())).complete(REQUEST)

    def test_error_never_contains_the_key(self) -> None:
        provider = FakeProvider(anthropic_error_response(400, f"bad key {TEST_API_KEY}"))

        with pytest.raises(LLMProviderError) as caught:
            anthropic_client(provider).complete(REQUEST)

        assert caught.value.status_code == 400
        assert TEST_API_KEY not in str(caught.value)


class TestOutputParsing:
    def test_accepts_plain_json(self) -> None:
        assert parse_json_object('{"a": 1, "b": [2, 3]}') == {"a": 1, "b": [2, 3]}

    def test_tolerates_code_fence_and_surrounding_prose(self) -> None:
        assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
        assert parse_json_object('好的，结果如下：\n{"a": 1}\n以上。') == {"a": 1}

    @pytest.mark.parametrize(
        "output",
        ["", "抱歉，我无法回答。", "[1, 2, 3]", '{"a": 1,}', '```\n{"a":\n```'],
    )
    def test_anything_that_is_not_a_json_object_is_bad_output(self, output: str) -> None:
        with pytest.raises(LLMBadOutputError):
            parse_json_object(output)


class TestFactory:
    def test_defaults_to_mock_without_any_configuration(self) -> None:
        client = create_llm_client(Settings(_env_file=None))
        assert isinstance(client, MockLLMClient)
        assert client.is_mock is True

    @pytest.mark.parametrize(
        ("provider", "missing"),
        [
            ("openai_compatible", ["LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL"]),
            ("anthropic", ["LLM_API_KEY", "LLM_MODEL"]),
        ],
    )
    def test_incomplete_real_model_config_fails_fast_and_names_the_missing_variables(
        self, provider: str, missing: list[str]
    ) -> None:
        with pytest.raises(LLMConfigError) as caught:
            create_llm_client(Settings(_env_file=None, llm_provider=provider))

        message = str(caught.value)
        assert provider in message
        for name in missing:
            assert name in message

    def test_builds_the_matching_client_when_fully_configured(self) -> None:
        built_openai = create_llm_client(
            Settings(
                _env_file=None,
                llm_provider="openai_compatible",
                llm_api_key="k",
                llm_model="m",
                llm_base_url="https://vendor.example.test/v1",
            )
        )
        built_anthropic = create_llm_client(
            Settings(_env_file=None, llm_provider="anthropic", llm_api_key="k", llm_model="m")
        )

        assert isinstance(built_openai, OpenAICompatibleClient)
        assert built_openai.model == "m"
        assert built_openai.base_url == "https://vendor.example.test/v1"
        assert isinstance(built_anthropic, AnthropicClient)
        assert built_anthropic.base_url == "https://api.anthropic.com"

    def test_never_borrows_coding_assistant_credentials(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """开发者机器上常有给编程助手准备的凭证和中转地址；应用运行时不能悄悄用上它们。"""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "coding-assistant-key")
        monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "coding-assistant-token")
        monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://relay.example.test")
        monkeypatch.setenv("OPENAI_API_KEY", "coding-assistant-key")
        monkeypatch.setenv("OPENAI_BASE_URL", "https://relay.example.test/v1")

        for provider in ("anthropic", "openai_compatible"):
            with pytest.raises(LLMConfigError):
                create_llm_client(Settings(_env_file=None, llm_provider=provider))

        client = create_llm_client(
            Settings(_env_file=None, llm_provider="anthropic", llm_api_key="app-key", llm_model="m")
        )
        assert isinstance(client, AnthropicClient)
        assert client.base_url == "https://api.anthropic.com"

    def test_passes_the_fault_injection_setting_to_mock(self) -> None:
        client = create_llm_client(Settings(_env_file=None, llm_mock_fault="timeout"))
        assert isinstance(client, MockLLMClient)
        with pytest.raises(LLMTimeoutError):
            client.complete(REQUEST)

    def test_warns_when_fault_injection_is_set_for_a_real_model(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.WARNING, logger="app.llm")
        create_llm_client(
            Settings(
                _env_file=None,
                llm_provider="anthropic",
                llm_api_key="k",
                llm_model="m",
                llm_mock_fault="timeout",
            )
        )

        assert "LLM_MOCK_FAULT" in caplog.text

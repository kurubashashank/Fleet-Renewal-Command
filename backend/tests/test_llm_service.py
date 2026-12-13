import json
import unittest
from unittest.mock import patch

from backend.app.core.exceptions import ProviderError
from backend.app.models.schemas import AIInterpretation
from backend.app.services import llm_service


def valid_response(**overrides):
    response = {
        "intent": "reservation_check",
        "focus_areas": ["followup", "next"],
        "explanation": "No delivered receipt is recorded, so the capacity request remains open.",
        "decision_summary": "The deterministic result has no confirmed reservation.",
        "recommended_next_action": "Request a capacity hold.",
        "recommended_action": "request_hold",
        "evidence_ids": ["source-1"],
    }
    response.update(overrides)
    return json.dumps(response)


class FakeProvider:
    model = "test-model"

    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error

    def is_configured(self):
        return True

    def generate_json(self, _system_prompt, _user_prompt):
        if self.error:
            raise self.error
        return self.response


class LLMServiceTests(unittest.TestCase):
    def invoke(self, grok_response=None, gemini_response=None, grok_error=None):
        grok = FakeProvider(
            valid_response() if grok_response is None else grok_response, grok_error
        )
        gemini = FakeProvider(
            valid_response() if gemini_response is None else gemini_response
        )
        llm_service.llm_service._cache.clear()
        with patch.object(llm_service.llm_service, "grok", grok), patch.object(
            llm_service.llm_service, "gemini", gemini
        ), patch.object(llm_service.llm_service, "max_retries", 0):
            return llm_service.interpret(
                question="Has the supplier reservation arrived?",
                snapshot_at="2026-12-14T16:12+05:30",
                verified_decision={
                    "agreement": {"source": "source-1", "riders": []},
                    "price": {"quote": "quote-1", "annual": 1000},
                    "approval": {"cleared": False},
                    "followup": {"receipt": None},
                    "next": {"action": "request_hold"},
                },
                allowed_evidence_ids=["source-1", "quote-1"],
                expected_action="request_hold",
            )

    def test_grok_success_skips_gemini(self):
        result = self.invoke()
        self.assertEqual(result.provider, "grok")

    def test_grok_timeout_falls_back_to_gemini(self):
        result = self.invoke(
            grok_error=ProviderError("grok", "timeout", "request timed out")
        )
        self.assertEqual(result.provider, "gemini_fallback")
        self.assertEqual(result.fallback_reason, "request timed out")

    def test_grok_api_error_falls_back_to_gemini(self):
        result = self.invoke(
            grok_error=ProviderError("grok", "api_error", "provider returned an error")
        )
        self.assertEqual(result.provider, "gemini_fallback")

    def test_empty_or_malformed_grok_output_falls_back(self):
        for invalid_response in ("", "{invalid json"):
            with self.subTest(response=invalid_response):
                result = self.invoke(grok_response=invalid_response)
                self.assertEqual(result.provider, "gemini_fallback")

    def test_invalid_action_falls_back_to_gemini(self):
        result = self.invoke(
            grok_response=valid_response(recommended_action="close"),
        )
        self.assertEqual(result.provider, "gemini_fallback")
        self.assertEqual(result.interpretation.recommended_action, "request_hold")

    def test_unverified_evidence_falls_back_to_gemini(self):
        result = self.invoke(
            grok_response=valid_response(evidence_ids=["invented-record"]),
        )
        self.assertEqual(result.provider, "gemini_fallback")
        self.assertEqual(result.interpretation.evidence_ids, ["source-1"])

    def test_both_fail_with_sanitized_reasons(self):
        grok = FakeProvider(error=ProviderError("grok", "timeout", "request timed out"))
        gemini = FakeProvider(error=ProviderError("gemini", "api_error", "provider failed"))
        llm_service.llm_service._cache.clear()
        with patch.object(llm_service.llm_service, "grok", grok), patch.object(
            llm_service.llm_service, "gemini", gemini
        ), patch.object(llm_service.llm_service, "max_retries", 0):
            with self.assertRaises(llm_service.ProvidersUnavailable) as context:
                llm_service.test_connection()
        self.assertEqual(context.exception.grok_reason, "request timed out")
        self.assertEqual(context.exception.gemini_reason, "provider failed")

    def test_interpretation_shape_is_validated(self):
        result = self.invoke()
        parsed = AIInterpretation.model_validate(result.interpretation.model_dump())
        self.assertEqual(parsed.recommended_action, "request_hold")
        self.assertEqual(parsed.evidence_ids, ["source-1"])

    def test_provider_status_never_contains_keys(self):
        status = json.dumps(llm_service.status()).casefold()
        self.assertNotIn("api_key", status)
        self.assertNotIn("gsk_", status)
        self.assertNotIn("AIza", status)


if __name__ == "__main__":
    unittest.main()

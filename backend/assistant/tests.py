from unittest.mock import MagicMock, patch

import httpx2 as httpx
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from openai import AuthenticationError, BadRequestError, RateLimitError
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import BusinessProfile
from .models import Conversation, Message


def make_openai_error(cls, status_code, code, err_type=None, message="err"):
    request = httpx.Request("POST", "https://api.openai.com/v1/test")
    response = httpx.Response(
        status_code,
        json={"error": {"message": message, "type": err_type or code, "code": code}},
        request=request,
    )
    return cls(message=message, response=response, body=response.json())


class AssistantAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="owner@example.com",
            email="owner@example.com",
            password="StrongPassword#2026",
        )
        BusinessProfile.objects.create(
            user=self.user,
            business_name="Kiran Traders",
            business_type="trading",
            state="Maharashtra",
            district="Pune",
            preferred_language="en",
        )
        self.other_user = User.objects.create_user(
            username="other@example.com",
            email="other@example.com",
            password="StrongPassword#2026",
        )
        self.client.force_authenticate(user=self.user)
        self.chat_url = "/api/assistant/chat/"
        self.transcribe_url = "/api/assistant/transcribe/"
        self.conversations_url = "/api/assistant/conversations/"

    def test_chat_requires_authentication(self):
        self.client.force_authenticate(user=None)
        response = self.client.post(
            self.chat_url,
            {"message": "Hello", "language": "en"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_chat_validation_errors(self):
        empty = self.client.post(
            self.chat_url, {"message": "   ", "language": "en"}, format="json"
        )
        self.assertEqual(empty.status_code, status.HTTP_400_BAD_REQUEST)

        bad_lang = self.client.post(
            self.chat_url, {"message": "Hi", "language": "fr"}, format="json"
        )
        self.assertEqual(bad_lang.status_code, status.HTTP_400_BAD_REQUEST)

        bad_source = self.client.post(
            self.chat_url,
            {"message": "Hi", "language": "en", "source": "fax"},
            format="json",
        )
        self.assertEqual(bad_source.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("assistant.views.generate_ai_response")
    def test_chat_persists_conversation_and_multiturn_history(self, mock_gen):
        mock_gen.side_effect = [
            "You may need Udyam Registration.",
            "For Udyam, keep your PAN and business details ready.",
        ]

        first = self.client.post(
            self.chat_url,
            {
                "message": "I want to start a food business",
                "language": "en",
                "source": "voice",
            },
            format="json",
        )
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(first.data["answer"], "You may need Udyam Registration.")
        conv_id = first.data["conversation_id"]
        self.assertEqual(first.data["user_message"]["source"], "voice")
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(Message.objects.count(), 2)

        second = self.client.post(
            self.chat_url,
            {
                "message": "What documents do I need?",
                "language": "en",
                "source": "text",
                "conversation_id": conv_id,
            },
            format="json",
        )
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertEqual(second.data["conversation_id"], conv_id)
        self.assertEqual(Message.objects.filter(conversation_id=conv_id).count(), 4)

        _, second_kwargs = mock_gen.call_args_list[1]
        self.assertEqual(len(second_kwargs["history"]), 2)
        self.assertEqual(second_kwargs["history"][0]["role"], "user")
        self.assertEqual(second_kwargs["history"][1]["role"], "assistant")

    @patch("assistant.views.generate_ai_response")
    def test_chat_failure_does_not_persist_orphan_messages(self, mock_gen):
        mock_gen.side_effect = make_openai_error(
            RateLimitError, 429, "insufficient_quota", "insufficient_quota"
        )
        response = self.client.post(
            self.chat_url,
            {"message": "Hello", "language": "en"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(response.data["code"], "insufficient_quota")
        self.assertEqual(Conversation.objects.count(), 0)
        self.assertEqual(Message.objects.count(), 0)

    def test_conversation_crud_and_ownership_isolation(self):
        created = self.client.post(
            self.conversations_url,
            {"title": "Food License Plan", "language": "hi"},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        conv_id = created.data["id"]

        listed = self.client.get(self.conversations_url)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(listed.data["count"], 1)
        self.assertEqual(listed.data["results"][0]["title"], "Food License Plan")

        renamed = self.client.patch(
            f"{self.conversations_url}{conv_id}/",
            {"title": "FSSAI & GST Plan", "language": "te"},
            format="json",
        )
        self.assertEqual(renamed.status_code, status.HTTP_200_OK)
        self.assertEqual(renamed.data["title"], "FSSAI & GST Plan")
        self.assertEqual(renamed.data["language"], "te")

        # Another user cannot read, chat into, rename, or delete it
        self.client.force_authenticate(user=self.other_user)
        self.assertEqual(
            self.client.get(f"{self.conversations_url}{conv_id}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.delete(f"{self.conversations_url}{conv_id}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.post(
                self.chat_url,
                {"message": "Sneaky", "language": "en", "conversation_id": conv_id},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Owner deletes successfully
        self.client.force_authenticate(user=self.user)
        deleted = self.client.delete(f"{self.conversations_url}{conv_id}/")
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Conversation.objects.count(), 0)

    @patch("assistant.views.generate_ai_response")
    def test_chat_distinguishes_rate_limit_exceeded(self, mock_gen):
        mock_gen.side_effect = make_openai_error(
            RateLimitError, 429, "rate_limit_exceeded", "requests"
        )
        response = self.client.post(
            self.chat_url,
            {"message": "Hello", "language": "en"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(response.data["code"], "rate_limit_exceeded")

    @patch("assistant.views.generate_ai_response")
    def test_chat_handles_auth_error(self, mock_gen):
        mock_gen.side_effect = make_openai_error(
            AuthenticationError, 401, "invalid_api_key", "invalid_request_error"
        )
        response = self.client.post(
            self.chat_url,
            {"message": "Hello", "language": "en"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(response.data["code"], "authentication_error")

    def test_transcribe_validation_errors(self):
        missing = self.client.post(
            self.transcribe_url, {"language": "en"}, format="multipart"
        )
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)

        empty_audio = SimpleUploadedFile("empty.webm", b"", content_type="audio/webm")
        empty_resp = self.client.post(
            self.transcribe_url,
            {"audio": empty_audio, "language": "en"},
            format="multipart",
        )
        self.assertEqual(empty_resp.status_code, status.HTTP_400_BAD_REQUEST)

        bad_ext = SimpleUploadedFile("note.txt", b"hello", content_type="text/plain")
        bad_resp = self.client.post(
            self.transcribe_url,
            {"audio": bad_ext, "language": "en"},
            format="multipart",
        )
        self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)

    @patch(
        "assistant.views.transcribe_audio_file",
        return_value="I want to register a bakery",
    )
    def test_transcribe_success(self, mock_transcribe):
        audio = SimpleUploadedFile(
            "voice.webm", b"\x1a\x45\xdf\xa3data", content_type="audio/webm"
        )
        response = self.client.post(
            self.transcribe_url,
            {"audio": audio, "language": "en"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["text"], "I want to register a bakery")
        mock_transcribe.assert_called_once()

    @patch("assistant.views.transcribe_audio_file")
    def test_transcribe_handles_bad_request(self, mock_transcribe):
        mock_transcribe.side_effect = make_openai_error(
            BadRequestError, 400, "invalid_file", "invalid_request_error"
        )
        audio = SimpleUploadedFile("voice.ogg", b"corrupt", content_type="audio/ogg")
        response = self.client.post(
            self.transcribe_url,
            {"audio": audio, "language": "te"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "invalid_file")

    @patch("assistant.services.resolve_ai_provider", return_value="openai")
    @patch("assistant.services.get_openai_client")
    def test_service_uses_responses_multiturn_and_transcribe_sdks(
        self, mock_client_factory, _mock_provider
    ):
        mock_client = MagicMock()
        mock_client.responses.create.return_value = MagicMock(output_text="Guidance text")
        mock_client.audio.transcriptions.create.return_value = MagicMock(text="Namaste")
        mock_client_factory.return_value = mock_client

        from assistant.services import generate_ai_response, transcribe_audio_file

        ans = generate_ai_response(
            "Next step?",
            "hi",
            "Business: Demo",
            history=[
                {"role": "user", "content": "Hi"},
                {"role": "assistant", "content": "Hello"},
            ],
        )
        self.assertEqual(ans, "Guidance text")
        _, resp_kwargs = mock_client.responses.create.call_args
        self.assertIsInstance(resp_kwargs["input"], list)
        self.assertEqual(len(resp_kwargs["input"]), 3)

        audio = SimpleUploadedFile("clip.ogg", b"ogg-bytes", content_type="audio/ogg")
        txt = transcribe_audio_file(audio, "hi")
        self.assertEqual(txt, "Namaste")
        _, trans_kwargs = mock_client.audio.transcriptions.create.call_args
        self.assertEqual(trans_kwargs["languages"], ["hi"])

    @patch("assistant.services.resolve_ai_provider", return_value="groq")
    @patch("assistant.services.get_openai_client")
    def test_service_uses_groq_chat_and_whisper_when_configured(
        self, mock_client_factory, _mock_provider
    ):
        mock_client = MagicMock()
        mock_choice = MagicMock()
        mock_choice.message.content = "Groq guidance"
        mock_client.chat.completions.create.return_value = MagicMock(choices=[mock_choice])
        mock_client.audio.transcriptions.create.return_value = MagicMock(text="Vanakkam")
        mock_client_factory.return_value = mock_client

        from assistant.services import generate_ai_response, transcribe_audio_file

        ans = generate_ai_response("Hello", "te", "Business: Demo")
        self.assertEqual(ans, "Groq guidance")
        _, chat_kwargs = mock_client.chat.completions.create.call_args
        self.assertEqual(chat_kwargs["messages"][0]["role"], "system")
        self.assertIn("వ్యావహారిక తెలుగు", chat_kwargs["messages"][0]["content"])
        self.assertIn("Tenglish", chat_kwargs["messages"][0]["content"])

        audio = SimpleUploadedFile("clip.webm", b"webm-bytes", content_type="audio/webm")
        txt = transcribe_audio_file(audio, "te")
        self.assertEqual(txt, "Vanakkam")
        _, trans_kwargs = mock_client.audio.transcriptions.create.call_args
        self.assertEqual(trans_kwargs["language"], "te")
        self.assertEqual(trans_kwargs["temperature"], 0.0)
        self.assertIn("Udyam", trans_kwargs["prompt"])
        self.assertIn("నమస్కారం", trans_kwargs["prompt"])

    @patch("assistant.views.generate_ai_response", return_value="దయచేసి వ్యక్తిగత వివరాలు చెప్పకండి.")
    def test_sensitive_data_warning_and_redaction_telugu(self, _mock_gen):
        resp = self.client.post(
            self.chat_url,
            {"message": "నా ఆధార్ నంబర్ 123456789012", "language": "te"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("safety_warning", resp.data)
        self.assertIn("ఆధార్", resp.data["safety_warning"])
        saved = Message.objects.filter(role="user").first()
        self.assertNotIn("123456789012", saved.content)

    def test_build_business_context_matches_telugu_keywords(self):
        from django.core.management import call_command
        from assistant.services import build_business_context

        call_command("seed_services", verbosity=0)
        call_command("seed_eligibility_rules", verbosity=0)

        ctx = build_business_context(self.user, "నాకు బేకరీ ఫుడ్ లైసెన్స్ మరియు జీఎస్టీ గురించి చెప్పండి")
        self.assertIn("https://www.fssai.gov.in/", ctx)
        self.assertIn("https://www.gst.gov.in/", ctx)

    @patch("assistant.services.resolve_ai_provider", return_value="groq")
    @patch("assistant.services.get_openai_client")
    def test_service_auto_detects_language_with_verbose_json(
        self, mock_client_factory, _mock_provider
    ):
        mock_client = MagicMock()
        mock_client.audio.transcriptions.create.return_value = MagicMock(
            text="నాకు బేకరీ లైసెన్స్ కావాలి",
            language="telugu",
        )
        mock_client_factory.return_value = mock_client

        from assistant.services import detect_language_from_text, transcribe_audio_file

        audio = SimpleUploadedFile("clip.webm", b"webm-bytes", content_type="audio/webm")
        result = transcribe_audio_file(audio, "auto", return_language=True)
        self.assertEqual(result["language"], "te")
        self.assertEqual(result["text"], "నాకు బేకరీ లైసెన్స్ కావాలి")
        _, trans_kwargs = mock_client.audio.transcriptions.create.call_args
        self.assertNotIn("language", trans_kwargs)
        self.assertEqual(trans_kwargs["response_format"], "verbose_json")

        self.assertEqual(detect_language_from_text("naaku bakery pettali em kavali"), "te")
        self.assertEqual(detect_language_from_text("mujhe bakery license chahiye"), "hi")
        self.assertEqual(detect_language_from_text("How do I apply for Udyam?"), "en")

    @patch("assistant.views.generate_ai_response")
    def test_chat_auto_language_mirrors_reply_language(self, mock_gen):
        mock_gen.return_value = "నమస్కారం అండీ! మీ బేకరీకి FSSAI రిజిస్ట్రేషన్ అవసరం."
        resp = self.client.post(
            self.chat_url,
            {"message": "naaku bakery pettali", "language": "auto", "source": "text"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["language"], "te")
        saved = Message.objects.filter(role="assistant").first()
        self.assertEqual(saved.language, "te")

    @patch(
        "assistant.views.synthesize_speech_audio",
        return_value=(b"\xff\xfb\x90\x00fake-mp3", "te", "te-IN-ShrutiNeural"),
    )
    def test_speak_returns_neural_mp3(self, mock_synth):
        resp = self.client.post(
            "/api/assistant/speak/",
            {"text": "నమస్కారం అండీ! మీకు ఎలా సహాయం చేయగలను?", "language": "auto"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp["Content-Type"], "audio/mpeg")
        self.assertEqual(resp["X-TTS-Language"], "te")
        self.assertEqual(resp["X-TTS-Voice"], "te-IN-ShrutiNeural")
        self.assertEqual(resp.content, b"\xff\xfb\x90\x00fake-mp3")
        mock_synth.assert_called_once()

    @patch(
        "assistant.views.synthesize_speech_audio",
        side_effect=RuntimeError("TTS network error"),
    )
    def test_speak_handles_unavailable_tts(self, _mock_synth):
        resp = self.client.post(
            "/api/assistant/speak/",
            {"text": "Hello", "language": "en"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(resp.data["code"], "tts_unavailable")

    def test_clean_text_and_tts_voice_resolution(self):
        from assistant.services import (
            clean_text_for_display,
            prepare_text_for_speech,
            resolve_tts_voice,
        )

        raw = "**కొన్ని సమాచారం ఇంకా తెలియాలి**:\n- https://www.fssai.gov.in/"
        cleaned = clean_text_for_display(raw)
        self.assertNotIn("**", cleaned)
        spoken = prepare_text_for_speech(raw)
        self.assertNotIn("https://", spoken)
        self.assertIn("fssai.gov.in", spoken)

        self.assertEqual(resolve_tts_voice("నమస్కారం అండీ")[1], "te-IN-ShrutiNeural")
        self.assertEqual(resolve_tts_voice("नमस्ते जी")[1], "hi-IN-SwaraNeural")
        self.assertEqual(resolve_tts_voice("Hello there")[1], "en-IN-NeerjaNeural")

    @patch("assistant.views.generate_ai_response", return_value="Please keep sensitive data private.")
    def test_sensitive_data_warning_and_redaction(self, _mock_gen):
        resp = self.client.post(
            self.chat_url,
            {"message": "My Aadhaar is 1234 5678 9012", "language": "en"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("safety_warning", resp.data)
        saved = Message.objects.filter(role="user").first()
        self.assertNotIn("1234 5678 9012", saved.content)

    def test_build_business_context_includes_missing_info(self):
        from django.core.management import call_command
        from assistant.services import build_business_context

        call_command("seed_services", verbosity=0)
        call_command("seed_eligibility_rules", verbosity=0)

        ctx = build_business_context(self.user, "How do I apply for Udyam and GST?")
        self.assertIn("Kiran Traders", ctx)
        self.assertIn("Missing profile information:", ctx)
        self.assertIn("Preliminary services to consider:", ctx)
        self.assertIn("Deterministic Rule-Based Eligibility Assessment:", ctx)
        self.assertIn("Verified Government Service Knowledge Base:", ctx)
        self.assertIn("https://udyamregistration.gov.in/", ctx)
        self.assertIn("https://www.gst.gov.in/", ctx)

    def test_off_topic_redirect_and_context_aware_business_classification(self):
        # Pure trivia must be redirected without calling Groq/OpenAI
        trivia = self.client.post(
            self.chat_url,
            {"message": "What is the capital of France?", "language": "en"},
            format="json",
        )
        self.assertEqual(trivia.status_code, status.HTTP_200_OK)
        self.assertFalse(trivia.data["advisor_meta"]["is_business_related"])
        self.assertEqual(trivia.data["advisor_meta"]["category"], "off_topic")
        self.assertIn("Vyapaar Sahayak", trivia.data["answer"])

        # General tech question without business context -> off_topic
        from assistant.advisor.intent_classifier import classify_business_intent

        non_biz = classify_business_intent("What is Python?")
        self.assertFalse(non_biz["is_business_related"])

        # Business-automation question mentioning Python -> ALLOWED!
        biz_py = classify_business_intent(
            "Can I use Python to automate my business accounting?"
        )
        self.assertTrue(biz_py["is_business_related"])
        self.assertEqual(biz_py["category"], "finance_management")

        # Short follow-up in active conversation -> ALLOWED!
        followup = classify_business_intent(
            "paper bags",
            history=[
                {"role": "user", "content": "I want to start a manufacturing business"},
                {"role": "assistant", "content": "What products will you manufacture?"},
            ],
        )
        self.assertTrue(followup["is_business_related"])

        # Strict business-only rejection for general non-business questions (even without explicit trivia keywords)
        self.assertFalse(classify_business_intent("Explain quantum physics")["is_business_related"])
        self.assertFalse(classify_business_intent("What is the weather in Hyderabad?", history=[{"role": "user", "content": "Hi"}])["is_business_related"])

    def test_action_plan_generate_update_and_isolation(self):
        from django.core.management import call_command

        call_command("seed_services", verbosity=0)
        call_command("seed_eligibility_rules", verbosity=0)

        created = self.client.post(
            "/api/assistant/action-plans/",
            {"business_goal": "Expand wholesale trading in Pune"},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        plan_id = created.data["id"]
        self.assertGreater(len(created.data["steps"]), 0)

        # Toggle first step completed
        steps = created.data["steps"]
        steps[0]["completed"] = True
        patched = self.client.patch(
            f"/api/assistant/action-plans/{plan_id}/",
            {"steps": steps},
            format="json",
        )
        self.assertEqual(patched.status_code, status.HTTP_200_OK)
        self.assertEqual(patched.data["progress"]["completed_count"], 1)

        # Cross-user isolation
        self.client.force_authenticate(user=self.other_user)
        self.assertEqual(
            self.client.get(f"/api/assistant/action-plans/{plan_id}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_web_search_decision_and_official_prioritization(self):
        from assistant.advisor.web_search import (
            process_search_results,
            should_search_web,
        )

        # Definitional question should NOT trigger web search
        self.assertFalse(should_search_web("What is MSME registration?"))
        # Current/recent questions MUST trigger web search
        self.assertTrue(should_search_web("What are the latest MSME schemes available in 2026?"))
        self.assertTrue(should_search_web("Has GST registration eligibility changed recently?"))

        raw = [
            {
                "title": "Blog summary",
                "url": "https://exampleblog.com/msme-2026",
                "snippet": "Some blog post about MSME.",
                "published_date": "2026-01-10",
            },
            {
                "title": "Ministry of MSME Official Schemes",
                "url": "https://msme.gov.in/schemes",
                "snippet": "Official MSME schemes and guidelines.",
                "published_date": "2026-03-01",
            },
            {
                "title": "Duplicate Blog",
                "url": "https://exampleblog.com/msme-2026/",
                "snippet": "Duplicate URL should be removed.",
            },
            {
                "title": "Empty snippet item",
                "url": "https://ignored.example.com",
                "snippet": "",
            },
        ]
        processed = process_search_results(raw, max_results=5)
        self.assertEqual(len(processed), 2)
        self.assertTrue(processed[0]["is_official"])
        self.assertEqual(processed[0]["url"], "https://msme.gov.in/schemes")

    @patch("assistant.views.generate_ai_response", return_value="Here are the latest MSME updates.")
    @patch("assistant.views.perform_web_search")
    def test_chat_uses_web_search_and_persists_sources(self, mock_search, _mock_gen):
        mock_search.return_value = {
            "used": True,
            "provider": "tavily",
            "query": "latest MSME schemes 2026 India",
            "results": [
                {
                    "title": "Ministry of MSME — Official Notice",
                    "url": "https://msme.gov.in/notice-2026",
                    "domain": "msme.gov.in",
                    "snippet": "Updated credit support guidelines for micro enterprises.",
                    "published_date": "2026-04-01",
                    "is_official": True,
                }
            ],
            "error": None,
        }

        resp = self.client.post(
            self.chat_url,
            {
                "message": "What are the latest MSME schemes available in 2026?",
                "language": "en",
                "source": "voice",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp.data["web_search_used"])
        self.assertEqual(len(resp.data["sources"]), 1)
        self.assertEqual(resp.data["sources"][0]["url"], "https://msme.gov.in/notice-2026")

        # Reload conversation and confirm sources persisted on assistant message
        conv_id = resp.data["conversation_id"]
        conv = self.client.get(f"{self.conversations_url}{conv_id}/")
        self.assertEqual(conv.status_code, status.HTTP_200_OK)
        asst_msg = conv.data["messages"][1]
        self.assertTrue(asst_msg["web_search_used"])
        self.assertEqual(len(asst_msg["sources"]), 1)

    @patch("assistant.views.generate_ai_response", return_value="General guidance while search is offline.")
    @patch("assistant.views.perform_web_search")
    def test_chat_still_succeeds_when_web_search_unavailable(self, mock_search, _mock_gen):
        mock_search.return_value = {
            "used": False,
            "provider": "tavily",
            "query": "GST changes",
            "results": [],
            "error": "provider_error",
        }
        resp = self.client.post(
            self.chat_url,
            {"message": "Has GST registration eligibility changed recently?", "language": "en"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertFalse(resp.data["web_search_used"])
        self.assertTrue(any("gst.gov.in" in s["url"] for s in resp.data["sources"]))
        self.assertEqual(resp.data["answer"], "General guidance while search is offline.")

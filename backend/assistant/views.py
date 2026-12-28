import logging
import os

from django.db import transaction
from django.db.models import Count
from django.http import HttpResponse
from django.utils import timezone
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    RateLimitError,
)
from rest_framework import generics, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .advisor.action_planner import build_personalized_action_plan
from .advisor.intent_classifier import (
    classify_business_intent,
    get_off_topic_redirect,
)
from .advisor.web_search import perform_web_search, should_search_web
from .models import ActionPlan, Conversation, Message
from .serializers import (
    ActionPlanSerializer,
    ConversationDetailSerializer,
    ConversationListSerializer,
    MessageSerializer,
)
from .services import (
    ALLOWED_AUDIO_EXTENSIONS,
    MAX_HISTORY_MESSAGES,
    SUPPORTED_LANGUAGES,
    build_business_context,
    clean_text_for_display,
    detect_language_from_text,
    detect_sensitive_data,
    extract_openai_error_info,
    generate_ai_response,
    make_conversation_title,
    normalize_language_code,
    synthesize_speech_audio,
    transcribe_audio_file,
)

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 25 * 1024 * 1024
MAX_MESSAGE_LENGTH = 4000


def handle_openai_exception(error, operation_name):
    """Map OpenAI SDK exceptions to safe, diagnostic HTTP responses."""
    if isinstance(error, ValueError):
        logger.error("OpenAI configuration error during %s: %s", operation_name, error)
        return Response(
            {
                "error": "AI service is not configured correctly. Please contact the administrator.",
                "code": "configuration_error",
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if isinstance(error, AuthenticationError):
        info = extract_openai_error_info(error)
        logger.error(
            "OpenAI auth error during %s | status=%s | code=%s | type=%s",
            operation_name,
            info["status_code"],
            info["code"],
            info["type"],
        )
        return Response(
            {
                "error": "AI service authentication failed. Please verify the OpenAI API key.",
                "code": "authentication_error",
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if isinstance(error, RateLimitError):
        info = extract_openai_error_info(error)
        logger.error(
            "OpenAI 429 during %s | status=%s | code=%s | type=%s | message=%s",
            operation_name,
            info["status_code"],
            info["code"],
            info["type"],
            str(error),
        )

        is_quota = (
            info["code"] == "insufficient_quota"
            or info["type"] == "insufficient_quota"
        )
        if is_quota:
            return Response(
                {
                    "error": (
                        "OpenAI API quota exhausted (billing/credits required). "
                        "Please check your API billing balance on platform.openai.com."
                    ),
                    "code": "insufficient_quota",
                    "type": info["type"] or "insufficient_quota",
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        return Response(
            {
                "error": "OpenAI rate limit reached. Please wait a moment and try again.",
                "code": info["code"] or "rate_limit_exceeded",
                "type": info["type"],
            },
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    if isinstance(error, BadRequestError):
        info = extract_openai_error_info(error)
        logger.warning(
            "OpenAI bad request during %s | status=%s | code=%s | type=%s | message=%s",
            operation_name,
            info["status_code"],
            info["code"],
            info["type"],
            str(error),
        )
        message = (
            "The audio format or recording could not be processed. Please try again."
            if operation_name == "transcription"
            else "The AI request could not be processed. Please rephrase and try again."
        )
        return Response(
            {
                "error": message,
                "code": info["code"] or "bad_request",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if isinstance(error, APITimeoutError):
        logger.warning("OpenAI timeout during %s.", operation_name)
        return Response(
            {
                "error": "The AI service timed out. Please try again.",
                "code": "timeout",
            },
            status=status.HTTP_504_GATEWAY_TIMEOUT,
        )

    if isinstance(error, APIConnectionError):
        logger.exception("OpenAI connection error during %s.", operation_name)
        return Response(
            {
                "error": "Unable to connect to the AI service. Please try again later.",
                "code": "connection_error",
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if isinstance(error, APIStatusError):
        info = extract_openai_error_info(error)
        logger.exception(
            "OpenAI API error during %s | status=%s | code=%s | type=%s",
            operation_name,
            info["status_code"],
            info["code"],
            info["type"],
        )
        message = (
            "OpenAI could not transcribe this recording."
            if operation_name == "transcription"
            else "The AI service returned an error. Please try again."
        )
        return Response(
            {
                "error": message,
                "code": info["code"] or "api_status_error",
            },
            status=status.HTTP_502_BAD_GATEWAY,
        )

    logger.exception("Unexpected error during %s.", operation_name)
    return Response(
        {
            "error": (
                "Something went wrong during transcription."
                if operation_name == "transcription"
                else "Something went wrong. Please try again."
            ),
            "code": "internal_error",
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


class ConversationListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ConversationListSerializer

    def get_queryset(self):
        return (
            Conversation.objects.filter(user=self.request.user)
            .annotate(message_count=Count("messages"))
            .order_by("-updated_at", "-id")
        )

    def perform_create(self, serializer):
        language = self.request.data.get("language", "en")
        if language not in SUPPORTED_LANGUAGES:
            language = "en"
        title = (self.request.data.get("title") or "New Conversation").strip()[:200]
        serializer.save(user=self.request.user, language=language, title=title or "New Conversation")


class ConversationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _get_conversation(self, user, pk):
        try:
            return Conversation.objects.prefetch_related("messages").get(
                pk=pk,
                user=user,
            )
        except Conversation.DoesNotExist:
            return None

    def get(self, request, pk):
        conversation = self._get_conversation(request.user, pk)
        if conversation is None:
            return Response(
                {"error": "Conversation not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ConversationDetailSerializer(conversation).data)

    def patch(self, request, pk):
        conversation = self._get_conversation(request.user, pk)
        if conversation is None:
            return Response(
                {"error": "Conversation not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        updated_fields = ["updated_at"]
        if "title" in request.data:
            new_title = str(request.data.get("title", "")).strip()
            if not new_title:
                return Response(
                    {"error": "Title cannot be empty."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            conversation.title = new_title[:200]
            updated_fields.append("title")

        if "language" in request.data:
            new_lang = request.data.get("language")
            if new_lang not in SUPPORTED_LANGUAGES:
                return Response(
                    {"error": "Unsupported language."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            conversation.language = new_lang
            updated_fields.append("language")

        conversation.save(update_fields=updated_fields)
        return Response(ConversationDetailSerializer(conversation).data)

    def delete(self, request, pk):
        conversation = self._get_conversation(request.user, pk)
        if conversation is None:
            return Response(
                {"error": "Conversation not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        conversation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChatView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "assistant"

    def post(self, request):
        message = request.data.get("message", "")
        raw_language = request.data.get("language", "auto")
        hinted_language = normalize_language_code(request.data.get("detected_language"))
        source = request.data.get("source", "text")
        conversation_id = request.data.get("conversation_id")

        if not isinstance(message, str) or not message.strip():
            return Response(
                {"error": "Please enter a message."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cleaned_message = message.strip()
        if len(cleaned_message) > MAX_MESSAGE_LENGTH:
            return Response(
                {"error": f"Message cannot exceed {MAX_MESSAGE_LENGTH} characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        normalized_language = (raw_language or "auto").strip().lower() if isinstance(raw_language, str) else ""
        if normalized_language != "auto" and normalized_language not in SUPPORTED_LANGUAGES:
            return Response(
                {"error": "Unsupported language."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if source not in {"text", "voice"}:
            return Response(
                {"error": "Invalid message source."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if normalized_language == "auto":
            text_detected = detect_language_from_text(cleaned_message, fallback="")
            ai_language = text_detected or hinted_language or "auto"
            warning_language = text_detected or hinted_language or "en"
        else:
            ai_language = normalized_language
            warning_language = normalized_language

        existing_conversation = None
        history = []

        if conversation_id is not None and conversation_id != "":
            try:
                existing_conversation = Conversation.objects.get(
                    pk=conversation_id,
                    user=request.user,
                )
            except (Conversation.DoesNotExist, ValueError, TypeError):
                return Response(
                    {"error": "Conversation not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            recent_messages = list(
                existing_conversation.messages.order_by("-created_at", "-id")[
                    :MAX_HISTORY_MESSAGES
                ]
            )
            recent_messages.reverse()
            history = [
                {"role": m.role, "content": m.content}
                for m in recent_messages
            ]

        intent_result = classify_business_intent(cleaned_message, history=history)
        safety_warning = detect_sensitive_data(cleaned_message, language=warning_language)
        web_search_data = {"used": False, "provider": "", "query": "", "results": [], "error": None}
        search_attempted = False

        try:
            if not intent_result["is_business_related"]:
                redirect_lang = (
                    warning_language
                    if warning_language in SUPPORTED_LANGUAGES
                    else "en"
                )
                answer = get_off_topic_redirect(redirect_lang)
            else:
                if should_search_web(cleaned_message, intent_result=intent_result):
                    search_attempted = True
                    profile = getattr(request.user, "business_profile", None)
                    web_search_data = perform_web_search(cleaned_message, profile=profile)

                business_context = build_business_context(
                    request.user,
                    cleaned_message,
                    intent_result=intent_result,
                    web_search_data=web_search_data if search_attempted else None,
                )
                answer = generate_ai_response(
                    message=cleaned_message,
                    language=ai_language,
                    business_context=business_context,
                    history=history,
                )

            if not answer:
                return Response(
                    {"error": "AI returned an empty response.", "code": "empty_response"},
                    status=status.HTTP_502_BAD_GATEWAY,
                )

            answer = clean_text_for_display(answer)

            resolved_language = (
                detect_language_from_text(
                    answer,
                    fallback=ai_language if ai_language in SUPPORTED_LANGUAGES else (hinted_language or "en"),
                )
                if normalized_language == "auto"
                else normalized_language
            )

            # Avoid storing raw Aadhaar/OTP digits if user accidentally pasted them
            stored_user_text = (
                "[Sensitive information redacted — do not share Aadhaar/OTP in chat]"
                if safety_warning
                else cleaned_message
            )

            with transaction.atomic():
                if existing_conversation is None:
                    conversation = Conversation.objects.create(
                        user=request.user,
                        title=make_conversation_title(stored_user_text),
                        language=resolved_language,
                    )
                else:
                    conversation = existing_conversation
                    if conversation.title == "New Conversation":
                        conversation.title = make_conversation_title(stored_user_text)
                    conversation.language = resolved_language
                    conversation.updated_at = timezone.now()
                    conversation.save(update_fields=["title", "language", "updated_at"])

                sources_payload = [
                    {
                        "title": s["title"],
                        "url": s["url"],
                        "snippet": s["snippet"],
                        "published_date": s.get("published_date", ""),
                        "is_official": bool(s.get("is_official")),
                        "domain": s.get("domain", ""),
                    }
                    for s in web_search_data.get("results", [])
                ]

                if not sources_payload and intent_result.get("is_business_related"):
                    category = intent_result.get("category", "")
                    if category in {
                        "registrations_licenses",
                        "business_startup",
                        "government_schemes",
                        "taxation_compliance",
                    } or any(
                        kw in cleaned_message.lower()
                        for kw in (
                            "register", "registration", "license", "licence",
                            "permission", "approval", "portal", "link", "noc",
                            "udyam", "gst", "fssai", "shop", "trade", "scheme",
                        )
                    ):
                        from .advisor.context_manager import get_relevant_official_links

                        profile = getattr(request.user, "business_profile", None)
                        sources_payload = get_relevant_official_links(
                            cleaned_message,
                            profile=profile,
                            intent_result=intent_result,
                        )

                user_msg = Message.objects.create(
                    conversation=conversation,
                    role="user",
                    content=stored_user_text,
                    source=source,
                    language=resolved_language,
                )
                assistant_msg = Message.objects.create(
                    conversation=conversation,
                    role="assistant",
                    content=answer,
                    source=source,
                    language=resolved_language,
                    sources=sources_payload,
                    web_search_used=bool(web_search_data.get("used")),
                )

            response_payload = {
                "conversation_id": conversation.id,
                "conversation_title": conversation.title,
                "message": stored_user_text,
                "answer": answer,
                "language": resolved_language,
                "sources": sources_payload,
                "web_search_used": bool(web_search_data.get("used")),
                "user_message": MessageSerializer(user_msg).data,
                "assistant_message": MessageSerializer(assistant_msg).data,
                "advisor_meta": {
                    "is_business_related": intent_result["is_business_related"],
                    "intent": intent_result["intent"],
                    "category": intent_result["category"],
                    "suggested_actions": intent_result["suggested_actions"],
                    "web_search_attempted": search_attempted,
                    "web_search_used": bool(web_search_data.get("used")),
                    "web_search_error": web_search_data.get("error"),
                },
            }
            if safety_warning:
                response_payload["safety_warning"] = safety_warning

            return Response(response_payload, status=status.HTTP_200_OK)
        except Exception as error:
            return handle_openai_exception(error, "chat")


class TranscribeAudioView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "assistant"

    def post(self, request):
        audio_file = request.FILES.get("audio")
        raw_language = request.data.get("language", "auto")
        language = (raw_language or "auto").strip().lower() if isinstance(raw_language, str) else ""

        if not audio_file:
            return Response(
                {"error": "No audio recording was received."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if language != "auto" and language not in SUPPORTED_LANGUAGES:
            return Response(
                {"error": "Unsupported language."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if audio_file.size == 0:
            return Response(
                {"error": "The audio recording is empty."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if audio_file.size > MAX_AUDIO_BYTES:
            return Response(
                {"error": "Audio must be smaller than 25 MB."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        ext = os.path.splitext(audio_file.name or "")[1].lower()
        if ext not in ALLOWED_AUDIO_EXTENSIONS:
            return Response(
                {"error": "Unsupported audio file format."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = transcribe_audio_file(
                audio_file=audio_file,
                language=language,
                return_language=True,
            )

            if isinstance(result, dict):
                transcript = result.get("text", "")
                detected_language = result.get("language") or (
                    language if language in SUPPORTED_LANGUAGES else "en"
                )
            else:
                transcript = str(result or "")
                detected_language = (
                    detect_language_from_text(transcript, fallback="en")
                    if language == "auto"
                    else language
                )

            return Response(
                {
                    "text": transcript,
                    "language": detected_language,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as error:
            return handle_openai_exception(error, "transcription")


class SpeakView(APIView):
    """Synthesize natural human-like MP3 speech using neural voices (edge-tts)."""

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def post(self, request):
        text = request.data.get("text", "")
        raw_language = request.data.get("language", "auto")

        if not isinstance(text, str) or not text.strip():
            return Response(
                {"error": "Please provide text to speak."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cleaned_text = text.strip()[:MAX_MESSAGE_LENGTH]
        language = (
            (raw_language or "auto").strip().lower()
            if isinstance(raw_language, str)
            else "auto"
        )
        if language != "auto" and language not in SUPPORTED_LANGUAGES:
            language = "auto"

        try:
            audio_bytes, resolved_lang, voice_name = synthesize_speech_audio(
                cleaned_text,
                language=language,
            )
            response = HttpResponse(audio_bytes, content_type="audio/mpeg")
            response["Cache-Control"] = "no-store"
            response["X-TTS-Language"] = resolved_lang
            response["X-TTS-Voice"] = voice_name
            return response
        except ValueError as err:
            return Response(
                {"error": str(err), "code": "invalid_text"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Neural TTS synthesis failed.")
            return Response(
                {
                    "error": "Neural voice synthesis is temporarily unavailable.",
                    "code": "tts_unavailable",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )


class ActionPlanListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        plans = ActionPlan.objects.filter(user=request.user)
        return Response(ActionPlanSerializer(plans, many=True).data)

    def post(self, request):
        goal = str(request.data.get("business_goal") or "").strip()
        plan_data = build_personalized_action_plan(request.user, business_goal=goal)
        plan = ActionPlan.objects.create(user=request.user, **plan_data)
        return Response(
            ActionPlanSerializer(plan).data,
            status=status.HTTP_201_CREATED,
        )


class ActionPlanDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _get(self, user, pk):
        return ActionPlan.objects.filter(pk=pk, user=user).first()

    def get(self, request, pk):
        plan = self._get(request.user, pk)
        if plan is None:
            return Response(
                {"error": "Action plan not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ActionPlanSerializer(plan).data)

    def patch(self, request, pk):
        plan = self._get(request.user, pk)
        if plan is None:
            return Response(
                {"error": "Action plan not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = ActionPlanSerializer(plan, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        plan = self._get(request.user, pk)
        if plan is None:
            return Response(
                {"error": "Action plan not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        plan.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

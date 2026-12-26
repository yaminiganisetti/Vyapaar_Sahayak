from django.urls import path

from .views import (
    ActionPlanDetailView,
    ActionPlanListCreateView,
    ChatView,
    ConversationDetailView,
    ConversationListCreateView,
    SpeakView,
    TranscribeAudioView,
)

urlpatterns = [
    path("chat/", ChatView.as_view(), name="ai_chat"),
    path("transcribe/", TranscribeAudioView.as_view(), name="transcribe_audio"),
    path("speak/", SpeakView.as_view(), name="speak_audio"),
    path(
        "conversations/",
        ConversationListCreateView.as_view(),
        name="conversation_list_create",
    ),
    path(
        "conversations/<int:pk>/",
        ConversationDetailView.as_view(),
        name="conversation_detail",
    ),
    path(
        "action-plans/",
        ActionPlanListCreateView.as_view(),
        name="action_plan_list_create",
    ),
    path(
        "action-plans/<int:pk>/",
        ActionPlanDetailView.as_view(),
        name="action_plan_detail",
    ),
]

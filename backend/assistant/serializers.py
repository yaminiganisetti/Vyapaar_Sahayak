from rest_framework import serializers

from .models import ActionPlan, Conversation, Message


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = [
            "id",
            "role",
            "content",
            "source",
            "language",
            "sources",
            "web_search_used",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class ConversationListSerializer(serializers.ModelSerializer):
    message_count = serializers.IntegerField(read_only=True)
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = [
            "id",
            "title",
            "language",
            "message_count",
            "last_message",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_last_message(self, obj):
        latest = obj.messages.order_by("-created_at", "-id").first()
        if not latest:
            return None
        return {
            "role": latest.role,
            "content": latest.content[:140],
            "source": latest.source,
            "created_at": latest.created_at,
        }


class ConversationDetailSerializer(serializers.ModelSerializer):
    messages = MessageSerializer(many=True, read_only=True)

    class Meta:
        model = Conversation
        fields = [
            "id",
            "title",
            "language",
            "messages",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class ActionPlanSerializer(serializers.ModelSerializer):
    progress = serializers.SerializerMethodField()

    class Meta:
        model = ActionPlan
        fields = [
            "id",
            "title",
            "business_goal",
            "setup_considerations",
            "recommended_services",
            "missing_eligibility_info",
            "steps",
            "notes",
            "progress",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "setup_considerations",
            "recommended_services",
            "missing_eligibility_info",
            "progress",
            "created_at",
            "updated_at",
        ]

    def get_progress(self, obj):
        steps = obj.steps if isinstance(obj.steps, list) else []
        total = len(steps)
        completed = sum(1 for s in steps if isinstance(s, dict) and s.get("completed"))
        pct = round((completed / total) * 100) if total else 0
        return {
            "completed_count": completed,
            "total_count": total,
            "percentage": pct,
        }

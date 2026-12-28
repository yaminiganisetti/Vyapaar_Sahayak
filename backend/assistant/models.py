from django.contrib.auth.models import User
from django.db import models


class Conversation(models.Model):
    LANGUAGE_CHOICES = [
        ("en", "English"),
        ("hi", "Hindi"),
        ("te", "Telugu"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="conversations",
    )
    title = models.CharField(max_length=200, default="New Conversation")
    language = models.CharField(
        max_length=5,
        choices=LANGUAGE_CHOICES,
        default="en",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        indexes = [
            models.Index(fields=["user", "-updated_at"]),
        ]

    def __str__(self):
        return f"{self.title} ({self.user.username})"


class Message(models.Model):
    ROLE_CHOICES = [
        ("user", "User"),
        ("assistant", "Assistant"),
    ]

    SOURCE_CHOICES = [
        ("voice", "Voice"),
        ("text", "Text"),
    ]

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(max_length=15, choices=ROLE_CHOICES)
    content = models.TextField()
    source = models.CharField(
        max_length=10,
        choices=SOURCE_CHOICES,
        default="text",
    )
    language = models.CharField(
        max_length=5,
        choices=Conversation.LANGUAGE_CHOICES,
        default="en",
    )
    sources = models.JSONField(default=list, blank=True)
    web_search_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["conversation", "created_at"]),
        ]

    def __str__(self):
        return f"[{self.role}] {self.content[:40]}"


class ActionPlan(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="action_plans",
    )
    title = models.CharField(max_length=200)
    business_goal = models.CharField(max_length=300, blank=True, default="")
    setup_considerations = models.JSONField(default=list, blank=True)
    recommended_services = models.JSONField(default=list, blank=True)
    missing_eligibility_info = models.JSONField(default=list, blank=True)
    steps = models.JSONField(default=list, blank=True)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]

    def __str__(self):
        return f"{self.title} ({self.user.username})"

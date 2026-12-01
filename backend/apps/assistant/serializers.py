from rest_framework import serializers

from .tools import QUICK_INTENTS


class AssistantStateSerializer(serializers.Serializer):
    configured = serializers.BooleanField()
    intents = serializers.ListField(child=serializers.ChoiceField(choices=QUICK_INTENTS))


class QuickRequestSerializer(serializers.Serializer):
    intent = serializers.ChoiceField(choices=QUICK_INTENTS)
    query = serializers.CharField(required=False, allow_blank=True, max_length=100)


class QuickResponseSerializer(serializers.Serializer):
    intent = serializers.CharField()
    data = serializers.JSONField()


class CustomerLookupSerializer(serializers.Serializer):
    query = serializers.CharField(min_length=2, max_length=100)


class AskTurnSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=("user", "assistant"))
    content = serializers.CharField(max_length=4000, trim_whitespace=True)


class AskSerializer(serializers.Serializer):
    question = serializers.CharField(min_length=2, max_length=500, trim_whitespace=True)
    # Earlier questions and answers of this chat, oldest first, so follow-ups ("and his phone?") work.
    history = AskTurnSerializer(many=True, required=False, max_length=6)


class AskResponseSerializer(serializers.Serializer):
    answer = serializers.CharField()


class OrderDraftRequestSerializer(serializers.Serializer):
    text = serializers.CharField(min_length=3, max_length=500, trim_whitespace=True)


class OrderDraftStateSerializer(serializers.Serializer):
    configured = serializers.BooleanField()

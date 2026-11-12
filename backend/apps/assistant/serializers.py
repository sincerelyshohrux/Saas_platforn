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


class AskSerializer(serializers.Serializer):
    question = serializers.CharField(min_length=2, max_length=500, trim_whitespace=True)


class AskResponseSerializer(serializers.Serializer):
    answer = serializers.CharField()

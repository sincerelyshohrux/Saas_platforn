from django.urls import path

from . import views

urlpatterns = [
    path("shop/assistant/", views.AssistantStateView.as_view(), name="assistant-state"),
    path("shop/assistant/quick/", views.AssistantQuickView.as_view(), name="assistant-quick"),
    path("shop/assistant/customer/", views.AssistantCustomerView.as_view(), name="assistant-customer"),
    path("shop/assistant/ask/", views.AssistantAskView.as_view(), name="assistant-ask"),
    path(
        "shop/assistant/order-draft/", views.AssistantOrderDraftView.as_view(), name="assistant-order-draft"
    ),
]

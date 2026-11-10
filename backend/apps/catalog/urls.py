from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import CategoryViewSet, ImportCreateView, ImportErrorsView, ImportJobView, ProductViewSet

router = SimpleRouter()
router.register("products", ProductViewSet, basename="products")
router.register("categories", CategoryViewSet, basename="categories")

# Import routes come BEFORE the router so "import" is never treated as a product id.
urlpatterns = [
    path("products/import/", ImportCreateView.as_view(), name="products-import"),
    path("products/import/<uuid:job_id>/", ImportJobView.as_view(), name="products-import-job"),
    path("products/import/<uuid:job_id>/errors/", ImportErrorsView.as_view(), name="products-import-errors"),
    *router.urls,
]

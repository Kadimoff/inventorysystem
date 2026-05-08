from django.urls import path

from . import drf_views

urlpatterns = [
    path('bootstrap/', drf_views.BootstrapAPIView.as_view(), name='drf_api_v1_bootstrap'),
    path('health/', drf_views.HealthAPIView.as_view(), name='drf_api_v1_health'),
    path('products/', drf_views.ProductListAPIView.as_view(), name='drf_api_v1_products'),
    path('products/<int:pk>/', drf_views.ProductDetailAPIView.as_view(), name='drf_api_v1_product_detail'),
    path('movements/', drf_views.MovementCreateAPIView.as_view(), name='drf_api_v1_create_movement'),
    path('audit/request-logs/', drf_views.ApiRequestLogListAPIView.as_view(), name='drf_api_v1_request_logs'),
]

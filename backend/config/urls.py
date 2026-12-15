from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static
from warehouse.graphql.schema import schema as graphql_schema
from warehouse.graphql.views import WarehouseGraphQLView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/graphql/', WarehouseGraphQLView.as_view(schema=graphql_schema, graphiql=settings.DEBUG), name='api_v1_graphql'),
    path('api/v1/drf/', include('warehouse.drf_urls')),
    path('api/v2/', include('warehouse.api_v2_urls')),
    path('', include('warehouse.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

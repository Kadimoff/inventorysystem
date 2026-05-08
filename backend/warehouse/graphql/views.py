from django.http import JsonResponse
from strawberry.django.views import GraphQLView

from warehouse.api_auth import ensure_api_user


class WarehouseGraphQLView(GraphQLView):
    def dispatch(self, request, *args, **kwargs):
        if not ensure_api_user(request):
            return JsonResponse(
                {'errors': [{'message': 'Bu emeliyyat ucun daxil olmaq teleb olunur.'}]},
                status=401,
            )
        return super().dispatch(request, *args, **kwargs)

    def get_context(self, request, response):
        return {"request": request, "response": response}

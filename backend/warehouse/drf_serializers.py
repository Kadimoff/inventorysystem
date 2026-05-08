from decimal import Decimal

from rest_framework import serializers

from .models import Product, StockMovement
from .services import to_decimal


def _dec(value, precision='0.001'):
    return str(to_decimal(value, Decimal('0')).quantize(Decimal(precision)))


class ProductApiSerializer(serializers.ModelSerializer):
    price_azn = serializers.SerializerMethodField()
    stock_on_hand = serializers.SerializerMethodField()
    in_use = serializers.SerializerMethodField()
    defect = serializers.SerializerMethodField()
    registered_total = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id',
            'sku',
            'name',
            'unit',
            'price_azn',
            'stock_on_hand',
            'in_use',
            'defect',
            'registered_total',
        ]

    def _maps(self):
        return (
            self.context.get('stock_map', {}),
            self.context.get('in_use_map', {}),
            self.context.get('defect_map', {}),
        )

    def get_price_azn(self, obj):
        return _dec(obj.price, precision='0.01')

    def get_stock_on_hand(self, obj):
        stock_map, _, _ = self._maps()
        return _dec(stock_map.get(obj.id, Decimal('0')))

    def get_in_use(self, obj):
        _, in_use_map, _ = self._maps()
        return _dec(in_use_map.get(obj.id, Decimal('0')))

    def get_defect(self, obj):
        _, _, defect_map = self._maps()
        return _dec(defect_map.get(obj.id, Decimal('0')))

    def get_registered_total(self, obj):
        stock_map, in_use_map, defect_map = self._maps()
        total = stock_map.get(obj.id, Decimal('0')) + in_use_map.get(obj.id, Decimal('0')) + defect_map.get(obj.id, Decimal('0'))
        return _dec(total)


class ProductBalanceSerializer(serializers.Serializer):
    location = serializers.CharField()
    quantity = serializers.CharField()


class ProductAssignmentSerializer(serializers.Serializer):
    team = serializers.CharField()
    quantity = serializers.CharField()
    status = serializers.CharField()


class ProductDetailApiSerializer(serializers.ModelSerializer):
    price_azn = serializers.SerializerMethodField()
    stock_on_hand = serializers.SerializerMethodField()
    in_use = serializers.SerializerMethodField()
    defect = serializers.SerializerMethodField()
    registered_total = serializers.SerializerMethodField()
    balances = ProductBalanceSerializer(many=True)
    assignments = ProductAssignmentSerializer(many=True)

    class Meta:
        model = Product
        fields = [
            'id',
            'sku',
            'name',
            'unit',
            'price_azn',
            'stock_on_hand',
            'in_use',
            'defect',
            'registered_total',
            'balances',
            'assignments',
        ]

    def get_price_azn(self, obj):
        return _dec(obj.price, precision='0.01')

    def get_stock_on_hand(self, obj):
        return _dec(self.context.get('stock_on_hand', Decimal('0')))

    def get_in_use(self, obj):
        return _dec(self.context.get('in_use', Decimal('0')))

    def get_defect(self, obj):
        return _dec(self.context.get('defect', Decimal('0')))

    def get_registered_total(self, obj):
        total = self.context.get('stock_on_hand', Decimal('0')) + self.context.get('in_use', Decimal('0')) + self.context.get('defect', Decimal('0'))
        return _dec(total)


class MovementCreateSerializer(serializers.Serializer):
    request_id = serializers.CharField(max_length=64)
    product_id = serializers.IntegerField()
    location = serializers.CharField(max_length=120, required=False, allow_blank=True, default='Əsas Anbar')
    movement_type = serializers.ChoiceField(choices=[c[0] for c in StockMovement.MovementType.choices])
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, required=False)
    delta = serializers.DecimalField(max_digits=12, decimal_places=3, required=False)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default='')

    def validate(self, attrs):
        movement_type = attrs.get('movement_type')
        quantity = attrs.get('quantity')
        delta = attrs.get('delta')

        if movement_type == StockMovement.MovementType.ADJUST:
            used = delta if delta is not None else quantity
            if used is None or used == 0:
                raise serializers.ValidationError({'delta': 'ADJUST üçün delta 0 ola bilməz.'})
        else:
            if quantity is None or quantity <= 0:
                raise serializers.ValidationError({'quantity': 'quantity 0-dan böyük olmalıdır.'})
        return attrs

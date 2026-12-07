from decimal import Decimal, InvalidOperation

from myapp.models import Product


class Cart:
    MAX_QUANTITY = 99

    def __init__(self, request):
        self.session = request.session
        stored_cart = self.session.get("cart")
        if not isinstance(stored_cart, dict):
            stored_cart = {}
            self.session["cart"] = stored_cart

        # Session keys are strings after JSON serialization.
        self.cart = {str(key): value for key, value in stored_cart.items()}
        if self.cart != stored_cart:
            self.session["cart"] = self.cart
            self.session.modified = True

    def __len__(self):
        total = 0
        for item in self.cart.values():
            try:
                total += int(item["qty"])
            except (KeyError, TypeError, ValueError):
                continue
        return total

    @staticmethod
    def _validated_quantity(quantity):
        try:
            value = int(quantity)
        except (TypeError, ValueError):
            raise ValueError("Quantity must be a whole number.")

        if value < 1 or value > Cart.MAX_QUANTITY:
            raise ValueError(
                f"Quantity must be between 1 and {Cart.MAX_QUANTITY}."
            )
        return value

    def _get_available_product(self, product_id):
        try:
            product = Product.objects.get(
                pk=product_id,
                active=True,
            )
        except (Product.DoesNotExist, TypeError, ValueError):
            raise ValueError("This product is unavailable.")

        if product.stock < 1:
            raise ValueError("This product is out of stock.")
        return product

    def get_total_price(self):
        product_ids = list(self.cart.keys())
        products = Product.objects.filter(
            pk__in=product_ids,
            active=True,
        )
        prices = {str(product.pk): product.price for product in products}

        total = Decimal("0.00")
        for product_id, item in self.cart.items():
            if product_id not in prices:
                continue
            try:
                quantity = self._validated_quantity(item["qty"])
            except (KeyError, ValueError):
                continue
            total += prices[product_id] * quantity
        return total

    def __iter__(self):
        product_ids = list(self.cart.keys())
        products = Product.objects.filter(
            pk__in=product_ids,
            active=True,
        )
        product_map = {str(product.pk): product for product in products}

        for product_id, stored_item in self.cart.items():
            product = product_map.get(product_id)
            if product is None:
                continue

            try:
                quantity = self._validated_quantity(stored_item["qty"])
            except (KeyError, ValueError):
                continue

            price = product.price
            yield {
                "product": product,
                "price": price,
                "qty": quantity,
                "total": price * quantity,
            }

    def add(self, product, product_qty):
        quantity = self._validated_quantity(product_qty)
        product = self._get_available_product(product.pk)

        if quantity > product.stock:
            raise ValueError("Requested quantity exceeds available stock.")

        self.cart[str(product.pk)] = {
            "price": str(product.price),
            "qty": quantity,
        }
        self.session["cart"] = self.cart
        self.session.modified = True

    def delete(self, product_id):
        self.cart.pop(str(product_id), None)
        self.session["cart"] = self.cart
        self.session.modified = True

    def update(self, product, qty):
        quantity = self._validated_quantity(qty)
        product = self._get_available_product(product)

        if quantity > product.stock:
            raise ValueError("Requested quantity exceeds available stock.")

        product_id = str(product.pk)
        if product_id not in self.cart:
            raise ValueError("Product is not in your cart.")

        self.cart[product_id] = {
            "price": str(product.price),
            "qty": quantity,
        }
        self.session["cart"] = self.cart
        self.session.modified = True

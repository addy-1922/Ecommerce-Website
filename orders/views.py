import uuid
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from cart.cart import Cart
from myapp.models import Product
from .forms import AddressForm
from .models import Address, Order, OrderItem


def _order_response(order, duplicate=False):
    return JsonResponse({
        "success": True,
        "order_id": order.pk,
        "duplicate": duplicate,
        "message": "Order already processed." if duplicate else (
            "Order placed successfully. Payment is still pending."
        ),
    })


@login_required
def add_address(request):
    try:
        address = Address.objects.get(user=request.user)
    except Address.DoesNotExist:
        address = None

    if request.method == "POST":
        form = AddressForm(request.POST, instance=address)
        if form.is_valid():
            address = form.save(commit=False)
            address.user = request.user
            address.save()
            return redirect("index")
    else:
        form = AddressForm(instance=address)

    return render(request, "orders/add_address.html", {"form": form})


@login_required
def checkout(request):
    address = Address.objects.filter(user=request.user).first()
    idempotency_key = request.session.get("checkout_idempotency_key")
    if not idempotency_key:
        idempotency_key = str(uuid.uuid4())
        request.session["checkout_idempotency_key"] = idempotency_key
    return render(
        request,
        "orders/checkout.html",
        {"address": address, "idempotency_key": idempotency_key},
    )


@login_required
@require_POST
def place_order(request):
    try:
        idempotency_key = uuid.UUID(request.POST.get("idempotency_key", ""))
    except (TypeError, ValueError, AttributeError):
        return JsonResponse(
            {"success": False, "error": "A valid checkout request key is required."},
            status=400,
        )

    existing_order = Order.objects.filter(idempotency_key=idempotency_key).first()
    if existing_order:
        if existing_order.user_id != request.user.id:
            return JsonResponse(
                {"success": False, "error": "This checkout key is not valid for this account."},
                status=409,
            )
        return _order_response(existing_order, duplicate=True)

    cart_data = request.session.get("cart", {})
    if not isinstance(cart_data, dict) or not cart_data:
        return JsonResponse(
            {"success": False, "error": "Your cart is empty."},
            status=400,
        )

    try:
        with transaction.atomic():
            product_ids = [str(product_id) for product_id in cart_data]
            products = Product.objects.select_for_update().filter(
                id__in=product_ids
            )
            product_map = {str(product.pk): product for product in products}

            if len(product_map) != len(set(product_ids)):
                raise ValueError("One or more products are no longer available.")

            order_items = []
            total_amount = Decimal("0.00")

            for product_id, cart_item in cart_data.items():
                product = product_map.get(str(product_id))
                if product is None or not product.active:
                    raise ValueError("One or more products are unavailable.")

                try:
                    quantity = int(cart_item["qty"])
                except (KeyError, TypeError, ValueError):
                    raise ValueError("Cart contains an invalid quantity.")

                if quantity < 1 or quantity > Cart.MAX_QUANTITY:
                    raise ValueError("Cart contains an invalid quantity.")

                if quantity > product.stock:
                    raise ValueError(
                        f"Only {product.stock} unit(s) of {product.name} are available."
                    )

                unit_price = product.price
                total_amount += unit_price * quantity
                order_items.append((product, quantity, unit_price))

            if total_amount <= 0:
                raise ValueError("The order total must be greater than zero.")

            order = Order.objects.create(
                user=request.user,
                total_amount=total_amount,
                idempotency_key=idempotency_key,
            )

            for product, quantity, unit_price in order_items:
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    quantity=quantity,
                    unit_price=unit_price,
                )
                product.stock -= quantity
                product.save(update_fields=["stock"])

        request.session.pop("cart", None)
        if request.session.get("checkout_idempotency_key") == str(idempotency_key):
            request.session.pop("checkout_idempotency_key", None)
        request.session.modified = True

    except IntegrityError:
        # A concurrent request may have committed this same key first.
        existing_order = Order.objects.filter(
            idempotency_key=idempotency_key
        ).first()
        if existing_order and existing_order.user_id == request.user.id:
            return _order_response(existing_order, duplicate=True)
        raise
    except ValueError as error:
        return JsonResponse(
            {"success": False, "error": str(error)},
            status=400,
        )

    return _order_response(order)


@login_required
def order_success(request):
    return render(request, "orders/order-success.html")


@login_required
def order_failed(request):
    return render(request, "orders/order-failed.html")

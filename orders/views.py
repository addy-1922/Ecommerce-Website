import hashlib
import hmac
import json
import logging
import uuid
from datetime import timedelta
from decimal import Decimal

import razorpay
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.utils import timezone

from cart.cart import Cart
from myapp.models import Product
from .forms import AddressForm
from .models import Address, Order, OrderItem, PaymentWebhookEvent
from .services import release_expired_order_stock

logger = logging.getLogger(__name__)


def _razorpay_client():
    key_id = getattr(settings, "RAZORPAY_KEY_ID", "")
    secret = getattr(settings, "RAZORPAY_KEY_SECRET", "")
    return razorpay.Client(auth=(key_id, secret)) if key_id and secret else None


def _order_response(order, duplicate=False):
    return JsonResponse({
        "success": True, "order_id": order.pk, "duplicate": duplicate,
        "message": "Order already processed." if duplicate else "Order created. Complete payment to confirm it.",
    })


@login_required
def add_address(request):
    address = Address.objects.filter(user=request.user).first()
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
    key = request.session.get("checkout_idempotency_key")
    if not key:
        key = str(uuid.uuid4())
        request.session["checkout_idempotency_key"] = key
    return render(request, "orders/checkout.html", {
        "address": address, "idempotency_key": key,
        "razorpay_key_id": getattr(settings, "RAZORPAY_KEY_ID", ""),
    })


@login_required
@require_POST
def place_order(request):
    try:
        key = uuid.UUID(request.POST.get("idempotency_key", ""))
    except (TypeError, ValueError, AttributeError):
        return JsonResponse({"success": False, "error": "A valid checkout request key is required."}, status=400)
    existing = Order.objects.filter(idempotency_key=key).first()
    if existing:
        if existing.user_id != request.user.id:
            return JsonResponse({"success": False, "error": "Invalid checkout key."}, status=409)
        return _order_response(existing, duplicate=True)

    cart_data = request.session.get("cart", {})
    if not isinstance(cart_data, dict) or not cart_data:
        return JsonResponse({"success": False, "error": "Your cart is empty."}, status=400)
    try:
        with transaction.atomic():
            ids = [str(pid) for pid in cart_data]
            products = Product.objects.select_for_update().filter(id__in=ids)
            product_map = {str(p.pk): p for p in products}
            if len(product_map) != len(set(ids)):
                raise ValueError("One or more products are unavailable.")
            items, total = [], Decimal("0.00")
            for pid, data in cart_data.items():
                product = product_map.get(str(pid))
                if not product or not product.active:
                    raise ValueError("One or more products are unavailable.")
                try:
                    qty = int(data["qty"])
                except (KeyError, TypeError, ValueError):
                    raise ValueError("Cart contains an invalid quantity.")
                if qty < 1 or qty > Cart.MAX_QUANTITY:
                    raise ValueError("Cart contains an invalid quantity.")
                if qty > product.stock:
                    raise ValueError(f"Only {product.stock} unit(s) of {product.name} are available.")
                total += product.price * qty
                items.append((product, qty, product.price))
            if total <= 0:
                raise ValueError("Order total must be greater than zero.")
            order = Order.objects.create(
                user=request.user,
                total_amount=total,
                idempotency_key=key,
                payment_expires_at=timezone.now() + timedelta(minutes=15),
            )
            for product, qty, price in items:
                OrderItem.objects.create(order=order, product=product, quantity=qty, unit_price=price)
                product.stock -= qty
                product.save(update_fields=["stock"])
        request.session.pop("cart", None)
        if request.session.get("checkout_idempotency_key") == str(key):
            request.session.pop("checkout_idempotency_key", None)
        request.session.modified = True
    except IntegrityError:
        existing = Order.objects.filter(idempotency_key=key).first()
        if existing and existing.user_id == request.user.id:
            return _order_response(existing, duplicate=True)
        raise
    except ValueError as exc:
        return JsonResponse({"success": False, "error": str(exc)}, status=400)
    return _order_response(order)


@login_required
@require_POST
def create_razorpay_order(request):
    try:
        order_id = int(request.POST.get("order_id", ""))
    except (TypeError, ValueError):
        return JsonResponse({"success": False, "error": "Invalid order."}, status=400)
    order = get_object_or_404(Order, pk=order_id, user=request.user)
    if order.is_paid:
        return JsonResponse({"success": False, "error": "Order is already paid."}, status=409)
    if order.stock_released or (order.payment_expires_at and order.payment_expires_at <= timezone.now()):
        release_expired_order_stock(order.pk)
        return JsonResponse({"success": False, "error": "This order has expired. Please place a new order."}, status=410)
    # Reuse an existing gateway order without creating a new SDK client or API request.
    if order.gateway_order_id:
        return JsonResponse({"success": True, "razorpay_order_id": order.gateway_order_id,
            "amount": int(order.total_amount * 100), "currency": "INR", "key_id": settings.RAZORPAY_KEY_ID})
    client = _razorpay_client()
    if client is None:
        return JsonResponse({"success": False, "error": "Razorpay Test Mode credentials are not configured."}, status=503)
    try:
        remote = client.order.create(data={"amount": int(order.total_amount * 100), "currency": "INR",
            "receipt": f"order_{order.pk}", "notes": {"internal_order_id": str(order.pk)}})
    except Exception:
        logger.exception("Razorpay order creation failed for internal order %s", order.pk)
        return JsonResponse({"success": False, "error": "Could not start payment. Please retry."}, status=502)
    order.gateway_order_id = remote["id"]
    order.save(update_fields=["gateway_order_id"])
    return JsonResponse({"success": True, "razorpay_order_id": remote["id"],
        "amount": int(order.total_amount * 100), "currency": "INR", "key_id": settings.RAZORPAY_KEY_ID})


@login_required
@require_POST
def verify_razorpay_payment(request):
    client = _razorpay_client()
    if client is None:
        return JsonResponse({"success": False, "error": "Razorpay is not configured."}, status=503)
    try:
        order_id = int(request.POST.get("order_id", ""))
    except (TypeError, ValueError):
        return JsonResponse({"success": False, "error": "Invalid order."}, status=400)
    order = get_object_or_404(Order, pk=order_id, user=request.user)
    payment_id = request.POST.get("razorpay_payment_id", "")
    gateway_id = request.POST.get("razorpay_order_id", "")
    signature = request.POST.get("razorpay_signature", "")
    if not all((payment_id, gateway_id, signature)) or not order.gateway_order_id or not hmac.compare_digest(order.gateway_order_id, gateway_id):
        return JsonResponse({"success": False, "error": "Payment details do not match this order."}, status=400)
    msg = f"{gateway_id}|{payment_id}".encode()
    expected = hmac.new(settings.RAZORPAY_KEY_SECRET.encode(), msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return JsonResponse({"success": False, "error": "Invalid payment signature."}, status=400)
    try:
        payment = client.payment.fetch(payment_id)
    except Exception:
        logger.exception("Razorpay payment fetch failed for %s", payment_id)
        return JsonResponse({"success": False, "error": "Unable to confirm payment status yet."}, status=502)
    if (payment.get("order_id") != order.gateway_order_id
        or int(payment.get("amount", -1)) != int(order.total_amount * 100)
        or payment.get("currency") != "INR"):
        return JsonResponse({"success": False, "error": "Payment amount or order does not match."}, status=400)
    if payment.get("status") == "captured":
        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order.pk)
            if locked.stock_released or (locked.payment_expires_at and locked.payment_expires_at <= timezone.now()):
                release_expired_order_stock(locked.pk)
                locked.refresh_from_db()
                locked.payment_status = "refund_required"
                locked.gateway_payment_id = payment_id
                locked.save(update_fields=["payment_status", "gateway_payment_id"])
                return JsonResponse({"success": True, "paid": False, "refund_required": True,
                    "message": "Payment was captured after the reservation expired. Support must review/refund this payment."})
            locked.is_paid = True
            locked.payment_status = "captured"
            locked.gateway_payment_id = payment_id
            locked.save(update_fields=["is_paid", "payment_status", "gateway_payment_id"])
        return JsonResponse({"success": True, "paid": True})
    order.payment_status = str(payment.get("status", "pending"))[:20]
    order.gateway_payment_id = payment_id
    order.save(update_fields=["payment_status", "gateway_payment_id"])
    return JsonResponse({"success": True, "paid": False,
        "message": "Payment is not captured yet. The webhook will confirm it after capture."})


@csrf_exempt
@require_POST
def razorpay_webhook(request):
    secret = getattr(settings, "RAZORPAY_WEBHOOK_SECRET", "")
    if not secret:
        return HttpResponse(status=503)
    signature = request.headers.get("X-Razorpay-Signature", "")
    expected = hmac.new(secret.encode(), request.body, hashlib.sha256).hexdigest()
    if not signature or not hmac.compare_digest(expected, signature):
        return HttpResponse(status=400)
    event_id = request.headers.get("X-Razorpay-Event-Id", "")
    if not event_id:
        return HttpResponse(status=400)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return HttpResponse(status=400)
    event_type = payload.get("event", "")
    try:
        with transaction.atomic():
            event, created = PaymentWebhookEvent.objects.get_or_create(
                event_id=event_id, defaults={"event_type": event_type})
            if not created:
                return HttpResponse(status=200)
            if event_type == "payment.captured":
                payment = payload.get("payload", {}).get("payment", {}).get("entity", {})
                order = Order.objects.select_for_update().filter(gateway_order_id=payment.get("order_id")).first()
                if (order and payment.get("currency") == "INR"
                    and int(payment.get("amount", -1)) == int(order.total_amount * 100)):
                    if order.stock_released or (order.payment_expires_at and order.payment_expires_at <= timezone.now()):
                        release_expired_order_stock(order.pk)
                        order.refresh_from_db()
                        order.payment_status = "refund_required"
                        order.gateway_payment_id = payment.get("id")
                        order.save(update_fields=["payment_status", "gateway_payment_id"])
                    else:
                        order.is_paid = True
                        order.payment_status = "captured"
                        order.gateway_payment_id = payment.get("id")
                        order.save(update_fields=["is_paid", "payment_status", "gateway_payment_id"])
            event.processed = True
            event.save(update_fields=["processed"])
    except (IntegrityError, TypeError, ValueError):
        logger.exception("Razorpay webhook processing failed")
        return HttpResponse(status=500)
    return HttpResponse(status=200)


@login_required
def order_success(request):
    return render(request, "orders/order-success.html")


@login_required
def order_failed(request):
    return render(request, "orders/order-failed.html")

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from myapp.models import Product
from .cart import Cart


def cart_overview(request):
    cart = Cart(request)
    return render(request, "cart/cart-overview.html", {"cart": cart})


@require_POST
def cart_add(request):
    cart = Cart(request)
    product = get_object_or_404(
        Product,
        id=request.POST.get("product_id"),
        active=True,
    )

    try:
        cart.add(
            product=product,
            product_qty=request.POST.get("product_quantity"),
        )
    except ValueError as error:
        return JsonResponse({"success": False, "error": str(error)}, status=400)

    return JsonResponse({"success": True, "qty": len(cart)})


@require_POST
def cart_delete(request):
    if request.POST.get("action") != "post":
        return JsonResponse(
            {"success": False, "error": "Invalid cart action."},
            status=400,
        )

    cart = Cart(request)
    cart.delete(product_id=request.POST.get("product_id"))
    return JsonResponse({
        "success": True,
        "qty": len(cart),
        "total": str(cart.get_total_price()),
    })


@require_POST
def cart_update(request):
    cart = Cart(request)

    try:
        cart.update(
            product=request.POST.get("product_id"),
            qty=request.POST.get("product_quantity"),
        )
    except ValueError as error:
        return JsonResponse({"success": False, "error": str(error)}, status=400)

    return JsonResponse({
        "success": True,
        "Message": "Product updated",
        "qty": len(cart),
        "total": str(cart.get_total_price()),
    })

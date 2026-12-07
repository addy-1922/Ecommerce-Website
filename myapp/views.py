from django.db.models import Q
from django.shortcuts import get_object_or_404, render

from .models import Product


def index(request):
    query = request.GET.get("q", "").strip()
    products = Product.objects.filter(active=True).order_by("id")
    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(description__icontains=query)
        )
    return render(request, "myapp/index.html", {"products": products, "q": query})


def detail(request, slug):
    product = get_object_or_404(Product, slug=slug, active=True)
    return render(request, "myapp/detail.html", {"product": product})

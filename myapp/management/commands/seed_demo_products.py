from django.core.management.base import BaseCommand

from myapp.models import Product


DEMO_PRODUCTS = [
    {"name": "Studio Wireless Headphones", "slug": "studio-wireless-headphones", "price": 3499, "description": "Comfortable over-ear headphones for focused work, long playlists and everyday listening.", "image": "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=1000&q=85", "stock": 18},
    {"name": "Minimal Smart Watch", "slug": "minimal-smart-watch", "price": 5299, "description": "A clean everyday smartwatch concept with a crisp display and a lightweight, versatile look.", "image": "https://images.unsplash.com/photo-1523275335684-37898b6baf30?auto=format&fit=crop&w=1000&q=85", "stock": 12},
    {"name": "Mechanical Keyboard", "slug": "mechanical-keyboard", "price": 4299, "description": "A tactile desk companion built for satisfying typing sessions and productive days.", "image": "https://images.unsplash.com/photo-1587829741301-dc798b83add3?auto=format&fit=crop&w=1000&q=85", "stock": 9},
    {"name": "Everyday Carry Backpack", "slug": "everyday-carry-backpack", "price": 2899, "description": "A practical, clean-lined backpack with room for your daily essentials and a laptop.", "image": "https://images.unsplash.com/photo-1553062407-98eeb64c6a62?auto=format&fit=crop&w=1000&q=85", "stock": 24},
    {"name": "Classic Running Sneakers", "slug": "classic-running-sneakers", "price": 3799, "description": "Versatile sneakers with a sporty silhouette for walks, commutes and casual weekends.", "image": "https://images.unsplash.com/photo-1542291026-7eec264c27ff?auto=format&fit=crop&w=1000&q=85", "stock": 15},
    {"name": "Compact Desk Lamp", "slug": "compact-desk-lamp", "price": 1599, "description": "A warm, minimal desk light to make late-night reading and focused work more comfortable.", "image": "https://images.unsplash.com/photo-1507473885765-e6ed057f782c?auto=format&fit=crop&w=1000&q=85", "stock": 20},
    {"name": "Instant Film Camera", "slug": "instant-film-camera", "price": 6499, "description": "Capture small everyday moments with a playful camera made for memories worth keeping.", "image": "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?auto=format&fit=crop&w=1000&q=85", "stock": 7},
    {"name": "Ceramic Coffee Maker", "slug": "ceramic-coffee-maker", "price": 2199, "description": "A simple coffee-brewing essential for slow mornings and a better start to the day.", "image": "https://images.unsplash.com/photo-1495474472287-4d71bcdd2085?auto=format&fit=crop&w=1000&q=85", "stock": 11},
]


class Command(BaseCommand):
    help = "Create or refresh the ShopMate demo product catalogue."

    def handle(self, *args, **options):
        created_count = 0
        updated_count = 0

        for item in DEMO_PRODUCTS:
            _, created = Product.objects.update_or_create(
                slug=item["slug"],
                defaults={
                    "name": item["name"],
                    "price": item["price"],
                    "description": item["description"],
                    "image": item["image"],
                    "stock": item["stock"],
                    "active": True,
                },
            )
            if created:
                created_count += 1
            else:
                updated_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo catalogue ready: {created_count} created, "
                f"{updated_count} updated."
            )
        )

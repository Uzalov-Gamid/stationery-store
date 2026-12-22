from django.conf import settings
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path
from django.views.static import serve

from . import management, pictures, views
from .forms import StaffLogin

urlpatterns = [
    path("login/", LoginView.as_view(authentication_form=StaffLogin, template_name="login.html",
                                     initial={"username": "manager"}, extra_context={"demo": settings.DEMO}), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("", views.catalog, name="catalog"),
    path("activity/", views.activity, name="activity"),
    path("customers/", management.customers, name="customers"),
    path("customers/<int:pk>/", management.customer, name="customer"),
    path("customers/<int:pk>/block/", management.access, name="block"),
    path("customers/<int:pk>/unblock/", management.access, {"blocked": False}, name="unblock"),
    path("reviews/", management.reviews, name="reviews"),
    path("reviews/<int:product>/<int:buyer>/hide/", management.moderate, name="hide"),
    path("reviews/<int:product>/<int:buyer>/publish/", management.moderate, {"hidden": False}, name="publish"),
    path("orders/", views.orders, name="orders"),
    path("orders/<int:pk>/pack/", views.pack, name="pack"),
    path("report/", views.catalog, {"report": True}, name="report"),
    path("add/", views.edit, name="add"),
    path("products/<int:pk>/", views.edit, name="edit"),
    path("products/<int:pk>/archive/", views.archive, name="archive"),
    path("products/<int:pk>/restore/", views.archive, {"archived": False}, name="restore"),
    path("pictures/<slug:sku>/", pictures.picture),
    path("refresh.js", serve, {"path": "refresh.js", "document_root": settings.HERE / "static"}),
    path("style.css", serve, {"path": "style.css", "document_root": settings.HERE / "static"}),
    path("mark.svg", serve, {"path": "app-icon.svg", "document_root": settings.HERE.parent / "assets"}),
]

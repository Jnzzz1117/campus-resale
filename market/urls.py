from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from . import sell_views, views
from .spa import frontend

urlpatterns = [
    path("", views.catalog, name="catalog"),
    path("app/", frontend, name="frontend"),
    path("app/<path:route>", frontend, name="frontend-path"),
    path("accounts/register/", views.signup, name="signup"),
    path("accounts/login/", LoginView.as_view(template_name="market/login.html"), name="login"),
    path("accounts/logout/", LogoutView.as_view(), name="logout"),
    path("demo/<slug:role>/", views.demo_login, name="demo_login"),
    path("mine/", views.mine, name="mine"),
    path("sell/", sell_views.sell, name="sell"),
    path("sell/<int:pk>/", sell_views.review, name="sell_review"),
    path("sell/<int:pk>/photo/", sell_views.draft_image, name="sell_photo"),
    path("listings/<int:pk>/visibility/", views.visibility, name="visibility"),
    path("orders/<int:pk>/notes/", views.add_note, name="add_note"),
    path("listings/new/", views.create_listing, name="create_listing"),
    path("listings/<int:pk>/", views.listing_detail, name="listing_detail"),
    path("listings/<int:pk>/reserve/", views.reserve, name="reserve"),
    path("orders/", views.orders, name="orders"),
    path("orders/<int:pk>/", views.order_detail, name="order_detail"),
    path("orders/<int:pk>/pay/", views.demo_pay, name="demo_pay"),
    path("orders/<int:pk>/<slug:action>/", views.order_transition, name="order_transition"),
    path("price-guide/", views.price_guide, name="price_guide"),
]

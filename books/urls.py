from django.urls import path
from . import views

urlpatterns = [
    # Front
    path("", views.liste_livres, name="liste_livres"),
    path("livres/", views.liste_livres, name="liste_livres_alt"),
    path("livres/<int:livre_id>/", views.detail_livre, name="detail_livre"),
    path("recherche/", views.rechercher_livres, name="rechercher_livres"),
    path("suggestions/", views.suggestions_recherche, name="suggestions_recherche"),

    path("recommandations/", views.page_recommandations, name="page_recommandations"),
    path("recommandations/<int:livre_id>/", views.recommandations_livre, name="recommandations_livre"),

    path("a-propos/", views.a_propos, name="a_propos"),

    # Auth utilisateur
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),

    # Auth admin (séparé)
    path("admin-login/", views.admin_login_view, name="admin_login"),

    # Admin CRUD (protégé staff)
    path("admin-panel/", views.admin_dashboard, name="admin_dashboard"),
    path("admin-panel/livres/", views.admin_livres_list, name="admin_livres_list"),
    path("admin-panel/livres/create/", views.admin_livre_create, name="admin_livre_create"),
    path("admin-panel/livres/<int:livre_id>/edit/", views.admin_livre_update, name="admin_livre_update"),
    path("admin-panel/livres/<int:livre_id>/delete/", views.admin_livre_delete, name="admin_livre_delete"),
]

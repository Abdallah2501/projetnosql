from django.shortcuts import render, redirect
from django.http import JsonResponse, Http404
from django.core.paginator import Paginator
from django.contrib.admin.views.decorators import staff_member_required

from django.contrib.auth import login, logout
from django.contrib import messages

from .neo4j import graph  # graph peut être None si Neo4j KO
from .forms import LivreForm, RegisterForm, UserLoginForm
from .neo4j import (
    list_livres_admin,
    create_livre,
    get_livre_admin,
    update_livre,
    delete_livre,
)


def a_propos(request):
    return render(request, "a_propos.html")


# =========================
# AUTH (UTILISATEUR)
# =========================
def register_view(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "✅ Compte créé avec succès")
            return redirect("liste_livres")
    else:
        form = RegisterForm()

    return render(request, "auth/register.html", {"form": form})


def login_view(request):
    if request.method == "POST":
        form = UserLoginForm(request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            messages.success(request, "✅ Connexion réussie")
            return redirect("liste_livres")
        else:
            messages.error(request, "❌ Identifiants invalides")
    else:
        form = UserLoginForm()

    return render(request, "auth/login.html", {"form": form})


def logout_view(request):
    logout(request)
    messages.info(request, "✅ Déconnexion effectuée")
    return redirect("liste_livres")


def admin_login_view(request):
    """
    Connexion ADMIN uniquement (is_staff).
    Si l'utilisateur n'est pas staff -> refus.
    """
    if request.method == "POST":
        form = UserLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            if user.is_staff:
                login(request, user)
                messages.success(request, "✅ Connexion admin réussie")
                return redirect("admin_dashboard")
            else:
                messages.error(request, "⛔ Accès refusé : vous n'êtes pas admin (staff).")
        else:
            messages.error(request, "❌ Identifiants invalides")
    else:
        form = UserLoginForm()

    return render(request, "auth/admin_login.html", {"form": form})


# =========================
# FRONT: LISTE / DETAIL / RECHERCHE / RECO
# =========================
def liste_livres(request):
    if graph is None:
        paginator = Paginator([], 12)
        return render(request, "liste_livres.html", {
            "livres": [],
            "total": 0,
            "erreur": "La base de données Neo4j n'est pas disponible",
            "page_obj": paginator.page(1),
            "sort": "titre",
            "direction": "asc",
            "per_page": 12,
        })

    sort = request.GET.get("sort", "titre")
    direction = request.GET.get("dir", "asc")

    try:
        per_page = int(request.GET.get("per_page", "12"))
    except ValueError:
        per_page = 12
    per_page = per_page if per_page in (9, 12, 24) else 12

    try:
        # ✅ Auteur -> Livre
        query = """
        MATCH (l:Livre)
        OPTIONAL MATCH (a:Auteur)-[:ECRIT_PAR]->(l)
        OPTIONAL MATCH (l)-[:APPARTIENT_A]->(c:Categorie)
        OPTIONAL MATCH (u:Utilisateur)-[n:NOTE]->(l)
        RETURN l.titre as titre,
               l.annee as annee,
               l.id as id,
               l.description as description,
               collect(DISTINCT a.nom) as auteurs,
               collect(DISTINCT c.nom) as categories,
               avg(n.score) as note_moyenne,
               count(n) as nombre_notes
        """
        data = graph.run(query).data()

        livres = []
        for row in data:
            livres.append({
                "titre": row.get("titre"),
                "annee": row.get("annee"),
                "id": row.get("id"),
                "description": row.get("description"),
                "auteurs": [x for x in (row.get("auteurs") or []) if x],
                "categories": [x for x in (row.get("categories") or []) if x],
                "note_moyenne": row.get("note_moyenne"),
                "nombre_notes": row.get("nombre_notes", 0),
            })

        key_map = {
            "titre": lambda x: (x.get("titre") or "").lower(),
            "annee": lambda x: (x.get("annee") or 0),
            "note": lambda x: (x.get("note_moyenne") or 0),
        }
        key_fn = key_map.get(sort, key_map["titre"])
        reverse_sort = (direction == "desc")
        livres = sorted(livres, key=key_fn, reverse=reverse_sort)

        paginator = Paginator(livres, per_page)
        page_number = request.GET.get("page") or 1
        page_obj = paginator.get_page(page_number)

        return render(request, "liste_livres.html", {
            "livres": livres,
            "total": len(livres),
            "erreur": None,
            "page_obj": page_obj,
            "sort": sort,
            "direction": direction,
            "per_page": per_page,
        })

    except Exception as e:
        paginator = Paginator([], 12)
        return render(request, "liste_livres.html", {
            "livres": [],
            "total": 0,
            "erreur": f"Erreur lors de la récupération des livres: {str(e)}",
            "page_obj": paginator.page(1),
            "sort": sort,
            "direction": direction,
            "per_page": per_page,
        })


def detail_livre(request, livre_id):
    if graph is None:
        return render(request, "erreur.html", {"message": "La base de données Neo4j n'est pas disponible"})

    try:
        query = """
        MATCH (l:Livre {id: $id})
        OPTIONAL MATCH (a:Auteur)-[:ECRIT_PAR]->(l)
        OPTIONAL MATCH (l)-[:APPARTIENT_A]->(c:Categorie)
        OPTIONAL MATCH (u:Utilisateur)-[n:NOTE]->(l)
        RETURN l.titre as titre,
               l.annee as annee,
               l.id as id,
               l.description as description,
               l.isbn as isbn,
               collect(DISTINCT a.nom) as auteurs,
               collect(DISTINCT c.nom) as categories,
               avg(n.score) as note_moyenne,
               count(n) as nombre_notes
        """
        result = graph.run(query, id=int(livre_id)).data()

        if not result:
            return render(request, "erreur.html", {"message": f"Livre avec ID {livre_id} non trouvé"})

        livre = result[0]

        from .neo4j import recommander_livres_par_auteur, recommander_livres_par_categorie

        recommandations_auteur = recommander_livres_par_auteur(livre_id, limit=5)
        recommandations_categories = recommander_livres_par_categorie(livre_id, limit=5)

        return render(request, "detail_livres.html", {
            "livre": livre,
            "recommandations_auteur": recommandations_auteur,
            "recommandations_categories": recommandations_categories,
        })

    except Exception as e:
        return render(request, "erreur.html", {"message": f"Erreur: {str(e)}"})



def rechercher_livres(request):
    if graph is None:
        paginator = Paginator([], 12)
        return render(request, "recherche.html", {
            "resultats": [],
            "query": "",
            "erreur": "Base de données indisponible",
            "page_obj": paginator.page(1),
            "total": 0,
            "sort": "pertinence",
            "direction": "asc",
            "per_page": 12,
        })

    query_term = request.GET.get('q', '').strip()
    sort = request.GET.get("sort", "pertinence")
    direction = request.GET.get("dir", "asc")

    try:
        per_page = int(request.GET.get("per_page", "12"))
    except ValueError:
        per_page = 12
    per_page = per_page if per_page in (9, 12, 24) else 12

    resultats = []

    if query_term:
        try:
            search_query = """
            MATCH (l:Livre)
            OPTIONAL MATCH (a:Auteur)-[:ECRIT_PAR]->(l)
            OPTIONAL MATCH (l)-[:APPARTIENT_A]->(c:Categorie)
            OPTIONAL MATCH (u:Utilisateur)-[n:NOTE]->(l)
            WITH l,
                 collect(DISTINCT a.nom) as auteurs,
                 collect(DISTINCT c.nom) as categories,
                 avg(n.score) as note_moyenne,
                 count(n) as nombre_notes
            WHERE toLower(l.titre) CONTAINS toLower($term)
               OR ANY(x IN auteurs WHERE toLower(x) CONTAINS toLower($term))
               OR ANY(y IN categories WHERE toLower(y) CONTAINS toLower($term))
            RETURN l.id as id,
                   l.titre as titre,
                   l.annee as annee,
                   l.description as description,
                   auteurs as auteurs,
                   categories as categories,
                   note_moyenne as note_moyenne,
                   nombre_notes as nombre_notes
            LIMIT 200
            """
            data = graph.run(search_query, term=query_term).data()

            for row in data:
                resultats.append({
                    "id": row.get("id"),
                    "titre": row.get("titre"),
                    "annee": row.get("annee"),
                    "description": row.get("description"),
                    "auteurs": [x for x in (row.get("auteurs") or []) if x],
                    "categories": [x for x in (row.get("categories") or []) if x],
                    "note_moyenne": row.get("note_moyenne"),
                    "nombre_notes": row.get("nombre_notes", 0),
                })

            if sort != "pertinence":
                key_map = {
                    "titre": lambda x: (x.get("titre") or "").lower(),
                    "annee": lambda x: (x.get("annee") or 0),
                    "note": lambda x: (x.get("note_moyenne") or 0),
                }
                key_fn = key_map.get(sort, key_map["titre"])
                reverse_sort = (direction == "desc")
                resultats = sorted(resultats, key=key_fn, reverse=reverse_sort)

        except Exception as e:
            paginator = Paginator([], 12)
            return render(request, "recherche.html", {
                "resultats": [],
                "query": query_term,
                "erreur": f"Erreur lors de la recherche: {str(e)}",
                "page_obj": paginator.page(1),
                "total": 0,
                "sort": sort,
                "direction": direction,
                "per_page": per_page,
            })

    paginator = Paginator(resultats, per_page)
    page_number = request.GET.get("page") or 1
    page_obj = paginator.get_page(page_number)

    return render(request, "recherche.html", {
        "resultats": resultats,
        "query": query_term,
        "erreur": None,
        "page_obj": page_obj,
        "total": len(resultats),
        "sort": sort,
        "direction": direction,
        "per_page": per_page,
    })


def suggestions_recherche(request):
    if graph is None:
        return JsonResponse({"suggestions": []})

    query = request.GET.get('q', '').lower().strip()
    suggestions = []

    if query:
        try:
            titre_query = """
            MATCH (l:Livre)
            WHERE toLower(l.titre) CONTAINS $query
            RETURN DISTINCT l.titre as suggestion, 'titre' as type
            LIMIT 5
            """
            auteur_query = """
            MATCH (a:Auteur)
            WHERE toLower(a.nom) CONTAINS $query
            RETURN DISTINCT a.nom as suggestion, 'auteur' as type
            LIMIT 5
            """
            titre_suggestions = graph.run(titre_query, query=query).data()
            auteur_suggestions = graph.run(auteur_query, query=query).data()
            suggestions = titre_suggestions + auteur_suggestions
        except Exception as e:
            print(f"Erreur suggestions: {e}")

    return JsonResponse({"suggestions": suggestions})


def recommandations_livre(request, livre_id):
    if graph is None:
        return render(request, "recommandations.html", {
            "livre_principal": None,
            "recommandations_categories": [],
            "recommandations_auteur": [],
            "erreur": "Neo4j non disponible"
        })

    try:
        from .neo4j import get_livre_by_id
        livre_principal = get_livre_by_id(livre_id)

        if not livre_principal:
            return render(request, "erreur.html", {"message": f"Livre avec ID {livre_id} non trouvé"})

        from .neo4j import (
            recommander_livres_par_categorie,
            recommander_livres_par_auteur,
            livres_les_mieux_notes
        )

        recommandations_categories = recommander_livres_par_categorie(livre_id)
        recommandations_auteur = recommander_livres_par_auteur(livre_id)
        livres_populaires = livres_les_mieux_notes(5)

        return render(request, "recommandations.html", {
            "livre_principal": livre_principal[0] if livre_principal else None,
            "recommandations_categories": recommandations_categories,
            "recommandations_auteur": recommandations_auteur,
            "livres_populaires": livres_populaires
        })

    except Exception as e:
        return render(request, "erreur.html", {"message": f"Erreur: {str(e)}"})


def page_recommandations(request):
    if graph is None:
        return render(request, "recommandations_accueil.html", {
            "livres_populaires": [],
            "livres_mieux_notes": [],
            "erreur": "Neo4j non disponible"
        })

    try:
        from .neo4j import livres_les_plus_populaires, livres_les_mieux_notes
        return render(request, "recommandations_accueil.html", {
            "livres_populaires": livres_les_plus_populaires(10),
            "livres_mieux_notes": livres_les_mieux_notes(10),
            "erreur": None
        })
    except Exception as e:
        return render(request, "erreur.html", {"message": f"Erreur: {str(e)}"})


# =========================
# ADMIN PANEL (CRUD) - protégé staff
# =========================
@staff_member_required
def admin_dashboard(request):
    return render(request, "admin/dashboard.html")


@staff_member_required
def admin_livres_list(request):
    livres = list_livres_admin(limit=500)
    return render(request, "admin/livres_list.html", {"livres": livres})


@staff_member_required
def admin_livre_create(request):
    if request.method == "POST":
        form = LivreForm(request.POST)
        if form.is_valid():
            livre_id = create_livre(form.cleaned_data)
            return redirect("admin_livre_update", livre_id=livre_id)
    else:
        form = LivreForm()
    return render(request, "admin/livre_form.html", {"form": form, "mode": "create"})


@staff_member_required
def admin_livre_update(request, livre_id: int):
    livre = get_livre_admin(livre_id)
    if not livre:
        raise Http404("Livre introuvable")

    if request.method == "POST":
        form = LivreForm(request.POST)
        if form.is_valid():
            update_livre(livre_id, form.cleaned_data)
            return redirect("admin_livres_list")
    else:
        form = LivreForm(initial={
            "titre": livre.get("titre", ""),
            "annee": livre.get("annee"),
            "isbn": livre.get("isbn", ""),
            "description": livre.get("description", ""),
            "auteurs": ", ".join(livre.get("auteurs", [])),
            "categories": ", ".join(livre.get("categories", [])),
        })

    return render(request, "admin/livre_form.html", {"form": form, "mode": "update", "livre": livre})


@staff_member_required
def admin_livre_delete(request, livre_id: int):
    livre = get_livre_admin(livre_id)
    if not livre:
        raise Http404("Livre introuvable")

    if request.method == "POST":
        delete_livre(livre_id)
        return redirect("admin_livres_list")

    return render(request, "admin/livre_delete.html", {"livre": livre})

from __future__ import annotations

from functools import wraps
from typing import Any, Dict, List, Optional

from py2neo import Graph

# =========================
# Connexion Neo4j (mode dégradé si KO)
# =========================
def _connect_graph() -> Optional[Graph]:
    try:
        g = Graph("bolt://localhost:7687", auth=("neo4j", "Livreslivres"))
        g.run("RETURN 1").evaluate()
        print("✅ Connexion Neo4j établie avec succès")
        return g
    except Exception as e:
        print(f"⚠️ Attention: Neo4j n'est pas disponible - {e}")
        print("⚠️ L'application fonctionnera en mode dégradé")
        return None


graph: Optional[Graph] = _connect_graph()


# =========================
# HELPERS
# =========================
def require_graph(default=None):
    """Décorateur: si Neo4j est KO => retourne default."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if graph is None:
                return default
            return fn(*args, **kwargs)
        return wrapper
    return deco


def run(query: str, **params):
    """Wrapper unique Cypher."""
    assert graph is not None
    return graph.run(query, **params)


def _split_csv(value: Optional[str]) -> List[str]:
    if not value:
        return []
    return [x.strip() for x in value.split(",") if x.strip()]


# =========================
# UTILISATEURS
# =========================
@require_graph(default=None)
def ajouter_utilisateur(utilisateur):
    """
    Ajoute un utilisateur à Neo4j (MERGE évite doublons).
    """
    q = """
    MERGE (u:Utilisateur {id: $id})
    SET u.nom = $nom,
        u.email = $email,
        u.date_inscription = $date_inscription
    RETURN u
    """
    rows = run(
        q,
        id=int(utilisateur.id),
        nom=getattr(utilisateur, "nom", None),
        email=getattr(utilisateur, "email", None),
        date_inscription=getattr(utilisateur, "date_inscription", None),
    ).data()
    return rows[0]["u"] if rows else None


# =========================
# LIVRES (legacy / compat)
# =========================
@require_graph(default=None)
def ajouter_livre(livre, auteur=None, categorie=None):
    """
    Ajoute/Met à jour un livre selon schéma:
      (Auteur)-[:ECRIT_PAR]->(Livre)
      (Livre)-[:APPARTIENT_A]->(Categorie)
    """
    livre_id = int(livre.id)

    # Upsert Livre
    q_livre = """
    MERGE (l:Livre {id:$id})
    SET l.titre = $titre,
        l.annee = $annee,
        l.description = $description,
        l.isbn = $isbn
    RETURN l
    """
    rows = run(
        q_livre,
        id=livre_id,
        titre=getattr(livre, "titre", None),
        annee=getattr(livre, "annee", None),
        description=getattr(livre, "description", None),
        isbn=getattr(livre, "isbn", None),
    ).data()
    l = rows[0]["l"] if rows else None

    # Auteur unique (si fourni): on remplace les anciennes relations vers ce livre
    if auteur:
        q_auteur = """
        MATCH (l:Livre {id:$livre_id})
        OPTIONAL MATCH (:Auteur)-[r:ECRIT_PAR]->(l)
        DELETE r
        WITH l
        MERGE (a:Auteur {id:$auteur_id})
        SET a.nom = $auteur_nom
        MERGE (a)-[:ECRIT_PAR]->(l)
        """
        run(
            q_auteur,
            livre_id=livre_id,
            auteur_id=int(auteur.id),
            auteur_nom=getattr(auteur, "nom", None),
        )

    # Catégorie (si fournie): MERGE relation sans doublon
    if categorie:
        q_cat = """
        MATCH (l:Livre {id:$livre_id})
        MERGE (c:Categorie {id:$cat_id})
        SET c.nom = $cat_nom
        MERGE (l)-[:APPARTIENT_A]->(c)
        """
        run(
            q_cat,
            livre_id=livre_id,
            cat_id=int(categorie.id),
            cat_nom=getattr(categorie, "nom", None),
        )

    return l


# =========================
# NOTES
# =========================
@require_graph(default=None)
def noter_livre(utilisateur, livre, score):
    """Ajoute / met à jour NOTE (Utilisateur)-[:NOTE]->(Livre)"""
    q = """
    MATCH (u:Utilisateur {id:$uid})
    MATCH (l:Livre {id:$lid})
    MERGE (u)-[n:NOTE]->(l)
    SET n.score = $score
    RETURN n
    """
    rows = run(q, uid=int(utilisateur.id), lid=int(livre.id), score=int(score)).data()
    return rows[0]["n"] if rows else None


# =========================
# GET LIVRE (utilisé page détail)
# =========================
@require_graph(default=None)
def get_livre_by_id(livre_id):
    q = """
    MATCH (l:Livre {id: $id})
    OPTIONAL MATCH (a:Auteur)-[:ECRIT_PAR]->(l)
    OPTIONAL MATCH (l)-[:APPARTIENT_A]->(c:Categorie)
    RETURN l.titre as titre,
           l.annee as annee,
           l.id as id,
           l.description as description,
           l.isbn as isbn,
           collect(DISTINCT a.nom) as auteurs,
           collect(DISTINCT c.nom) as categories
    """
    return run(q, id=int(livre_id)).data()


# =========================
# STATISTIQUES
# =========================
@require_graph(default={})
def get_statistiques():
    stats = {}
    stats["total_livres"] = run("MATCH (l:Livre) RETURN count(l) as c").evaluate() or 0
    stats["total_auteurs"] = run("MATCH (a:Auteur) RETURN count(a) as c").evaluate() or 0
    stats["total_utilisateurs"] = run("MATCH (u:Utilisateur) RETURN count(u) as c").evaluate() or 0

    stats["livres_par_annee"] = run("""
        MATCH (l:Livre)
        WHERE l.annee IS NOT NULL
        RETURN l.annee as annee, count(l) as count
        ORDER BY count DESC
        LIMIT 5
    """).data()
    return stats


# =========================
# RECOMMANDATIONS
# =========================
@require_graph(default=[])
def recommander_livres_par_categorie(livre_id, limit=5):
    q = """
    MATCH (livre:Livre {id: $id})-[:APPARTIENT_A]->(c:Categorie)
    MATCH (c)<-[:APPARTIENT_A]-(reco:Livre)
    WHERE reco.id <> $id
    WITH reco, count(c) as categories_en_commun
    OPTIONAL MATCH (a:Auteur)-[:ECRIT_PAR]->(reco)
    RETURN reco.id as id,
           reco.titre as titre,
           reco.annee as annee,
           collect(DISTINCT a.nom) as auteurs,
           categories_en_commun as score
    ORDER BY categories_en_commun DESC, reco.titre
    LIMIT $limit
    """
    return run(q, id=int(livre_id), limit=int(limit)).data()


@require_graph(default=[])
def recommander_livres_par_auteur(livre_id, limit=5):
    q = """
    MATCH (a:Auteur)-[:ECRIT_PAR]->(livre:Livre {id: $id})
    MATCH (a)-[:ECRIT_PAR]->(reco:Livre)
    WHERE reco.id <> $id
    OPTIONAL MATCH (reco)-[:APPARTIENT_A]->(c:Categorie)
    RETURN reco.id as id,
           reco.titre as titre,
           reco.annee as annee,
           collect(DISTINCT c.nom) as categories,
           a.nom as auteur,
           1 as score
    ORDER BY reco.annee DESC
    LIMIT $limit
    """
    return run(q, id=int(livre_id), limit=int(limit)).data()


@require_graph(default=[])
def recommander_livres_par_notes_utilisateur(utilisateur_id, limit=10):
    q = """
    MATCH (u:Utilisateur {id: $user_id})-[n:NOTE]->(livreAime:Livre)
    WHERE n.score >= 4

    MATCH (livreAime)-[:APPARTIENT_A]->(categorie:Categorie)
    MATCH (categorie)<-[:APPARTIENT_A]-(reco:Livre)
    WHERE NOT EXISTS((u)-[:NOTE]->(reco))

    WITH u, reco, collect(DISTINCT categorie) as cats

    OPTIONAL MATCH (reco)-[:APPARTIENT_A]->(cc:Categorie)
    WHERE cc IN cats

    OPTIONAL MATCH (reco)<-[note:NOTE]-(:Utilisateur)

    WITH reco,
         count(DISTINCT cc) as categories_communes,
         avg(note.score) as note_moyenne

    OPTIONAL MATCH (a:Auteur)-[:ECRIT_PAR]->(reco)
    OPTIONAL MATCH (reco)-[:APPARTIENT_A]->(c:Categorie)

    RETURN reco.id as id,
           reco.titre as titre,
           reco.annee as annee,
           collect(DISTINCT a.nom) as auteurs,
           collect(DISTINCT c.nom) as categories,
           note_moyenne,
           categories_communes as score_categories,
           COALESCE(note_moyenne, 3) * categories_communes as score_final
    ORDER BY score_final DESC
    LIMIT $limit
    """
    return run(q, user_id=int(utilisateur_id), limit=int(limit)).data()


@require_graph(default=[])
def livres_les_mieux_notes(limit=10):
    q = """
    MATCH (l:Livre)<-[n:NOTE]-(:Utilisateur)
    WITH l, avg(n.score) as moyenne_notes, count(n) as nombre_notes
    WHERE nombre_notes >= 2
    OPTIONAL MATCH (a:Auteur)-[:ECRIT_PAR]->(l)
    OPTIONAL MATCH (l)-[:APPARTIENT_A]->(c:Categorie)
    RETURN l.id as id,
           l.titre as titre,
           l.annee as annee,
           moyenne_notes as note_moyenne,
           nombre_notes,
           collect(DISTINCT a.nom) as auteurs,
           collect(DISTINCT c.nom) as categories
    ORDER BY moyenne_notes DESC, nombre_notes DESC
    LIMIT $limit
    """
    return run(q, limit=int(limit)).data()


@require_graph(default=[])
def livres_les_plus_populaires(limit=10):
    q = """
    MATCH (l:Livre)<-[n:NOTE]-(:Utilisateur)
    WITH l, count(n) as nombre_notes, avg(n.score) as moyenne_notes
    OPTIONAL MATCH (a:Auteur)-[:ECRIT_PAR]->(l)
    OPTIONAL MATCH (l)-[:APPARTIENT_A]->(c:Categorie)
    RETURN l.id as id,
           l.titre as titre,
           l.annee as annee,
           nombre_notes,
           moyenne_notes,
           collect(DISTINCT a.nom) as auteurs,
           collect(DISTINCT c.nom) as categories
    ORDER BY nombre_notes DESC, moyenne_notes DESC
    LIMIT $limit
    """
    return run(q, limit=int(limit)).data()


# =========================
# ADMIN CRUD (Livre)
# =========================
@require_graph(default=None)
def next_livre_id():
    q = "MATCH (l:Livre) RETURN coalesce(max(l.id), 0) + 1 AS next_id"
    return run(q).evaluate()


@require_graph(default=[])
def list_livres_admin(limit=500):
    q = "MATCH (l:Livre) RETURN l ORDER BY l.id DESC LIMIT $limit"
    return [dict(r["l"]) for r in run(q, limit=int(limit))]


@require_graph(default=None)
def get_livre_admin(livre_id: int):
    q = """
    MATCH (l:Livre {id:$id})
    OPTIONAL MATCH (a:Auteur)-[:ECRIT_PAR]->(l)
    OPTIONAL MATCH (l)-[:APPARTIENT_A]->(c:Categorie)
    RETURN l,
           collect(DISTINCT a.nom) AS auteurs,
           collect(DISTINCT c.nom) AS categories
    """
    rows = run(q, id=int(livre_id)).data()
    if not rows:
        return None
    row = rows[0]
    livre = dict(row["l"])
    livre["auteurs"] = [a for a in row["auteurs"] if a]
    livre["categories"] = [c for c in row["categories"] if c]
    return livre


@require_graph(default=None)
def create_livre(data: Dict[str, Any]):
    """
    Optimisé: 1 CREATE + UNWIND auteurs/catégories (moins de requêtes).
    """
    livre_id = int(next_livre_id())
    auteurs = _split_csv(data.get("auteurs"))
    categories = _split_csv(data.get("categories"))

    q = """
    CREATE (l:Livre {
      id:$id,
      titre:$titre,
      annee:$annee,
      isbn:$isbn,
      description:$description
    })

    WITH l
    UNWIND $auteurs AS nomA
      MERGE (a:Auteur {nom: nomA})
      MERGE (a)-[:ECRIT_PAR]->(l)

    WITH l
    UNWIND $categories AS nomC
      MERGE (c:Categorie {nom: nomC})
      MERGE (l)-[:APPARTIENT_A]->(c)

    RETURN l.id AS id
    """
    return run(
        q,
        id=livre_id,
        titre=data["titre"],
        annee=data.get("annee"),
        isbn=data.get("isbn"),
        description=data.get("description"),
        auteurs=auteurs,
        categories=categories,
    ).evaluate()


@require_graph(default=None)
def update_livre(livre_id: int, data: Dict[str, Any]):
    """
    Optimisé: update + reset relations + UNWIND.
    """
    auteurs = _split_csv(data.get("auteurs"))
    categories = _split_csv(data.get("categories"))

    q = """
    MATCH (l:Livre {id:$id})
    SET l.titre=$titre,
        l.annee=$annee,
        l.isbn=$isbn,
        l.description=$description

    WITH l
    OPTIONAL MATCH (:Auteur)-[ra:ECRIT_PAR]->(l)
    DELETE ra

    WITH l
    OPTIONAL MATCH (l)-[rc:APPARTIENT_A]->(:Categorie)
    DELETE rc

    WITH l
    UNWIND $auteurs AS nomA
      MERGE (a:Auteur {nom: nomA})
      MERGE (a)-[:ECRIT_PAR]->(l)

    WITH l
    UNWIND $categories AS nomC
      MERGE (c:Categorie {nom: nomC})
      MERGE (l)-[:APPARTIENT_A]->(c)
    """
    run(
        q,
        id=int(livre_id),
        titre=data["titre"],
        annee=data.get("annee"),
        isbn=data.get("isbn"),
        description=data.get("description"),
        auteurs=auteurs,
        categories=categories,
    )


@require_graph(default=None)
def delete_livre(livre_id: int):
    run("MATCH (l:Livre {id:$id}) DETACH DELETE l", id=int(livre_id))

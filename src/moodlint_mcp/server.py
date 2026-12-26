"""MCP server exposing moodlint: list/search Moodle IP Paris courses and download documents.

Read-only. CAS credentials are loaded from `.env` (see :mod:`moodlint_mcp.auth`).
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from moodlint import CourseContent, Document, DownloadResult, MoodleClient, MoodleError, SessionExpiredError

from . import settings
from .auth import MoodleSession

logger = logging.getLogger("moodlint_mcp")

Classification = Literal["all", "inprogress", "future", "past", "favourites", "hidden", "allincludinghidden"]

server = MCPServer(
    name="moodlint",
    title="Moodle IP Paris",
    instructions=(
        "Accès en lecture seule au Moodle IP Paris (moodle.ip-paris.fr) de l'utilisateur : "
        "lister/chercher ses cours, voir leurs sections et activités, lister et télécharger "
        "les documents (fichiers et dossiers). Les quiz, devoirs, forums et notes ne sont jamais ouverts.\n"
        "Authentification : gérée automatiquement via le fichier `.env` (variables `LOGIN` et `PASSWORD`). "
        "Si les identifiants manquent ou échouent, indiquer à l'utilisateur de vérifier son `.env` ; "
        "ne JAMAIS demander son mot de passe dans la conversation.\n"
        "Les ids de cours viennent de `list_courses`, les numéros de section et ids de modules de `get_course`."
    ),
)
session = MoodleSession()

READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
WRITES_LOCAL = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=True)


# -- serialisation --------------------------------------------------------------


def _date(d: datetime | None) -> str | None:
    return d.date().isoformat() if d else None


def _doc(d: Document) -> dict[str, Any]:
    out: dict[str, Any] = {
        "module_id": d.module_id,
        "name": d.module_name,
        "kind": d.kind,
        "section": d.section_number,
        "section_title": d.section_title,
    }
    if d.kind == "folder":
        out["file"] = d.subpath
    elif d.filename:
        out["file"] = d.filename
    return out


def _dest(dest: str | None) -> Path:
    if not dest:
        return settings.DOWNLOAD_DIR
    p = Path(dest).expanduser()
    return p if p.is_absolute() else settings.DOWNLOAD_DIR / p


def _summarise(course_id: int, name: str, course_dir: Path, results: list[DownloadResult]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    files: list[dict[str, Any]] = []
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
        if r.status != "skipped":
            entry: dict[str, Any] = {"status": r.status, "name": r.document.filename or r.document.module_name}
            if r.path:
                entry["path"] = str(r.path)
            if r.error:
                entry["error"] = r.error
            files.append(entry)
    return {"course_id": course_id, "course": name, "directory": str(course_dir),
            "counts": counts, "changed_or_failed": files}


# -- auth -----------------------------------------------------------------------


@server.tool(annotations=READ_ONLY)
def auth_status() -> dict[str, Any]:
    """Vérifie si une session Moodle valide existe et si les identifiants `.env` sont configurés."""
    session.drop()  # re-check against Moodle rather than trusting the cached client
    ok = session.is_logged_in()
    has_creds = session.has_credentials()
    if ok:
        hint = None
    elif has_creds:
        hint = "Session expirée : reconnexion automatique via `.env` au prochain appel (ou appeler `login`)."
    else:
        hint = f"Renseigner `LOGIN` et `PASSWORD` dans `{settings.ENV_FILE}`."
    return {
        "logged_in": ok,
        "credentials_configured": has_creds,
        "env_file": str(settings.ENV_FILE),
        "session_file": str(settings.SESSION_FILE),
        "institution": settings.INSTITUTION,
        "download_dir": str(settings.DOWNLOAD_DIR),
        "hint": hint,
    }


@server.tool(annotations=WRITES_LOCAL)
def login() -> str:
    """Force une nouvelle connexion CAS à Moodle IP Paris en utilisant `LOGIN` et `PASSWORD` du `.env`."""
    session.client(force_login=True)
    return "Connecté à Moodle IP Paris."


@server.tool(annotations=ToolAnnotations(destructiveHint=True, idempotentHint=True, openWorldHint=False))
def logout() -> str:
    """Oublie la session Moodle enregistrée (les cookies). La prochaine action redemandera une connexion."""
    session.drop()
    if settings.SESSION_FILE.exists():
        settings.SESSION_FILE.unlink()
        return "Session supprimée."
    return "Aucune session enregistrée."


# -- courses --------------------------------------------------------------------


@server.tool(annotations=READ_ONLY)
def list_courses(classification: Classification = "all", search: str | None = None) -> list[dict[str, Any]]:
    """Liste les cours de l'utilisateur (page « Mes cours »).

    Args:
        classification: all, inprogress (en cours), future, past (passés), favourites, hidden, allincludinghidden.
        search: texte à chercher dans les cours (recherche Moodle), combinable avec classification.
    """
    courses = session.run(lambda m: m.list_courses(classification, search=search))
    return [
        {"id": c.id, "name": c.fullname, "shortname": c.shortname, "category": c.category,
         "start": _date(c.start), "end": _date(c.end), "favourite": c.favourite,
         "hidden": c.hidden, "progress": c.progress, "url": c.url}
        for c in courses
    ]


@server.tool(annotations=READ_ONLY)
def get_course(course_id: int, include_labels: bool = False) -> dict[str, Any]:
    """Structure d'un cours : ses sections et leurs activités (fichiers, dossiers, quiz, devoirs...).

    `is_document` indique ce qui peut être téléchargé (fichiers et dossiers accessibles).

    Args:
        course_id: id du cours (voir list_courses).
        include_labels: inclure les « étiquettes » (texte affiché dans la page), ignorées par défaut.
    """
    content: CourseContent = session.run(lambda m: m.get_course(course_id))
    return {
        "id": content.id,
        "name": content.name,
        "url": content.url,
        "sections": [
            {
                "number": s.number,
                "title": s.title,
                "visible": s.visible,
                "modules": [
                    {"id": mod.id, "name": mod.name, "type": mod.modname, "type_label": mod.label,
                     "is_document": mod.is_document, "available": mod.available, "url": mod.url}
                    for mod in s.modules
                    if include_labels or mod.modname != "label"
                ],
            }
            for s in content.sections
        ],
    }


@server.tool(annotations=READ_ONLY)
def list_documents(course_id: int, sections: list[int] | None = None) -> list[dict[str, Any]]:
    """Liste les documents téléchargeables d'un cours (fichiers, et contenu des dossiers).

    Args:
        course_id: id du cours.
        sections: ne garder que ces numéros de section (voir get_course).
    """
    docs = session.run(lambda m: m.list_documents(course_id, sections=sections))
    return [_doc(d) for d in docs]


# -- downloads ------------------------------------------------------------------


@server.tool(annotations=WRITES_LOCAL)
def download_courses(
    course_ids: list[int] | None = None,
    classification: Classification | None = None,
    search: str | None = None,
    sections: list[int] | None = None,
    update: bool = False,
    dest: str | None = None,
) -> dict[str, Any]:
    """Télécharge les documents d'un ou plusieurs cours sur l'ordinateur de l'utilisateur.

    Arborescence : `<dest>/<cours> [id]/<NN - section>/<fichier>`. Seuls les nouveaux documents
    sont téléchargés (un manifeste `.moodlint.json` mémorise ce qui l'a déjà été).
    Donner au moins un de : course_ids, classification, search.

    Args:
        course_ids: ids des cours à télécharger.
        classification: télécharger tous les cours de cette liste (ex. inprogress).
        search: télécharger tous les cours correspondant à cette recherche.
        sections: ne télécharger que ces numéros de section.
        update: revérifier aussi les fichiers déjà téléchargés et récupérer ceux que l'enseignant a remplacés.
        dest: dossier de destination (relatif au dossier de téléchargement par défaut, ou absolu).
    """
    if not course_ids and classification is None and not search:
        raise ToolError("Donner course_ids, classification ou search.")
    root = _dest(dest)

    def work(m: MoodleClient) -> dict[str, Any]:
        ids = list(course_ids or [])
        if classification is not None or search:
            ids += [c.id for c in m.list_courses(classification or "all", search=search) if c.id not in ids]
        courses, totals = [], {}
        for cid in ids:
            try:
                results = m.download_course(cid, root, sections=sections, update=update)
            except SessionExpiredError:
                raise
            except MoodleError as e:
                courses.append({"course_id": cid, "error": str(e)})
                continue
            summary = _summarise(cid, m.course_name(cid), m.course_dir(root, cid), results)
            for k, v in summary["counts"].items():
                totals[k] = totals.get(k, 0) + v
            courses.append(summary)
        return {"destination": str(root), "totals": totals, "courses": courses}

    return session.run(work)


@server.tool(annotations=WRITES_LOCAL)
def download_documents(
    course_id: int,
    module_ids: list[int],
    update: bool = False,
    dest: str | None = None,
) -> dict[str, Any]:
    """Télécharge seulement certains documents d'un cours (fichiers ou dossiers entiers).

    Renvoie le chemin local de chaque fichier, que l'on peut ensuite ouvrir/lire.

    Args:
        course_id: id du cours.
        module_ids: ids des modules (voir get_course ou list_documents).
        update: re-télécharger si l'enseignant a remplacé le fichier.
        dest: dossier de destination (relatif au dossier de téléchargement par défaut, ou absolu).
    """
    root = _dest(dest)
    wanted = set(module_ids)

    def work(m: MoodleClient) -> dict[str, Any]:
        content = m.get_course(course_id)
        docs = [d for d in m.list_documents(_only(content, wanted)) if d.module_id in wanted]
        if not docs:
            raise ToolError("Aucun document téléchargeable parmi ces modules (voir get_course : is_document).")
        course_dir = m.course_dir(root, course_id)
        results = m.download_documents(docs, course_dir, update=update)
        return {
            "course": content.name,
            "directory": str(course_dir),
            "files": [
                {"status": r.status, "name": r.document.filename or r.document.module_name,
                 "module_id": r.document.module_id, "path": str(r.path) if r.path else None,
                 **({"error": r.error} if r.error else {})}
                for r in results
            ],
        }

    return session.run(work)


def _only(content: CourseContent, module_ids: set[int]) -> CourseContent:
    """Copy of ``content`` keeping only these modules, so only their folders get listed."""
    from dataclasses import replace

    return replace(content, sections=[
        replace(s, modules=[mod for mod in s.modules if mod.id in module_ids]) for s in content.sections
    ])


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def list_downloaded(course_id: int | None = None, dest: str | None = None) -> list[dict[str, Any]]:
    """Liste les fichiers déjà téléchargés localement (sans contacter Moodle).

    Args:
        course_id: ne garder que ce cours.
        dest: dossier de téléchargement (par défaut celui configuré).
    """
    import json

    root = _dest(dest)
    out = []
    for manifest in sorted(root.glob("*/.moodlint.json")):
        name = manifest.parent.name
        if course_id is not None and not name.endswith(f"[{course_id}]"):
            continue
        try:
            entries = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({
            "course": name,
            "directory": str(manifest.parent),
            "files": [str(manifest.parent / e["path"]) for e in entries.values()],
        })
    return out


def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")  # stderr
    server.run("stdio")

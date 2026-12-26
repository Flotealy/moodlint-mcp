# moodlint-mcp

Serveur MCP local pour **Moodle IP Paris**, basé sur
[`moodlint`](https://github.com/INT-Scripts/int-libraries/tree/main/packages/moodlint). Il est en
lecture seule : il liste et cherche les cours, montre leurs sections et
télécharge les documents. Il n'ouvre jamais les quiz, devoirs, forums ni les notes.

## Authentification (`.env`)

L'authentification CAS se fait uniquement via un fichier `.env` à la racine du projet (ignoré par git) :

```bash
cp .env.example .env
```

Renseignez ensuite vos identifiants CAS dans `.env` :

```dotenv
LOGIN=votre_identifiant_cas
PASSWORD=votre_mot_de_passe_cas
```

- Les cookies de session sont mis en cache dans `~/.moodlint/session.json` pour éviter de repasser par le CAS à chaque appel.
- Quand la session expire, le serveur tente d'abord le SSO silencieux, puis se reconnecte automatiquement via `LOGIN`/`PASSWORD` du `.env`.
- Vous pouvez aussi gérer la session depuis le terminal :

```bash
uv run --directory /chemin/vers/moodlint-mcp moodlint-mcp login
uv run --directory /chemin/vers/moodlint-mcp moodlint-mcp status
uv run --directory /chemin/vers/moodlint-mcp moodlint-mcp logout
```

## Outils exposés

| Outil | Rôle |
| :--- | :--- |
| `auth_status` | vérifie si la session est valide et si `.env` est configuré |
| `login` / `logout` | force une reconnexion CAS via `.env` / oublie la session enregistrée |
| `list_courses` | « Mes cours » : `classification` (all, inprogress, future, past, favourites, hidden) + `search` |
| `get_course` | sections et activités d'un cours (`is_document` = téléchargeable) |
| `list_documents` | documents d'un cours (contenu des dossiers inclus), filtrable par section |
| `download_courses` | télécharge un ou plusieurs cours (ids, classification ou recherche) ; seuls les nouveaux fichiers sont récupérés, sauf avec `update` |
| `download_documents` | télécharge des modules précis et renvoie les chemins locaux |
| `list_downloaded` | fichiers déjà présents localement (sans requête Moodle) |

Les fichiers sont rangés comme avec le CLI `moodlint` :
`~/Moodle/<cours> [id]/<NN - section>/<fichier>`.

## Installation

```bash
cd /chemin/vers/moodlint-mcp
uv sync
```

`moodlint` (et `casint`) sont installés depuis le dépôt GitHub
[`INT-Scripts/int-libraries`](https://github.com/INT-Scripts/int-libraries)
(voir `[tool.uv.sources]` dans `pyproject.toml`).

### Claude Code

```bash
claude mcp add moodlint -s user -- uv run --directory /chemin/vers/moodlint-mcp moodlint-mcp
```

### Claude Desktop (`%APPDATA%\Claude\claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "moodlint": {
      "command": "uv",
      "args": ["run", "--directory", "/chemin/vers/moodlint-mcp", "moodlint-mcp"]
    }
  }
}
```

### Gemini CLI (`~/.gemini/settings.json`)

```json
{
  "mcpServers": {
    "moodlint": {
      "command": "uv",
      "args": ["run", "--directory", "/chemin/vers/moodlint-mcp", "moodlint-mcp"]
    }
  }
}
```

## Options (variables d'environnement ou `.env`, toutes facultatives)

| Variable | Défaut |
| :--- | :--- |
| `MOODLINT_ENV_FILE` | `<projet>/.env` (repli sur `~/.moodlint/.env`) |
| `MOODLINT_DOWNLOAD_DIR` | `~/Moodle` |
| `MOODLINT_SESSION` | `~/.moodlint/session.json` (partagé avec le CLI `moodlint`) |
| `MOODLINT_INSTITUTION` | `Télécom SudParis` |
| `MOODLINT_DELAY` | `1.0` s entre deux requêtes (min 0.3) |

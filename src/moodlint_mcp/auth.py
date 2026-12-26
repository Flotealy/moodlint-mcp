"""Keeps one logged-in MoodleClient for the MCP server using `.env` CAS credentials.

The server first tries to resume the saved session cookies in ``SESSION_FILE``
(avoiding unnecessary CAS hits). When the session is missing or expired, it
automatically logs back in using ``LOGIN`` and ``PASSWORD`` from ``.env``.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Callable, TypeVar

from mcp.server.mcpserver.exceptions import ToolError
from moodlint import MoodleClient, MoodleError, SessionExpiredError

from . import settings

logger = logging.getLogger("moodlint_mcp")
T = TypeVar("T")


class MoodleSession:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._client: MoodleClient | None = None

    # -- credentials ----------------------------------------------------------

    @staticmethod
    def _credentials() -> tuple[str | None, str | None]:
        settings.load_env(override=True)
        return os.getenv("LOGIN") or None, os.getenv("PASSWORD") or None

    def has_credentials(self) -> bool:
        username, password = self._credentials()
        return bool(username and password)

    # -- client lifecycle -----------------------------------------------------

    def _resume(self) -> MoodleClient | None:
        if not settings.SESSION_FILE.exists():
            return None
        client = MoodleClient(institution=settings.INSTITUTION, delay=settings.DELAY)
        try:
            if client.resume_session(settings.SESSION_FILE):
                return client
        except Exception as e:  # network down, Moodle error page...
            logger.warning("Could not resume the session: %s", e)
        client.close()
        return None

    def _login_from_env(self) -> MoodleClient:
        username, password = self._credentials()
        if not username or not password:
            raise ToolError(
                f"Identifiants CAS manquants. Renseigner LOGIN et PASSWORD dans {settings.ENV_FILE}. "
                "Ne jamais demander le mot de passe dans la conversation."
            )
        logger.info("Logging in to Moodle IP Paris via CAS (.env)")
        client = MoodleClient(institution=settings.INSTITUTION, delay=settings.DELAY)
        try:
            client.login(username, password)
            client.save_session(settings.SESSION_FILE)
        except Exception as e:
            client.close()
            raise ToolError(
                f"Échec de la connexion CAS avec les identifiants de {settings.ENV_FILE} : {e}"
            ) from e
        return client

    def drop(self) -> None:
        with self._lock:
            if self._client:
                self._client.close()
            self._client = None

    def client(self, *, force_login: bool = False) -> MoodleClient:
        """Return a logged-in client, resuming saved cookies or logging in via `.env`."""
        with self._lock:
            if not force_login and self._client is not None:
                return self._client
            if force_login:
                self.drop()
            else:
                self._client = self._resume()
                if self._client is not None:
                    return self._client
            self._client = self._login_from_env()
            return self._client

    def run(self, fn: Callable[[MoodleClient], T]) -> T:
        """Call ``fn(client)``; on an expired session, log in again via `.env` and retry once."""
        with self._lock:
            try:
                return fn(self.client())
            except SessionExpiredError:
                logger.info("Moodle session expired; re-authenticating via .env")
                return fn(self.client(force_login=True))

    def is_logged_in(self) -> bool:
        with self._lock:
            if self._client is not None:
                return True
            client = self._resume()
            if client is None:
                return False
            self._client = client
            return True

"""Exceptions raised by :mod:`aioecosmart`.

Every failure the API can produce arrives as one of these. They all inherit
:class:`EcosmartError`, so a caller that only wants "did it work" can catch that one.

A service behind the API being unavailable (``502`` or ``503``, with a body such as
``{"status":"UNAVAILABLE"}`` or a ``code`` of ``KEYS_UNAVAILABLE`` or ``UPSTREAM``) is
the base :class:`EcosmartError` with ``status`` set. Retrying later is reasonable.

Note what is *not* an error: a stale spot price, an empty forecast and empty
cheap/dear window lists are all valid ``200`` responses with the emptiness described
in the body. Availability logic belongs in the caller, not in an exception handler.
"""

from __future__ import annotations


class EcosmartError(Exception):
    """Base class for every error this library raises.

    Args:
        message: Human-readable description. Where the API supplied one, this is it.
        status: HTTP status code, when the failure came from a response.
        code: The machine-readable ``code`` from the error body, when there was one.
    """

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


class EcosmartConnectionError(EcosmartError):
    """The request never produced a usable response.

    Raised for network failures, timeouts, and responses whose body is not JSON
    (a proxy error page, for instance). Retrying later is reasonable.
    """


class EcosmartAuthError(EcosmartError):
    """``401 UNAUTHORIZED`` -- the key is missing, unknown, or revoked.

    The API deliberately does not distinguish those three. Minting a new key in the
    Ecosmart app revokes the previous one, so this is also what a rotated key looks
    like.
    """


class EcosmartIcpNotInScopeError(EcosmartError):
    """``403 ICP_NOT_IN_SCOPE`` -- this key does not carry that ICP.

    By design this is indistinguishable from an ICP that does not exist: the API will
    not confirm the existence of a connection point the key has no claim to.
    """


class EcosmartMissingScopeError(EcosmartError):
    """``403 SCOPE_MISSING`` -- the key was not made with the scope this read needs.

    Scopes are chosen when a key is made, so the remedy is a new key with that scope
    ticked. This is not an :class:`EcosmartIcpNotInScopeError`.

    Attributes:
        scope: The scope that is missing, such as ``usage``. ``None`` if the server did
            not name it.
    """

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        code: str | None = None,
        scope: str | None = None,
    ) -> None:
        super().__init__(message, status=status, code=code)
        self.scope = scope


class EcosmartNotFoundError(EcosmartError):
    """``404`` -- nothing there for this key.

    The account reads answer an ICP the key does not list this way, exactly as they
    answer one that does not exist. (:meth:`~aioecosmart.client.EcosmartClient.icp`
    answers ``403`` and raises :class:`EcosmartIcpNotInScopeError`.)
    """


class EcosmartUnknownPocError(EcosmartNotFoundError):
    """``404 UNKNOWN_POC`` -- no such grid exit point."""


class EcosmartInvalidRangeError(EcosmartError):
    """``400`` -- the server refused the request's parameters.

    ``code`` is ``INVALID_RANGE`` on the price routes (``from`` after ``to``, or more
    than 62 days of final prices) and ``BAD_REQUEST`` on the account reads (usage is
    limited to 31 days by half hour and 400 days by day).
    """


class EcosmartRateLimitError(EcosmartError):
    """``429 RATE_LIMITED`` -- this key's per-minute budget is spent.

    Attributes:
        retry_after: Whole seconds to wait, from the ``Retry-After`` header. ``None``
            when the header was absent or not an integer -- back off on your own
            schedule in that case. This library never retries by itself.
    """

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        code: str | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message, status=status, code=code)
        self.retry_after = retry_after

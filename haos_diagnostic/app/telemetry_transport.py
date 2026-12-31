"""Outbound-only GitHub transport for already allow-listed telemetry bytes."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import http.client
import json
import os
import re
import ssl
import stat
import urllib.error
import urllib.request

REPO = "celienbr/Surplus-PV-Telemetry"
ORIGIN = "https://api.github.com/repos/" + REPO
MAX_USB = 2 * 1024 * 1024
MAX_CSV = 256 * 1024
MAX_LATEST = 16 * 1024
MAX_RESPONSE = 256 * 1024
MAX_REPORTED_REPO_KIB = 100 * 1024
TIMEOUT = 10
_SHA = re.compile(r"[a-f0-9]{40}")
_PAT = re.compile(rb"github_pat_[A-Za-z0-9_]{25,255}")


class PublishError(Exception):
    """Only a controlled local code and retry classification, never raw HTTP."""
    def __init__(self, code: str, retryable: bool = False):
        self.code = code
        self.retryable = retryable
        super().__init__(code)


def _fail_constant(_):
    raise ValueError("not JSON")


@dataclass(frozen=True)
class Batch:
    """A canonical, already filtered batch. Produce and replay in UTC order."""
    at: datetime
    latest: bytes
    csv: bytes

    def __post_init__(self):
        if (not isinstance(self.at, datetime) or self.at.utcoffset() != timedelta(0)
                or not 2000 <= self.at.year <= 2099 or self.at.microsecond != 0):
            raise PublishError("invalid_utc_timestamp")
        if (not isinstance(self.latest, bytes) or not 0 < len(self.latest) <= MAX_LATEST
                or not isinstance(self.csv, bytes) or not 0 < len(self.csv) <= MAX_CSV):
            raise PublishError("invalid_batch_size")
        try:
            data = json.loads(self.latest.decode("utf-8"), parse_constant=_fail_constant)
            csv_text = self.csv.decode("utf-8")
        except (ValueError, RecursionError):
            raise PublishError("invalid_batch_encoding") from None
        if not isinstance(data, dict) or not csv_text.endswith("\n") or "\0" in csv_text:
            raise PublishError("invalid_batch_format")

    @property
    def branch(self):
        return self.at.strftime("telemetry-%Y-%m")

    @property
    def csv_path(self):
        h1 = hashlib.sha256(self.csv).digest()
        h2 = hashlib.sha256(self.latest).digest()
        batch_id = hashlib.sha256(h1 + h2).hexdigest()
        return self.at.strftime("history/%Y-%m-%d/%H%M%S-") + batch_id + ".csv"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def _read_token(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as token_file:
            info = os.fstat(token_file.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                    or info.st_uid != os.geteuid() or info.st_nlink != 1 or info.st_size > 512):
                raise PublishError("unsafe_local_credential")
            token = token_file.read(513).strip()
    except (OSError, TypeError):
        raise PublishError("local_credential_unavailable") from None
    if not _PAT.fullmatch(token):
        raise PublishError("local_credential_format")
    return token


def _sha(value):
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise PublishError("unexpected_github_metadata")
    return value


def _obj(item, key):
    value = item.get(key) if isinstance(item, dict) else None
    if not isinstance(value, dict):
        raise PublishError("unexpected_github_metadata")
    return value


def _get_sha(obj, key="sha"):
    return _sha(obj.get(key) if isinstance(obj, dict) else None)


def _entry(path, raw):
    return {"path": path, "mode": "100644", "type": "blob", "content": raw.decode("utf-8")}


def _checksum(raw, name):
    return (hashlib.sha256(raw).hexdigest() + "  " + name + "\n").encode("ascii")


class Publisher:
    """Single FIFO writer. No retries here: retain immutable batches locally."""
    def __init__(self, token_path, enabled=False):
        self._token_path = token_path
        self._enabled = enabled is True
        self._open = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), _NoRedirect(),
            urllib.request.HTTPSHandler(context=ssl.create_default_context()),
        ).open

    def _request(self, token, method, path, payload=None, missing=False):
        body = None if payload is None else json.dumps(payload, allow_nan=False).encode("utf-8")
        request = urllib.request.Request(ORIGIN + path, method=method, data=body, headers={
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "Authorization": "Bearer " + token.decode("ascii"),
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "surplus-pv-telemetry/1",
        })
        try:
            with self._open(request, timeout=TIMEOUT) as response:
                raw = response.read(MAX_RESPONSE + 1)
        except urllib.error.HTTPError as exc:
            exc.close()  # Never read/store its body, headers or message.
            status = exc.code
            if missing and status == 404:
                return None
            if status in (401, 403, 404):
                raise PublishError(f"github_access_{status}") from None
            if 300 <= status < 400:
                raise PublishError("github_redirect_refused") from None
            if status in (408, 409, 429) or 500 <= status <= 599:
                raise PublishError(f"github_temporary_{status}", True) from None
            raise PublishError("github_request_rejected") from None
        except (OSError, http.client.HTTPException):
            raise PublishError("github_unavailable", True) from None
        if len(raw) > MAX_RESPONSE:
            raise PublishError("github_response_too_large")
        try:
            result = json.loads(raw)
        except (ValueError, RecursionError):
            raise PublishError("unexpected_github_metadata") from None
        if not isinstance(result, dict):
            raise PublishError("unexpected_github_metadata")
        return result

    def publish(self, batch: Batch, *, usb_document=None) -> str:
        if not self._enabled:
            raise PublishError("publish_disabled")
        if not isinstance(batch, Batch):
            raise PublishError("invalid_batch")
        usb_env=usb_raw=None
        if usb_document is not None:
            if not isinstance(usb_document,bytes) or len(usb_document)>MAX_USB:raise PublishError('invalid_batch_size')
            from .simulation.usb_export import _unpack_verified
            usb_env,usb_raw=_unpack_verified(usb_document)
        token = _read_token(self._token_path)
        if token in batch.latest or token in batch.csv or _PAT.search(batch.latest) or _PAT.search(batch.csv) or (usb_document is not None and (token in usb_document or token in usb_raw or _PAT.search(usb_document) or _PAT.search(usb_raw))):
            raise PublishError("credential_in_payload")
        repo = self._request(token, "GET", "")
        if (repo.get("full_name") != REPO or repo.get("private") is not True
                or repo.get("visibility") != "private" or repo.get("fork") is not False
                or repo.get("archived") is not False):
            raise PublishError("github_repository_policy")
        size = repo.get("size")
        if type(size) is not int or not 0 <= size < MAX_REPORTED_REPO_KIB:
            raise PublishError("github_reported_size_limit")
        ref = "/git/ref/heads/" + batch.branch
        current = self._request(token, "GET", ref, missing=True)
        parent = base_tree = None
        if current is not None:
            if current.get("ref") != "refs/heads/" + batch.branch:
                raise PublishError("unexpected_github_metadata")
            obj = _obj(current, "object")
            if obj.get("type") != "commit":
                raise PublishError("unexpected_github_metadata")
            parent = _get_sha(obj)
            commit = self._request(token, "GET", "/git/commits/" + parent)
            if _get_sha(commit) != parent:
                raise PublishError("unexpected_github_metadata")
            base_tree = _get_sha(_obj(commit, "tree"))
        path = batch.csv_path
        tree_body = {"tree": [
            _entry("latest.json", batch.latest),
            _entry("latest.sha256", _checksum(batch.latest, "latest.json")),
            _entry(path, batch.csv),
            _entry(path + ".sha256", _checksum(batch.csv, path.rsplit("/", 1)[1])),
        ]}
        if usb_document is not None:
            digest=hashlib.sha256(usb_document).hexdigest()
            usb_path='usb-archive/'+usb_env['created_at'][:10]+'/'+digest+'.json'
            tree_body['tree'].extend([_entry(usb_path,usb_document),_entry(usb_path+'.sha256',_checksum(usb_document,digest+'.json'))])
        if base_tree is not None:
            tree_body["base_tree"] = base_tree
        tree = _get_sha(self._request(token, "POST", "/git/trees", tree_body))
        if parent is not None and tree == base_tree:
            return parent   # Caller retried after an ambiguous successful ref update.
        identity = {
            "name": "Surplus PV Telemetry",
            "email": "publisher@surplus-pv-telemetry.invalid",
            "date": batch.at.isoformat(timespec="seconds"),
        }
        commit = _get_sha(self._request(token, "POST", "/git/commits", {
            "message": "Append Surplus PV telemetry",
            "tree": tree,
            "parents": [parent] if parent is not None else [],
            "author": identity,
            "committer": identity,
        }))
        if parent is None:
            result = self._request(token, "POST", "/git/refs", {
                "ref": "refs/heads/" + batch.branch, "sha": commit,
            })
        else:
            result = self._request(token, "PATCH", "/git/refs/heads/" + batch.branch, {
                "sha": commit, "force": False,
            })
        if (result.get("ref") != "refs/heads/" + batch.branch
                or _get_sha(_obj(result, "object")) != commit):
            raise PublishError("unexpected_github_metadata")
        return commit

# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What setup placed on this computer, written down before it is placed, and taken back in reverse order.

The record is placed.json in Pocketside's state folder. Every item is written to the record
before its thing is placed, so an interrupted run leaves nothing unlisted, and a run can place again what is listed.

Taking back removes only what is named. A file or link goes by its mark. A folder goes only when it is empty after
what is ours in it went by name: the names listed for a tree, the running program's closed table (RUNTIME) and the
`__pycache__` folder of each folder of the tree, when it holds only .pyc files. Nothing is removed whole. A top folder of Pocketside is never an
item. Places outside Pocketside's own folders are a closed list (_outside_places).

A record made for another home folder, or by a newer Pocketside, is not changed. Temporary files are listed on the
record before they are created, and the next run removes the ones that a crash left.
"""
import contextlib
import errno
import fcntl
import hashlib
import json
import os
import re
import secrets
import stat
import time
from pathlib import Path

from own import (
    BAD_NAMES,
    BUSY,
    CANT_OPEN,
    CHANGED,
    CHANGED_NOW,
    COULDNT,
    DAMAGED,
    HEX,
    KINDS,
    LEFT_AS_IS,
    LOCAL,
    SYMLINK_ROOT,
    _top_paths,
    NEWER,
    NOT_EMPTY,
    NOT_OURS,
    NO_HANDLER,
    NO_PLACE,
    OTHER_HOME,
    ROOT_FOLDER,
    RUN_BUSY,
    SIDES,
    STILL_LISTED,
    STILL_THERE,
    TREE_CHANGED,
    _RUNTIME,
    _allowed,
    _allowed_folder,
    _common,
    _home,
    _joined,
    _os_text,
    _outside_places,
    _root_of,
    _roots,
    _under,
    _xdg,
    default_path,
    display,
    real,
)

WAIT = 300                                  # s a program waits for another one's change of the record
DEFAULT_MIME = "x-scheme-handler/tel"       # the one default this record may set, for tel: links
DEFAULT_ENTRY = "pocketside-tel.desktop"
ROOT_FAILED = "Couldn't put {} in place. Its record stays; run this again."
# What the running program makes by itself: (root, path under the root as a regular expression, kind). Kind "file"
# is a file or a socket; kind "dir" is a folder that is removed only when empty after its own entries went.
STEP = None   # test hook: a function called with a label before each change on disk; None in use


def _step(label):
    if STEP is not None:
        STEP(label)


def _linked_root():
    """The lexical top folder that is a link or lies under one, else None."""
    for p in _top_paths().values():
        if os.path.islink(p) or os.path.realpath(p) != os.path.normpath(p):
            return p
    return None


def _root_prefix(root):
    """The stand-in root tree prefix, "" for the real root."""
    if root is None or root in ("", "/"):
        return ""
    if hasattr(root, "base"):
        root = root.base
    return str(root).rstrip("/")


class Refused(Exception):
    """A step that must not go on. `text` is one plain sentence for the person; `code` names the case."""

    def __init__(self, text, code=None):
        super().__init__(text)
        self.text, self.code = text, code


class Damaged(Refused):
    """The record cannot be read as it should be. Nothing is changed when this is raised."""


class Newer(Refused):
    """The record was made by a newer Pocketside. Nothing is changed when this is raised."""


class OtherHome(Refused):
    """The record was made for another home folder. Nothing is changed when this is raised."""


class Busy(Refused):
    """Another program holds the lock and did not finish within the wait."""


def _sha(data):
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


def _drop_stale(path, dir_fd=None):
    """Remove a temporary file that a crash left at `path`, when it is not a folder."""
    try:
        st = os.stat(path, dir_fd=dir_fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    if not stat.S_ISDIR(st.st_mode):
        os.unlink(path, dir_fd=dir_fd)


def _fsync_dir(path):
    with contextlib.suppress(OSError):
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _private_dir(path):
    """A folder of Pocketside's: made if missing, and set to 0700 through its own descriptor, so a link is never
    followed."""
    os.makedirs(path, 0o700, exist_ok=True)
    _set_mode_dir(path, 0o700)


def _set_mode_dir(path, mode):
    """Set the mode of a folder through its own descriptor, so a link is never followed."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fchmod(fd, mode)
    finally:
        os.close(fd)


def _open_dir_chain(path):
    """Open an absolute real directory path from / by walking each part with O_NOFOLLOW. No link is ever followed,
    and a folder swapped while the walk is going on cannot lead outside the parent already opened."""
    path = os.fspath(path)
    if not path.startswith("/"):
        raise OSError(errno.EINVAL, "not absolute")
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in [p for p in path.split("/") if p]:
            if part in (".", ".."):
                raise OSError(errno.EINVAL, "bad part")
            nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nfd
        return fd
    except BaseException:
        os.close(fd)
        raise


def _mode_of_dir(path):
    """The permission bits of a folder; None when no folder is there (a file or a link is none)."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None
    return stat.S_IMODE(st.st_mode) if stat.S_ISDIR(st.st_mode) else None


def _digest(path):
    """sha256 of a regular file; None when nothing is there; "link", "dir" or "other" for the rest. Never follows."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(st.st_mode):
        return "link"
    if stat.S_ISDIR(st.st_mode):
        return "dir"
    if not stat.S_ISREG(st.st_mode):
        return "other"
    return _sha(_read_bytes(path) or b"")


def _is_file(cur):
    """True for a digest that _digest gives for a regular file."""
    return cur not in (None, "link", "dir", "other")


def _read_bytes(path, dir_fd=None):
    """The bytes of a regular file, None when it is missing. A symlink is an error, never followed."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dir_fd)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as f:
        return f.read()


TMP_NAME = re.compile(r"\.[^/]+\.[0-9a-f]{12}\.tmp")
TMP_TAIL = re.compile(r"[0-9a-f]{12}\.tmp")


def _allowed_tmp(name):
    """A temporary name the record may remove: inside a top folder, or beside a named outside place, and always
    shaped like a temporary file."""
    p = _joined(real(name))
    base = os.path.basename(p)
    if not TMP_NAME.fullmatch(base):
        return False
    if any(_under(p, r) for r in _roots().values()):
        return True
    parent = os.path.dirname(p)
    for places in _outside_places().values():
        for place in places:
            lead = "." + os.path.basename(place) + "."
            if parent == os.path.dirname(place) and base.startswith(lead) and TMP_TAIL.fullmatch(base[len(lead):]):
                return True
    return False


def _valid(data):
    if not isinstance(data, dict) or data.get("v") != 1 or not isinstance(data.get("done"), bool):
        return False
    if data.get("plugin") is not None and not isinstance(data["plugin"], str):
        return False
    if data.get("home") is not None and not isinstance(data["home"], str):
        return False
    tmp = data.get("tmp")
    if not isinstance(tmp, list) or not all(isinstance(x, str) and x and _allowed_tmp(x) for x in tmp):
        return False
    modes = data.get("modes", {})       # a record made before `modes` existed has none
    if not isinstance(modes, dict) or not all(isinstance(k, str) and k and type(v) is int and 0 <= v <= 0o777
                                              for k, v in modes.items()):
        return False
    items = data.get("items")
    if not isinstance(items, list):
        return False
    seen = set()
    for it in items:
        if not isinstance(it, dict):
            return False
        n = it.get("n")
        if type(n) is not int or n < 1 or n in seen:
            return False
        seen.add(n)
        if it.get("kind") not in KINDS or it.get("side") not in SIDES:
            return False
        if not isinstance(it.get("what"), str) or not it["what"]:
            return False
        for key in ("mark", "want"):
            if it.get(key) is not None and not (isinstance(it[key], str) and HEX.fullmatch(it[key])):
                return False
        if it.get("had") is not None and not isinstance(it["had"], bool):
            return False
        if "names" in it and not (isinstance(it["names"], list) and all(isinstance(x, str) and x for x in it["names"])):
            return False
    return True


def _find(rec, kind, what, mark=None):
    for it in rec["items"]:
        if it["kind"] == kind and it["what"] == what and (mark is None or it.get("mark") == mark):
            return it
    return None


def _tree_names(files):
    """The names a tree lists: every file, and every folder above one of them, folders with a / at the end."""
    names = set()
    for name, data in files.items():
        if not isinstance(name, str) or not isinstance(data, bytes) or name.startswith("/"):
            raise ValueError(BAD_NAMES)
        parts = name.split("/")
        if any(x in ("", ".", "..") or "\x00" in x for x in parts):
            raise ValueError(BAD_NAMES)
        for i in range(1, len(parts)):
            names.add("/".join(parts[:i]) + "/")
        names.add(name)
    return sorted(names)


@contextlib.contextmanager
def setup_lock(busy=RUN_BUSY):
    """The one lock of setup, update and uninstall (RUN/setup.lock), held for the whole run. A second run is refused
    at once with `busy`."""
    try:
        run = Path(_common().RUN)
        _private_dir(run)
        fd = _lock_file(run / "setup.lock", 0, busy)
    except OSError:
        raise Refused(CANT_OPEN) from None
    try:
        yield
    finally:
        os.close(fd)


def remove_run_lock():
    """Remove RUN/setup.lock. Call it inside setup_lock, as the last step of uninstall."""
    with contextlib.suppress(FileNotFoundError):
        os.unlink(Path(_common().RUN) / "setup.lock")


def _lock_file(path, wait, busy, dir_fd=None):
    """Open `path` and take an exclusive lock on it, waiting up to `wait` seconds. The lock is on the file the path
    names when it is taken: a file removed or replaced while waiting is opened again."""
    end = time.monotonic() + wait
    while True:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600, dir_fd=dir_fd)
        try:
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= end:
                        raise Busy(busy) from None
                    time.sleep(0.1)
            st, fs = os.stat(path, follow_symlinks=False, dir_fd=dir_fd), os.fstat(fd)
            if (st.st_dev, st.st_ino) == (fs.st_dev, fs.st_ino):
                return fd
        except FileNotFoundError:
            pass
        except BaseException:
            os.close(fd)
            raise
        os.close(fd)


class Record:
    """The record at `path` (default: placed.json in Pocketside's state folder). Each call reads the file under a
    lock, changes it and writes it back at once, so two programs never work on an old copy. A handler given to
    take_back must not call this Record again: the lock is held meanwhile."""

    def __init__(self, path=None, wait=WAIT):
        self.path = Path(path) if path is not None else Path(default_path())
        self.wait = wait
        self._keep = set()          # paths of items that stay listed in a take_back: nothing sweeps them
        self._sweep = True          # False while a service runs: a take_back then removes no entry of the program's
        self._dfd = None            # the root-opened state folder descriptor, when this runs as root

    # ---------- the record itself

    def _lock_path(self):
        return self.path.with_name(self.path.name + ".lock")

    def _record_tmp(self):
        return self.path.with_name("." + self.path.name + ".tmp")

    @contextlib.contextmanager
    def _locked(self):
        parent = self.path.parent
        root_run = os.geteuid() == 0
        dfd = None
        if root_run:
            bad = _linked_root()
            if bad is not None:
                raise Refused(SYMLINK_ROOT.format(display(bad)))
        try:
            if root_run:
                try:
                    dfd = _open_dir_chain(os.path.abspath(str(parent)))
                    fd = _lock_file(self._lock_path().name, self.wait, BUSY, dir_fd=dfd)
                except OSError:
                    if dfd is not None:
                        os.close(dfd)
                        dfd = None
                    raise Refused(CANT_OPEN) from None
            else:
                if _mode_of_dir(parent) is None:
                    _private_dir(parent)
                fd = _lock_file(self._lock_path(), self.wait, BUSY)
        except OSError:
            raise Refused(CANT_OPEN) from None
        self._dfd = dfd
        try:
            if dfd is None:
                _drop_stale(self._record_tmp())
            else:
                _drop_stale(self._record_tmp().name, dir_fd=dfd)
            rec = self._load()
            if not root_run:
                try:
                    self._private_roots(rec)
                    if _joined(parent) not in _roots().values():
                        _private_dir(parent)
                except OSError as e:
                    raise Refused(_os_text(e, CANT_OPEN)) from None
            yield
        finally:
            self._dfd = None
            os.close(fd)
            if dfd is not None:
                os.close(dfd)

    def _private_roots(self, rec):
        """Each top folder that is there before this run is set to 0700, as the program sets its own folders. Its old
        mode goes into the record first (`modes`), and drop_record puts it back if the folder stays. Root does not
        chmod folders it did not make: root only touches the system files of its closed list."""
        if os.geteuid() == 0:
            return
        for base in _roots().values():
            cur = _mode_of_dir(base)
            if cur is None or cur == 0o700:
                continue
            key = display(base)
            if key not in rec["modes"]:
                rec["modes"][key] = cur
                self._save(rec)
            _set_mode_dir(base, 0o700)

    def _load(self):
        try:
            raw = _read_bytes(self.path if self._dfd is None else self.path.name, dir_fd=self._dfd)
        except OSError:
            raise Damaged(DAMAGED, "damaged") from None
        if raw is None:
            data = {"v": 1, "done": False, "plugin": None, "home": None, "tmp": [], "modes": {}, "items": []}
        else:
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                raise Damaged(DAMAGED, "damaged") from None
            if isinstance(data, dict) and type(data.get("v")) is int and data["v"] > 1:
                raise Newer(NEWER, "newer")
            if not _valid(data):
                raise Damaged(DAMAGED, "damaged")
        data.setdefault("modes", {})
        if data.get("home") is None:
            data["home"] = _home()
        elif data["home"] != _home():
            raise OtherHome(OTHER_HOME, "other_home")
        if raw is not None and self._dfd is None and self._sweep_pending(data):
            self._save(data)
        return data

    def _sweep_pending(self, rec):
        """Remove the temporary files that the list says were being written. Returns True when the list changed."""
        if not rec["tmp"]:
            return False
        for name in list(rec["tmp"]):
            p = str(real(name))
            try:
                st = os.lstat(p)
            except FileNotFoundError:
                st = None
            if st is not None and not stat.S_ISDIR(st.st_mode):
                os.unlink(p)
            rec["tmp"].remove(name)
        return True

    def _save(self, rec):
        data = (json.dumps(rec, indent=1, ensure_ascii=False) + "\n").encode()
        tmp = self._record_tmp()
        dfd = self._dfd
        tmp_arg = tmp.name if dfd is not None else tmp
        path_arg = self.path.name if dfd is not None else self.path
        old_owner = None
        with contextlib.suppress(OSError):
            st = os.stat(path_arg, follow_symlinks=False, dir_fd=dfd)
            old_owner = (st.st_uid, st.st_gid)
        try:
            _step("record")
            fd = os.open(tmp_arg, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600, dir_fd=dfd)
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            if old_owner is not None and os.geteuid() == 0:
                with contextlib.suppress(OSError):
                    os.chown(tmp_arg, old_owner[0], old_owner[1], follow_symlinks=False, dir_fd=dfd)
            if dfd is not None:
                os.replace(tmp.name, self.path.name, src_dir_fd=dfd, dst_dir_fd=dfd)
                with contextlib.suppress(OSError):
                    os.fsync(dfd)
            else:
                os.replace(tmp, self.path)
                _fsync_dir(self.path.parent)
        except OSError as e:
            raise Refused(_os_text(e, CANT_OPEN)) from None

    def items(self):
        """Every item, oldest first, as copies."""
        with self._locked():
            return [dict(it) for it in sorted(self._load()["items"], key=lambda it: it["n"])]

    def done(self):
        with self._locked():
            return self._load()["done"]

    def set_done(self, done):
        with self._locked():
            rec = self._load()
            rec["done"] = bool(done)
            self._save(rec)

    def set_plugin(self, plugin):
        """The plugin's folder, for the look at its version. Not an item: Omarchy removes it, not us."""
        with self._locked():
            rec = self._load()
            rec["plugin"] = None if plugin is None else display(plugin)
            self._save(rec)

    def plugin(self):
        with self._locked():
            return self._load()["plugin"]

    # ---------- items

    def _add(self, rec, kind, what, side, had, mark, names=None):
        if kind not in KINDS or side not in SIDES or not what:
            raise ValueError("a placed item needs a known kind, side and name")
        it = {"n": max((x["n"] for x in rec["items"]), default=0) + 1, "kind": kind, "what": what,
              "mark": mark, "had": had, "side": side}
        if names is not None:
            it["names"] = list(names)
        rec["items"].append(it)
        self._save(rec)
        return it

    def add(self, kind, what, side="computer", had=None, mark=None):
        """Write one item before its thing is placed. `what` is the path, or the name for the other kinds. Returns a
        copy of the item, with its number `n`."""
        if mark is not None and not HEX.fullmatch(mark):
            raise ValueError("mark must be a sha256 hex digest")
        with self._locked():
            return dict(self._add(self._load(), kind, what, side, had, mark))

    def drop(self, n):
        with self._locked():
            rec = self._load()
            rec["items"] = [it for it in rec["items"] if it["n"] != n]
            self._save(rec)

    def set_fields(self, n, **fields):
        """Change an item's marks or `had`. A value of None removes the field."""
        with self._locked():
            rec = self._load()
            for it in rec["items"]:
                if it["n"] == n:
                    for key, value in fields.items():
                        if key in ("mark", "want") and value is not None and not HEX.fullmatch(value):
                            raise ValueError("mark must be a sha256 hex digest")
                        if value is None:
                            it.pop(key, None)
                        else:
                            it[key] = value
                    self._save(rec)
                    return dict(it)
        raise KeyError(n)

    # ---------- placing things on this computer

    def _ensure_dirs(self, rec, folder):
        """Make `folder` and its missing parents. Each folder made under the home folder is an item, written before it
        is made. A top folder is made without an item: take_back never removes it, drop_record removes it when empty."""
        missing, p = [], str(folder)
        while _digest(p) is None:
            missing.append(p)
            p = os.path.dirname(p)
        if _digest(p) != "dir":
            raise Refused(NOT_OURS.format(display(p)))
        roots = list(_roots().values())
        for d in reversed(missing):
            if d in roots:
                _step("mkdir")
                os.mkdir(d, 0o700)
                continue
            if not _allowed_folder(d):
                raise Refused(NO_PLACE.format(display(d)))
            if _find(rec, "folder", display(d)) is None:
                self._add(rec, "folder", display(d), "computer", False, None)
            _step("mkdir")
            inside = any(_under(d, r) for r in roots)
            os.mkdir(d, 0o700 if any(_under(d, r) for r in roots) else 0o755)
            if not inside:
                os.chmod(d, 0o755)

    def _replace(self, rec, p, data, mode, expect):
        """Put `data` at `p` as one whole file. It is written under a temporary name that the record lists first,
        then renamed over `p`. An existing file's owner and extended attributes are kept. `expect` is the digest of
        `p` when it was read; a change since then stops the write."""
        p = str(p)
        tmp = os.path.join(os.path.dirname(p), f".{os.path.basename(p)}.{secrets.token_hex(6)}.tmp")
        rec["tmp"].append(display(tmp))
        self._save(rec)
        try:
            _step("temp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                _step("fsync")
                os.fsync(f.fileno())
            os.chmod(tmp, mode)
            if os.path.lexists(p):
                old = os.stat(p, follow_symlinks=False)
                with contextlib.suppress(OSError):
                    os.chown(tmp, old.st_uid, old.st_gid, follow_symlinks=False)
                with contextlib.suppress(OSError):
                    for name in os.listxattr(p, follow_symlinks=False):
                        with contextlib.suppress(OSError):
                            os.setxattr(tmp, name, os.getxattr(p, name, follow_symlinks=False),
                                        follow_symlinks=False)
            _step("check")
            if _digest(p) != expect:
                raise Refused(CHANGED_NOW.format(display(p)))
            _step("replace")
            os.replace(tmp, p)
            _fsync_dir(os.path.dirname(p))
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            rec["tmp"].remove(display(tmp))
            self._save(rec)
            raise
        rec["tmp"].remove(display(tmp))
        self._save(rec)

    def place_file(self, dest, data, mode=0o600, kind="file", side="computer"):
        """Write `data` to `dest` (kind file or unit). "same" when it is there already, else "placed". Never over a
        file Pocketside did not put there, nor over one the person changed."""
        if kind not in ("file", "unit"):
            raise ValueError("place_file takes kind file or unit")
        p = _joined(dest)
        what = display(p)
        if not _allowed(p, kind):
            raise Refused(NO_PLACE.format(what))
        new = _sha(data)
        try:
            with self._locked():
                rec = self._load()
                cur = _digest(p)
                item = _find(rec, kind, what)
                if cur == new:
                    if item is None:
                        self._add(rec, kind, what, side, True, new)
                    elif item.get("mark") != new or "want" in item:
                        item["mark"] = new
                        item.pop("want", None)
                        self._save(rec)
                    return "same"
                if cur is not None:
                    ours = item is not None and cur in (item.get("mark"), item.get("want"))
                    if not ours:
                        raise Refused((CHANGED if item is not None else NOT_OURS).format(what))
                self._ensure_dirs(rec, os.path.dirname(p))
                if item is None:
                    item = self._add(rec, kind, what, side, cur is not None, None)
                item["want"] = new
                self._save(rec)
                self._replace(rec, p, data, mode, cur)
                item["mark"] = new
                item.pop("want", None)
                self._save(rec)
                return "placed"
        except OSError as e:
            raise Refused(_os_text(e, COULDNT.format(what))) from None

    def place_folder(self, dest, side="computer"):
        """Make one folder of Pocketside's own. "same" when it is there already as an item, else "placed". An
        existing folder that is not an item is left alone."""
        p = _joined(dest)
        what = display(p)
        if p in _roots().values():
            raise Refused(ROOT_FOLDER.format(what))
        if not _allowed_folder(p):
            raise Refused(NO_PLACE.format(what))
        try:
            with self._locked():
                rec = self._load()
                cur = _digest(p)
                item = _find(rec, "folder", what)
                if cur == "dir":
                    if item is None:
                        raise Refused(NOT_OURS.format(what))
                    return "same"
                if cur is not None:
                    raise Refused(NOT_OURS.format(what))
                self._ensure_dirs(rec, os.path.dirname(p))
                if item is None:
                    self._add(rec, "folder", what, side, False, None)
                _step("mkdir")
                os.mkdir(p, 0o700)
                return "placed"
        except OSError as e:
            raise Refused(_os_text(e, COULDNT.format(what))) from None

    def place_tree(self, dest, files, side="computer"):
        """A folder made here with `files` in it, given as {relative name: bytes}. The folder's item lists every name
        before anything is written; taking back removes those names and nothing else. "same" when all are there,
        else "placed". A file of another content under a listed name is never written over."""
        p = _joined(dest)
        what = display(p)
        if not _allowed(p, "tree") or p in _roots().values():
            raise Refused(NO_PLACE.format(what))
        names = _tree_names(files)
        try:
            with self._locked():
                rec = self._load()
                cur = _digest(p)
                item = _find(rec, "tree", what)
                if cur is not None and (cur != "dir" or item is None or item.get("names") != names):
                    raise Refused(NOT_OURS.format(what))
                if item is None:
                    self._ensure_dirs(rec, os.path.dirname(p))
                    item = self._add(rec, "tree", what, side, False, None, names=names)
                if cur is None:
                    self._ensure_dirs(rec, os.path.dirname(p))
                    _step("mkdir")
                    os.mkdir(p, 0o700)
                placed = False
                for name in names:
                    q = os.path.join(p, name.rstrip("/"))
                    if name.endswith("/"):
                        if _digest(q) is None:
                            _step("mkdir")
                            os.mkdir(q, 0o700)
                            placed = True
                        elif _digest(q) != "dir":
                            raise Refused(CHANGED.format(display(q)))
                        continue
                    have = _digest(q)
                    if have is None:
                        self._replace(rec, q, files[name], 0o600, None)
                        placed = True
                    elif have != _sha(files[name]):
                        raise Refused(TREE_CHANGED.format(display(q)))
                return "placed" if placed else "same"
        except OSError as e:
            raise Refused(_os_text(e, COULDNT.format(what))) from None

    def place_link(self, dest, target, side="computer"):
        """A symbolic link at `dest` to `target`. An existing link is replaced only when it is one of ours."""
        p = _joined(dest)
        what = display(p)
        if not _allowed(p, "link"):
            raise Refused(NO_PLACE.format(what))
        new = _sha(target)
        try:
            with self._locked():
                rec = self._load()
                cur = _digest(p)
                actual = os.readlink(p) if cur == "link" else None
                item = _find(rec, "link", what)
                if cur == "link" and actual == target:
                    if item is None:
                        self._add(rec, "link", what, side, True, new)
                    elif item.get("mark") != new or "want" in item:
                        item["mark"] = new
                        item.pop("want", None)
                        self._save(rec)
                    return "same"
                if cur is not None:
                    ours = item is not None and cur == "link" and _sha(actual) in (item.get("mark"), item.get("want"))
                    if not ours:
                        raise Refused((CHANGED if item is not None else NOT_OURS).format(what))
                self._ensure_dirs(rec, os.path.dirname(p))
                if item is None:
                    item = self._add(rec, "link", what, side, cur is not None, None)
                item["want"] = new
                self._save(rec)
                if cur is None:
                    _step("symlink")
                    os.symlink(target, p)
                else:
                    tmp = os.path.join(os.path.dirname(p), f".{os.path.basename(p)}.{secrets.token_hex(6)}.tmp")
                    rec["tmp"].append(display(tmp))
                    self._save(rec)
                    _step("symlink")
                    os.symlink(target, tmp)
                    _step("replace")
                    os.replace(tmp, p)
                    rec["tmp"].remove(display(tmp))
                    self._save(rec)
                item["mark"] = new
                item.pop("want", None)
                self._save(rec)
                return "placed"
        except OSError as e:
            raise Refused(_os_text(e, COULDNT.format(what))) from None

    def place_default(self, mime, entry):
        """Make `entry` the standard program for `mime` only when there was none. "placed" when this run wrote the
        line, "already" when it was ours, "other" when another program is the default or xdg-mime cannot be asked.
        The one pair is the tel: link; xdg-mime writes mimeapps.list through a new file and loses its mode, so the
        mode is read before and put back after. A symlinked mimeapps.list is followed: the target is recorded and
        changed, and the link stays."""
        if (mime, entry) != (DEFAULT_MIME, DEFAULT_ENTRY):
            raise ValueError("the default is one fixed pair: the tel: link and pocketside-tel.desktop")
        logical = _joined(os.path.join(_xdg("XDG_CONFIG_HOME", ".config"), "mimeapps.list"))
        path = Path(_joined(os.path.realpath(logical)))
        what = display(path)
        common = _common()
        try:
            existed = os.path.lexists(path)
            st = os.stat(path) if existed else None
            mode = stat.S_IMODE(st.st_mode) if st is not None and stat.S_ISREG(st.st_mode) else None
        except OSError:
            existed, mode = False, None
        try:
            with self._locked():
                rec = self._load()
                ok, out = common.out("xdg-mime", "query", "default", mime, t=20)
                current = out.strip() if ok else ""
                if not ok or current not in ("", entry):
                    return "other"
                already = current == entry
                item = _find(rec, "default", what)
                added = False
                if item is None:
                    item = self._add(rec, "default", what, "computer", existed, None)
                    added = True
                try:
                    ok2, _ = common.out("xdg-mime", "default", entry, mime, t=20)
                finally:
                    if mode is not None and os.path.exists(path):
                        with contextlib.suppress(OSError):
                            os.chmod(path, mode)
                if not ok2:
                    if added:
                        rec["items"] = [x for x in rec["items"] if x["n"] != item["n"]]
                        self._save(rec)
                    return "other"
                return "already" if already else "placed"
        except OSError as e:
            raise Refused(_os_text(e, COULDNT.format(what))) from None

    # ---------- checking and taking back

    # ---------- system files, by the closed destination list in system.py

    def _root_places(self, owner):
        """The closed destination list for `owner`, from setup/system.py."""
        import system as system_module
        return system_module.destinations(owner)

    def _root_makedirs(self, folder):
        """Make the missing folders of a root destination, 0755. An existing non-folder stops it."""
        missing = []
        p = folder
        while not os.path.lexists(p):
            missing.append(p)
            parent = os.path.dirname(p)
            if parent == p:
                break
            p = parent
        if os.path.lexists(p):
            st = os.lstat(p)
            if not stat.S_ISDIR(st.st_mode):
                raise Refused(NOT_OURS.format(p))
        for d in reversed(missing):
            _step("root-mkdir")
            os.mkdir(d, 0o755)
            os.chmod(d, 0o755)

    def _root_write(self, p, data, mode):
        """Put `data` at the physical path `p` as one whole file with `mode`, owned by root when this runs as root."""
        folder = os.path.dirname(p)
        tmp = os.path.join(folder, f".{os.path.basename(p)}.{secrets.token_hex(6)}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, "wb") as f:
                fd = None
                f.write(data)
                f.flush()
                _step("root-fsync")
                os.fsync(f.fileno())
            if os.geteuid() == 0:
                os.chown(tmp, 0, 0, follow_symlinks=False)
            os.chmod(tmp, mode)
            _step("root-replace")
            os.replace(tmp, p)
            _fsync_dir(folder)
        except BaseException:
            if fd is not None:
                with contextlib.suppress(OSError):
                    os.close(fd)
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise

    def place_root(self, owner, dest, data, mode, root="/"):
        """Place one fixed system file from the closed destination list of `owner`: "placed" or "same". The root
        item is written with its sha256 mark before the copy, and the file is created root-owned with `mode` under
        `root` ("/" in use, a stand-in tree in tests). An unknown destination or a file we did not place is refused
        before anything is written."""
        try:
            dest = os.fspath(dest)
        except TypeError:
            raise Refused(NO_PLACE.format(dest)) from None
        places = self._root_places(owner)
        spec = places.get(dest)
        if spec is None:
            raise Refused(NO_PLACE.format(dest))
        if type(mode) is not int or not 0 <= mode <= 0o777:
            raise ValueError("mode must be permission bits")
        if mode != spec["mode"]:
            raise ValueError("mode must match the closed destination list")
        if isinstance(data, str):
            data = data.encode()
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError("root file data must be bytes or text")
        data = bytes(data)
        what = dest
        mark = _sha(data)
        base = _root_prefix(root)
        p = dest if not base else base + dest
        try:
            with self._locked():
                rec = self._load()
                cur = _digest(p)
                item = _find(rec, "root", what)
                if cur == mark:
                    if item is None:
                        raise Refused(NOT_OURS.format(what))
                    if item.get("mark") != mark or "want" in item:
                        item["mark"] = mark
                        item.pop("want", None)
                        self._save(rec)
                    return "same"
                if cur is not None and cur in ("link", "dir", "other"):
                    raise Refused((CHANGED if item is not None else NOT_OURS).format(what))
                if item is None and cur is not None:
                    raise Refused(NOT_OURS.format(what))
                if item is not None and cur is not None and cur not in (item.get("mark"), item.get("want")):
                    raise Refused(CHANGED.format(what))
                self._root_makedirs(os.path.dirname(p))
                if item is None:
                    item = self._add(rec, "root", what, "computer", cur is not None, mark)
                else:
                    item["mark"] = mark
                    item.pop("want", None)
                    self._save(rec)
                try:
                    self._root_write(p, data, mode)
                except OSError as e:
                    raise Refused(_os_text(e, ROOT_FAILED.format(what))) from None
                return "placed"
        except OSError as e:
            raise Refused(_os_text(e, ROOT_FAILED.format(what))) from None

    def take_root(self, owner, root="/"):
        """Take back the root items of `owner` selected by its closed destination list: check each mark, remove
        exactly the recorded files and records, leave a changed file and name it. Returns one dict per item
        (n, kind, what, status, text); status "left" or "failed" means the item is still listed. The own fixed
        folders go only when empty; shared system folders are never touched."""
        places = self._root_places(owner)
        out = []
        with self._locked():
            rec = self._load()
            items = sorted((it for it in rec["items"] if it["kind"] == "root" and it["what"] in places),
                           key=lambda it: it["n"], reverse=True)
            for item in items:
                what = item["what"]
                base = _root_prefix(root)
                p = what if not base else base + what
                marks = {item.get("mark"), item.get("want")} - {None}
                cur = _digest(p)
                if cur is None:
                    status, text = "gone", ""
                elif cur not in marks:
                    status, text = "left", CHANGED.format(what)
                    out.append(self._outcome(item, status, text))
                    continue
                else:
                    try:
                        _step("root-unlink")
                        os.unlink(p)
                    except OSError as e:
                        out.append(self._outcome(item, "failed", _os_text(e, COULDNT.format(what))))
                        continue
                    if _digest(p) is not None:
                        out.append(self._outcome(item, "failed", STILL_THERE.format(what)))
                        continue
                    status, text = "gone", ""
                rec["items"] = [x for x in rec["items"] if x["n"] != item["n"]]
                self._save(rec)
                out.append(self._outcome(item, status, text))
            import system as system_module
            for folder in system_module.OWNED_DIRS:
                base = _root_prefix(root)
                p = folder if not base else base + folder
                with contextlib.suppress(OSError):
                    os.rmdir(p)
        return out

    def check(self, item):
        """"same" when the thing is as we placed it, "changed" when the person changed it, "missing" when it is gone.
        For the kinds on this computer; the other kinds are checked by their owner ("unknown")."""
        kind = item["kind"]
        if kind not in LOCAL:
            return "unknown"
        dest = real(item["what"])
        cur = _digest(dest)
        marks = {item.get("mark"), item.get("want")} - {None}
        if kind in ("file", "unit"):
            return "missing" if cur is None else "same" if cur in marks else "changed"
        if kind in ("folder", "tree"):
            return {None: "missing", "dir": "same"}.get(cur, "changed")
        if kind == "link":
            if cur is None:
                return "missing"
            return "same" if cur == "link" and _sha(os.readlink(dest)) in marks else "changed"
        return "changed"

    def take_back(self, handlers=None, keep=None, keep_paths=(), sweep=True, first=()):
        """Take back every item, last placed first, except items whose kind is in `first`: those go first. Each one is checked, removed and checked again. Returns one dict per
        item: n, kind, what, status (gone, left, failed or kept) and text.

        A file or link the person changed comes off the list. A folder, a tree or a line of ours that was left stays
        listed, and so does a failure and a phone item that was left: the next run goes on from there. An item for
        which `keep(item)` is true stays listed and untouched. `keep_paths` are paths the sweep leaves alone. With
        `sweep` false, the running program's own entries are not removed (a service is running). `handlers` maps the
        other kinds to functions item -> (status, text), status gone, left or failed."""
        handlers = handlers or {}
        keep = keep or (lambda item: False)
        out = []
        with self._locked():
            rec = self._load()
            self._keep = set(keep_paths)
            self._sweep = sweep
            try:
                ordered = sorted(rec["items"], key=lambda it: it["n"], reverse=True)
                ordered = [x for x in ordered if x["kind"] in first] + [x for x in ordered if x["kind"] not in first]
                for item in ordered:
                    if keep(item):
                        out.append(self._outcome(item, "kept", ""))
                        self._keep_add(item)
                        continue
                    status, text = self._take_one(rec, item, handlers)
                    out.append(self._outcome(item, status, text))
                    if status != "gone":
                        self._keep_add(item)
                    stays = status == "failed" or (status == "left" and (
                        item["kind"] in ("folder", "tree") or item["kind"].startswith("phone-")))
                    if not stays and status in ("gone", "left"):
                        rec["items"] = [x for x in rec["items"] if x["n"] != item["n"]]
                        self._save(rec)
                if sweep:
                    leftovers = []
                    for name, base in _roots().items():
                        with contextlib.suppress(OSError):
                            _sweep_table(base, name, "", self._keep, leftovers)
                    for q in sorted({display(x) for x in leftovers}):
                        out.append({"n": 0, "kind": "leftover", "what": q, "status": "left",
                                    "text": LEFT_AS_IS})
            finally:
                self._keep = set()
                self._sweep = True
        return out

    def _keep_add(self, item):
        key = self._keep_key(item)
        if key is not None:
            self._keep.add(key)

    @staticmethod
    def _keep_key(item):
        return _joined(real(item["what"])) if item["kind"] in LOCAL else None

    @staticmethod
    def _outcome(item, status, text):
        return {"n": item["n"], "kind": item["kind"], "what": item["what"], "status": status, "text": text}

    def _take_one(self, rec, item, handlers):
        if item["kind"] in LOCAL:
            try:
                return self._take_local(rec, item)
            except Refused as e:
                return "failed", e.text
            except OSError as e:
                return "failed", _os_text(e, COULDNT.format(item["what"]))
        if item["kind"] == "default":
            try:
                return self._take_default(rec, item)
            except Refused as e:
                return "failed", e.text
            except OSError as e:
                return "failed", _os_text(e, COULDNT.format(item["what"]))
        handler = handlers.get(item["kind"])
        if handler is None:
            return "failed", NO_HANDLER.format(item["what"])
        try:
            status, text = handler(dict(item))
        except Refused as e:
            return "failed", e.text
        except OSError as e:
            return "failed", _os_text(e, COULDNT.format(item["what"]))
        return (status, text) if status in ("gone", "left", "failed") else ("failed", text)

    def _take_default(self, rec, item):
        """Remove only our own line from mimeapps.list, following a final symlink so its target changes and the link
        stays. A different value is the person's and stays. A file this record made, left with nothing but the
        section head, goes too."""
        what = item["what"]
        logical = _joined(os.path.join(_xdg("XDG_CONFIG_HOME", ".config"), "mimeapps.list"))
        target = _joined(os.path.realpath(logical))
        p = _joined(real(what))
        if p not in (logical, target):
            return "failed", NO_PLACE.format(what)
        if os.path.islink(p):
            p = _joined(os.path.realpath(p))
        raw = _read_bytes(p)
        if raw is None:
            return "gone", ""
        line = f"{DEFAULT_MIME}={DEFAULT_ENTRY}".encode()
        kept, removed = [], False
        for row in raw.splitlines(keepends=True):
            if row.rstrip(b"\r\n") == line:
                removed = True
            else:
                kept.append(row)
        if not removed:
            return "gone", ""
        data = b"".join(kept)
        if item.get("had") is False:
            meaningful = [x.strip() for x in data.splitlines() if x.strip()]
            if all(x == b"[Default Applications]" for x in meaningful):
                _step("unlink")
                os.unlink(p)
                return "gone", ""
        st = os.stat(p)
        self._replace(rec, p, data, stat.S_IMODE(st.st_mode), _sha(raw))
        return "gone", ""

    def _take_local(self, rec, item):
        what, kind = item["what"], item["kind"]
        p = _joined(real(what))
        if not _allowed(p, kind):
            return "failed", NO_PLACE.format(what)
        marks = {item.get("mark"), item.get("want")} - {None}
        cur = _digest(p)
        if kind in ("file", "unit"):
            if cur is None:
                return "gone", ""
            if cur not in marks:
                return "left", CHANGED.format(what)
            _step("unlink")
            os.unlink(p)
        elif kind == "link":
            if cur is None:
                return "gone", ""
            if cur != "link" or _sha(os.readlink(p)) not in marks:
                return "left", CHANGED.format(what)
            _step("unlink")
            os.unlink(p)
        elif kind in ("folder", "tree"):
            return self._take_folder(p, what, item.get("names", []) if kind == "tree" else [])
        if _digest(p) is None:
            return "gone", ""
        return "failed", STILL_THERE.format(what)

    def _take_folder(self, p, what, names):
        """A folder of ours. Its named files go. Then, deepest folder first, each folder's `__pycache__` goes when it holds
        only .pyc files, and the folder itself when it is empty. Then the running program's own entries go, when this
        walk sweeps. A `__pycache__` that holds anything else is left and named."""
        cur = _digest(p)
        if cur is None:
            return "gone", ""
        if cur != "dir":
            return "left", CHANGED.format(what)
        for name in names:
            if name.endswith("/"):
                continue
            q = os.path.join(p, name)
            have = _digest(q)
            if have is None:
                continue
            if not _is_file(have):
                return "left", CHANGED.format(display(q))
            _step("unlink")
            os.unlink(q)
        stays = []
        for rel in sorted({""} | {x[:-1] for x in names if x.endswith("/")}, key=lambda x: x.count("/"), reverse=True):
            folder = os.path.join(p, rel)
            stays += self._take_pycache(folder)
            if rel:
                with contextlib.suppress(OSError):
                    _step("rmdir")
                    os.rmdir(folder)
        if self._sweep:
            root = _root_of(p)
            if root is not None:
                _sweep_table(p, root[0], root[1], self._keep)
            for name, base in _roots().items():
                if _under(base, p):
                    _sweep_table(base, name, "", self._keep)
                    with contextlib.suppress(OSError):
                        _step("rmdir")
                        os.rmdir(base)
        if stays:
            return "left", " ".join(NOT_EMPTY.format(x) for x in stays)
        _step("rmdir")
        try:
            os.rmdir(p)
        except FileNotFoundError:
            return "gone", ""
        except OSError as e:
            if e.errno in (errno.ENOTEMPTY, errno.EEXIST):
                return "left", NOT_EMPTY.format(what)
            raise
        return "gone", ""

    def _take_pycache(self, folder):
        """The `__pycache__` of `folder` goes when it holds only .pyc files. Returns the folder's name in a list when it
        holds anything else: that one stays."""
        cache = os.path.join(folder, "__pycache__")
        if _digest(cache) != "dir":
            return []
        entries = sorted(os.listdir(cache))
        if any(not (e.endswith(".pyc") and _is_file(_digest(os.path.join(cache, e)))) for e in entries):
            return [display(cache)]
        for e in entries:
            _step("unlink")
            os.unlink(os.path.join(cache, e))
        with contextlib.suppress(OSError):
            _step("rmdir")
            os.rmdir(cache)
        return []

    def drop_record(self):
        """Remove the record, its lock and its temporary file, once no item is listed. Then each top folder that is
        empty goes too, and each one that stays gets back the mode it had before setup. Returns the names of the top
        folders that stay."""
        with self._locked():
            rec = self._load()
            if rec["items"]:
                raise Refused(STILL_LISTED)
            modes = dict(rec["modes"])
            for path in (self.path, self._lock_path(), self._record_tmp()):
                _step("drop")
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(path)
        kept = []
        for name, base in _roots().items():
            try:
                os.rmdir(base)
            except FileNotFoundError:
                pass
            except OSError:
                kept.append(name)
        self._put_back_modes(modes)
        return kept

    @staticmethod
    def _put_back_modes(modes):
        """Each top folder that stays is set back to the mode it had before setup."""
        roots = set(_roots().values())
        for key, mode in modes.items():
            p = _joined(real(key))
            if p in roots and _mode_of_dir(p) is not None:
                with contextlib.suppress(OSError):
                    _set_mode_dir(p, mode)


def _runtime_dir(root, relbase):
    return bool(relbase) and any(r == root and kind == "dir" and rx.fullmatch(relbase)
                                 for r, rx, kind in _RUNTIME)


def _sweep_table(folder, root, relbase, keep, leftovers=None):
    """Remove the running program's own entries directly in `folder`, as RUNTIME names them, recursing into the
    folders the table names. Paths in `keep` are never touched. Links are never removed. Unknown entries inside a
    folder the table names as a dir are left and listed in `leftovers`."""
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        return
    inside = _runtime_dir(root, relbase)
    for name in names:
        rel = f"{relbase}/{name}" if relbase else name
        q = os.path.join(folder, name)
        if q in keep:
            continue
        kinds = {kind for r, rx, kind in _RUNTIME if r == root and rx.fullmatch(rel)}
        if not kinds:
            if inside and leftovers is not None:
                leftovers.append(q)
            continue
        st = os.lstat(q)
        if stat.S_ISLNK(st.st_mode):
            if inside and leftovers is not None:
                leftovers.append(q)
            continue
        if stat.S_ISDIR(st.st_mode):
            if "dir" in kinds:
                _sweep_table(q, root, rel, keep, leftovers)
                _step("rmdir")
                with contextlib.suppress(OSError):
                    os.rmdir(q)
            elif inside and leftovers is not None:
                leftovers.append(q)
        elif "file" in kinds:
            _step("sweep")
            os.unlink(q)
        elif inside and leftovers is not None:
            leftovers.append(q)



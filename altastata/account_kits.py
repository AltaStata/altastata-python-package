"""Install Admin kit and RCAPI CISO zip files into a local account folder.

Admin may still send ``*user.properties`` (and, for Enterprise,
``license.jwt`` / ``org-ca.pem``) as separate files. The same files may
arrive as an Admin kit zip. RCAPI users also import a CISO zip.

Import never deletes local private keys. Admin kit import replaces
``*.user.properties``. CISO import replaces the five RCAPI files and
leaves Admin files in place. Either zip may be imported first.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Callable, List, Optional, Union

USER_PROPERTIES_SUFFIX = ".user.properties"
LICENSE_JWT = "license.jwt"
ORG_CA_PEM = "org-ca.pem"

CISO_PROPERTIES_FILE = "rcapi.properties"
RCAPI_USER_KEY_FILE = "rcapi-user.key"
RCAPI_CA_CERT_FILE = "rcapi-ca.crt"
RCAPI_CLIENT_CERT_FILE = "rcapi-client.crt"
RCAPI_CLIENT_KEY_FILE = "rcapi-client.key"

CISO_KIT_FILES = (
    CISO_PROPERTIES_FILE,
    RCAPI_USER_KEY_FILE,
    RCAPI_CA_CERT_FILE,
    RCAPI_CLIENT_CERT_FILE,
    RCAPI_CLIENT_KEY_FILE,
)

PathLike = Union[str, Path]


def is_admin_kit_entry(file_name: str) -> bool:
    """True for files that belong in an Admin kit zip."""
    return (
        file_name.endswith(USER_PROPERTIES_SUFFIX)
        or file_name == LICENSE_JWT
        or file_name == ORG_CA_PEM
    )


def is_ciso_kit_entry(file_name: str) -> bool:
    """True for files that belong in a CISO RCAPI zip."""
    return file_name in CISO_KIT_FILES


def install_admin_kit(zip_file: PathLike, account_dir: PathLike) -> Path:
    """
    Unpack an Admin kit zip into ``account_dir``.

    Writes ``*.user.properties`` and, when present, ``license.jwt`` and
    ``org-ca.pem``. Existing local keys and CISO files stay in place.
    Previous ``*.user.properties`` in the folder are replaced.

    Returns the installed properties path.
    """
    zip_path = _require_zip_file(zip_file)
    account_path = _ensure_account_dir(account_dir)
    staging = Path(
        tempfile.mkdtemp(prefix=".admin-kit-", dir=str(account_path.parent))
    )
    try:
        _extract_allowed(zip_path, staging, is_admin_kit_entry, "Admin kit zip is empty.")
        properties = _find_single_user_properties(staging)
        if properties is None:
            raise ValueError(
                f"Admin kit has no *{USER_PROPERTIES_SUFFIX} file."
            )
        _delete_existing_user_properties(account_path)
        _copy_kit_files(staging, account_path)
        installed = _find_single_user_properties(account_path)
        if installed is None:
            raise ValueError("Admin kit install did not produce a properties file.")
        return installed
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def install_ciso_kit(zip_file: PathLike, account_dir: PathLike) -> Path:
    """
    Unpack a CISO RCAPI zip into ``account_dir``.

    Writes ``rcapi.properties`` and the four standard credential files.
    Existing Admin kit files and local keys stay in place. Previous CISO
    files are replaced.

    Returns the account directory.
    """
    zip_path = _require_zip_file(zip_file)
    account_path = _ensure_account_dir(account_dir)
    staging = Path(
        tempfile.mkdtemp(prefix=".rcapi-ciso-", dir=str(account_path.parent))
    )
    try:
        _extract_allowed(
            zip_path,
            staging,
            is_ciso_kit_entry,
            "CISO zip has no RCAPI kit files.",
        )
        _require_complete_ciso_staging(staging)
        _copy_kit_files(staging, account_path)
        return account_path
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _require_zip_file(zip_file: PathLike) -> Path:
    zip_path = Path(zip_file).expanduser().resolve()
    if not zip_path.is_file():
        raise FileNotFoundError(f"Kit zip not found: {zip_path}")
    return zip_path


def _ensure_account_dir(account_dir: PathLike) -> Path:
    account_path = Path(account_dir).expanduser().resolve()
    if account_path.exists() and not account_path.is_dir():
        raise NotADirectoryError(f"Not a directory: {account_path}")
    account_path.mkdir(parents=True, exist_ok=True)
    try:
        account_path.chmod(0o700)
    except OSError:
        pass
    return account_path


def _extract_allowed(
    zip_path: Path,
    staging: Path,
    is_allowed: Callable[[str], bool],
    empty_message: str,
) -> None:
    target_root = staging.resolve()
    extracted = False
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Not a zip file: {zip_path}") from exc
    with zf:
        for info in zf.infolist():
            if info.is_dir() or info.filename.endswith("/"):
                continue
            base_name = _kit_basename(info.filename)
            if base_name is None or not is_allowed(base_name):
                continue
            out = (target_root / base_name).resolve()
            if out.parent != target_root:
                raise ValueError(
                    f"Refusing zip entry outside the account folder: {info.filename}"
                )
            with zf.open(info) as src, open(out, "wb") as dest:
                shutil.copyfileobj(src, dest)
            _restrict_to_owner(out)
            extracted = True
    if not extracted:
        raise ValueError(empty_message)


def _kit_basename(entry_name: str) -> Optional[str]:
    name = (entry_name or "").replace("\\", "/")
    while name.startswith("./"):
        name = name[2:]
    if not name or ".." in name:
        raise ValueError(
            f"Refusing zip entry outside the account folder: {entry_name}"
        )
    parts = [part for part in name.split("/") if part and part != "."]
    if not parts:
        return None
    return parts[-1]


def _find_single_user_properties(directory: Path) -> Optional[Path]:
    matches: List[Path] = []
    if not directory.is_dir():
        return None
    for child in directory.iterdir():
        if child.is_file() and child.name.endswith(USER_PROPERTIES_SUFFIX):
            matches.append(child)
    if len(matches) > 1:
        raise ValueError(
            f"More than one *{USER_PROPERTIES_SUFFIX} file in {directory}"
        )
    return matches[0] if matches else None


def _delete_existing_user_properties(account_dir: Path) -> None:
    if not account_dir.is_dir():
        return
    for child in account_dir.iterdir():
        if child.is_file() and child.name.endswith(USER_PROPERTIES_SUFFIX):
            child.unlink()


def _require_complete_ciso_staging(staging: Path) -> None:
    for name in CISO_KIT_FILES:
        if not (staging / name).is_file():
            raise ValueError(f"CISO zip is missing {name}")


def _copy_kit_files(staging: Path, account_dir: Path) -> None:
    for child in staging.iterdir():
        if not child.is_file():
            continue
        dest = account_dir / child.name
        shutil.copy2(child, dest)
        _restrict_to_owner(dest)


def _restrict_to_owner(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass

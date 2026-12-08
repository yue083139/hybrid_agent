"""固定使用者資料位置；專用目錄不得跟隨連結或借用寬鬆權限。"""

import os
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_path

from hybrid_gateway.master_key import VaultUnavailable


def profile_root() -> Path:
    return user_data_path("hybrid_agent", appauthor=False, roaming=False)


def checked_path(path: Path) -> Path:
    path = Path(path)
    try:
        if not path.is_absolute() or str(path).startswith(("\\\\", "//")) or ".." in path.parts:
            raise ValueError()
        if os.name == "nt":
            import ctypes

            if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) == 4:
                raise ValueError()
        for node in (path, *path.parents):
            if node.exists() or node.is_symlink():
                info = node.lstat()
                if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                    raise ValueError()
        if path.resolve() != path.absolute():
            raise ValueError()
        return path
    except Exception:
        raise VaultUnavailable() from None


@dataclass(frozen=True)
class DataPaths:
    root: Path
    vault: Path
    backups: Path
    settings: Path


def data_paths(root=None, vault=None, backups=None):
    root = checked_path(root if root is not None else profile_root())
    return DataPaths(
        root,
        checked_path(vault or root / "vault.db"),
        checked_path(backups or root / "history-backups"),
        checked_path(root / "settings"),
    )


# 固定程式只從程序環境讀路徑，避免路徑被當成 PowerShell 語法。
ACL_SCRIPT = r"""
$ErrorActionPreference='Stop'
$p=$env:HYBRID_ACL_TARGET
$sid=[Security.Principal.WindowsIdentity]::GetCurrent().User
$allowed=@($sid.Value,'S-1-5-18','S-1-5-32-544')
$a=Get-Acl -LiteralPath $p
if($env:HYBRID_ACL_CREATE -ne '1'){
 $owner=$a.GetOwner([Security.Principal.SecurityIdentifier]).Value
 if($env:HYBRID_ACL_KIND -eq 'file'){
  if($owner -notin $allowed){exit 2}
 } elseif($owner -ne $sid.Value){exit 2}
}
if($env:HYBRID_ACL_CREATE -eq '1'){
 $a.SetOwner($sid)
 $a.SetAccessRuleProtection($true,$false)
 foreach($r in @($a.Access)){ $a.RemoveAccessRuleSpecific($r) }
 foreach($id in $allowed){
  if($env:HYBRID_ACL_KIND -eq 'file'){
   $r=[Security.AccessControl.FileSystemAccessRule]::new([Security.Principal.SecurityIdentifier]::new($id),'FullControl','Allow')
  } else {
   $r=[Security.AccessControl.FileSystemAccessRule]::new([Security.Principal.SecurityIdentifier]::new($id),'FullControl','ContainerInherit,ObjectInherit','None','Allow')
  }
  $a.AddAccessRule($r)
 }
 if($env:HYBRID_ACL_KIND -eq 'file'){ [IO.File]::SetAccessControl($p,$a) }
 else { [IO.Directory]::SetAccessControl($p,$a) }
 $a=Get-Acl -LiteralPath $p
}
if($env:HYBRID_ACL_KIND -ne 'file' -and -not $a.AreAccessRulesProtected){exit 3}
$rules=@($a.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
if($rules.Count -ne 3){exit 4}
foreach($r in $rules){
 if($r.IdentityReference.Value -notin $allowed -or $r.AccessControlType -ne 'Allow'){exit 5}
 if($r.FileSystemRights -ne 'FullControl'){exit 5}
 if($env:HYBRID_ACL_KIND -ne 'file' -and $r.IsInherited){exit 5}
}
exit 0
"""


def access_acl(path, *, created=False, kind="directory"):
    if os.name == "nt":
        executable = (
            Path(os.environ.get("SystemRoot", "C:/Windows"))
            / "System32/WindowsPowerShell/v1.0/powershell.exe"
        )
        env = {
            **os.environ,
            "HYBRID_ACL_TARGET": str(path),
            "HYBRID_ACL_CREATE": "1" if created else "0",
            "HYBRID_ACL_KIND": kind,
        }
        result = subprocess.run(  # noqa: S603
            [str(executable), "-NoProfile", "-NonInteractive", "-Command", ACL_SCRIPT],
            env=env,
            capture_output=True,
            timeout=15,
            check=False,
        )
        if result.returncode:
            raise VaultUnavailable()
    else:
        info = path.stat()
        if info.st_uid != os.getuid():
            raise VaultUnavailable()
        if created:
            path.chmod(0o600 if kind == "file" else 0o700)
        if stat.S_IMODE(path.stat().st_mode) != (0o600 if kind == "file" else 0o700):
            raise VaultUnavailable()


def directory_acl(path, *, created=False):
    access_acl(path, created=created)


def secure_file(path, *, created=False):
    try:
        path = checked_path(path)
        if not path.is_file() or not stat.S_ISREG(path.stat().st_mode):
            raise ValueError()
        access_acl(path, created=created, kind="file")
        return path
    except Exception:
        raise VaultUnavailable() from None


def secure_directory(path):
    try:
        path = checked_path(path)
        created = not path.exists()
        if created:
            # 只收緊新建的專用目錄，不修改既有祖先。
            path.mkdir(parents=True, mode=0o700)
        if not path.is_dir():
            raise ValueError()
        directory_acl(path, created=created)
        return path
    except Exception:
        raise VaultUnavailable() from None

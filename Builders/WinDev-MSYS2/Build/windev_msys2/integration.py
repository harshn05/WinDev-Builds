from __future__ import annotations

from pathlib import Path

PROFILE_LOADER = r'''

# ============================================================
# WinDev - Load MSYS2 Custom Profile
# ============================================================
# The profile itself remains in WinDev-Base so the two modules
# stay independent and the MSYS2 ISO can remain read-only.
if [[ -n "${WINDEV_BASE:-}" ]] && command -v cygpath >/dev/null 2>&1; then
    windev_base_path="$(cygpath -u "$WINDEV_BASE")"
    windev_profile="$windev_base_path/_Toolchains/msys2-profile.sh"
    if [[ -f "$windev_profile" ]]; then
        source "$windev_profile"
    else
        echo "[WinDev] WARNING: MSYS2 profile not found: $windev_profile" >&2
    fi
    unset windev_base_path windev_profile
else
    echo "[WinDev] WARNING: WINDEV_BASE is not defined; custom profile not loaded." >&2
fi
# End WinDev profile loader
'''


def install_profile_loader(msys_root: Path) -> bool:
    profile = msys_root / "etc" / "profile"
    if not profile.is_file():
        raise RuntimeError(f"MSYS2 /etc/profile not found: {profile}")
    content = profile.read_text(encoding="utf-8", errors="replace")
    if "WinDev - Load MSYS2 Custom Profile" in content:
        return False
    with profile.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write("\n")
        stream.write(PROFILE_LOADER)
        stream.write("\n")
    return True

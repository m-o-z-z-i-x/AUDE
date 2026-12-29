# ---------------------------------------------------------------------------- #
# DESCRIPTION: looks up the latest version in the repository
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import re

from urllib.request import Request, urlopen

from modules.metadata import APP_URL, APP_VERSION
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
# the version is read from the file itself, so no release is needed
VERSION_URL = APP_URL.replace("github.com", "raw.githubusercontent.com") + "/main/modules/metadata.py"

def _parseVersion(version):
  return tuple(int(part) for part in version.split("."))

def findUpdate(url = VERSION_URL, current = APP_VERSION):
  # returns an empty string when this version is the latest
  with urlopen(Request(url, headers = {"User-Agent": "Mozilla/5.0"}), timeout = 10) as response:
    source = response.read(1 << 16).decode("utf-8")

  found = re.search(r"^APP_VERSION = \"(\d+(?:\.\d+)*)\"", source, re.MULTILINE)

  if not found:
    raise ValueError("no version in the repository")

  return found[1] if _parseVersion(found[1]) > _parseVersion(current) else ""
# ---------------------------------------------------------------------------- #
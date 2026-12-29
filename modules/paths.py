# ---------------------------------------------------------------------------- #
# DESCRIPTION: where the program keeps its files
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
from pathlib import Path
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
# bundled files. the project root, or the temporary folder a built program unpacks to
APP_ROOT = Path(__file__).resolve().parent.parent

# files the program writes stay next to it, so its folder can be moved anywhere. nuitka defines this name in a build
DATA_ROOT = Path(__compiled__.containing_dir) if "__compiled__" in globals() else APP_ROOT
# ---------------------------------------------------------------------------- #
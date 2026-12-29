# ---------------------------------------------------------------------------- #
# DESCRIPTION: builds the standalone executable with nuitka
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import sys

from importlib.util import find_spec
from pathlib import Path
from subprocess import run

from modules.metadata import APP_NAME, APP_VERSION, AUTHOR, DESCRIPTION
from modules.model_files import MODEL_FILE, downloadModel, findModel
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
# the model ships inside the exe, so the first launch needs no network
modelPath = (findModel() or downloadModel()).absolute()

# rnnoise is loaded by path and never imported, so nuitka cannot find it by itself
rnnoisePath = Path(find_spec("pyrnnoise").submodule_search_locations[0]) / "rnnoise.dll"

# no upx here: windows refuses to start an exe of this size packed by it, and nuitka compresses by itself
command = [
  sys.executable, "-m", "nuitka",
  "--assume-yes-for-downloads",
  "--standalone",
  "--onefile",
  "--mingw64",
  "--enable-plugin=pyqt5",

  "--output-dir=dist",
  "--remove-output",
  f"--output-filename={APP_NAME}",

  "--windows-console-mode=disable",
  "--windows-icon-from-ico=res/icons/logo.png",
  f"--product-name={APP_NAME}",
  f"--file-version={APP_VERSION}",
  f"--product-version={APP_VERSION}",
  f"--copyright={AUTHOR}",
  f"--file-description={DESCRIPTION}",

  f"--include-data-dir={Path('drivers').absolute()}=drivers",
  f"--include-data-dir={Path('res/bbwenet').absolute()}=res/bbwenet",
  f"--include-data-files={modelPath}=models/DPDFNet/{MODEL_FILE}",
  f"--include-data-files={rnnoisePath}=pyrnnoise/rnnoise.dll",

  "--show-progress",
  "--show-modules",

  "main.py"
]

sys.exit(run(command).returncode)
# ---------------------------------------------------------------------------- #
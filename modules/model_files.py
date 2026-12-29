# ---------------------------------------------------------------------------- #
# DESCRIPTION: finds and downloads the noise suppression model
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import hashlib

from pathlib import Path
from urllib.request import Request, urlopen

from modules.paths import APP_ROOT, DATA_ROOT
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
MODEL_FILE = "dpdfnet2_48khz_hr.onnx"
MODEL_SIZE = 10493337
MODEL_SHA256 = "7f0575a5cec0ba4ffd8f8bd657e06d007e4ccdd955d76faab922b9d3291dc14b"

# pinned to a commit, because a branch could change the file under the same name
MODEL_REVISION = "dd6818d00f50c836fed43a6243ebe49116de5964"
MODEL_URL = f"https://huggingface.co/Ceva-IP/DPDFNet/resolve/{MODEL_REVISION}/onnx/{MODEL_FILE}"

DOWNLOAD_DIR = DATA_ROOT / "models" / "DPDFNet"

def findModel():
  # a downloaded file wins over the bundled one. its size is enough here, the hash is checked after the download
  for directory in (DOWNLOAD_DIR, APP_ROOT / "models" / "DPDFNet"):
    path = directory / MODEL_FILE

    if path.is_file() and path.stat().st_size == MODEL_SIZE:
      return path

  return None

def downloadModel(targetDir = DOWNLOAD_DIR, url = MODEL_URL, progress = None):
  targetDir = Path(targetDir)
  targetDir.mkdir(parents = True, exist_ok = True)
  partial = targetDir / f"{MODEL_FILE}.part"
  digest = hashlib.sha256()
  received = 0
  request = Request(url, headers = {"User-Agent": "Mozilla/5.0"})

  try:
    with urlopen(request, timeout = 30) as response, partial.open("wb") as file:
      while chunk := response.read(1 << 16):
        received += len(chunk)

        if received > MODEL_SIZE:
          break

        file.write(chunk)
        digest.update(chunk)

        if progress:
          progress(received * 100 // MODEL_SIZE)

    if digest.hexdigest() != MODEL_SHA256:
      raise ValueError("the downloaded model does not match its checksum")

    # the final name appears only after the check, so a cut connection leaves no broken model
    return partial.replace(targetDir / MODEL_FILE)
  finally:
    partial.unlink(missing_ok = True)
# ---------------------------------------------------------------------------- #
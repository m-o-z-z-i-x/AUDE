# ---------------------------------------------------------------------------- #
# DESCRIPTION: messages from any thread on their way to the log page of the window
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
from collections import deque
from datetime import datetime
from pathlib import Path
from traceback import extract_tb
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
# the audio thread writes here and the window reads by timer. an append never blocks, and without a reader
# the oldest messages go first
_messages = deque(maxlen = 100)
_lastError = ("", datetime.min)

# a block that fails does so a hundred times a second
REPEAT_SECONDS = 60

def notice(text):
  _messages.append(("[!]", text, datetime.now()))

def exception(error):
  global _lastError

  frames = extract_tb(error.__traceback__)
  place = f"{Path(frames[-1].filename).name}, {frames[-1].lineno}: " if frames else ""
  text = f"{place}{str(error) or type(error).__name__}"
  now = datetime.now()

  if text == _lastError[0] and (now - _lastError[1]).total_seconds() < REPEAT_SECONDS:
    return

  _lastError = (text, now)
  _messages.append(("[ERROR]", text, now))

def takeMessages():
  while _messages:
    yield _messages.popleft()
# ---------------------------------------------------------------------------- #
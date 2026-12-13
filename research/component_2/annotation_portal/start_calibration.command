#!/bin/zsh
cd -- "${0:A:h}" || exit 1
../../../.venv/bin/python start_calibration.py
result=$?
if (( result != 0 )); then
  read "?Press Enter to close."
fi
exit $result

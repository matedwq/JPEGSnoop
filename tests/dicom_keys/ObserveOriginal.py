"""Process-local read-only observer for the byte-identical historical driver.

Its command-line arguments are exactly the original driver's arguments.
Only that private imported module's subprocess field is replaced. The global
stdlib module, real child returns, and original main/argv/order are unchanged.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from DicomKeysWindows import observe_original_main


if __name__ == '__main__':
    observe_original_main()

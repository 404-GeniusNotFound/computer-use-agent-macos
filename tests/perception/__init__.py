import os
import sys

_pkg_dir = os.path.dirname(os.path.abspath(__file__))
_root_dir = os.path.dirname(os.path.dirname(_pkg_dir))
_src_perception = os.path.join(_root_dir, "src", "perception")
_src_dir = os.path.join(_root_dir, "src")

if _src_dir not in sys.path:
    sys.path.insert(0, _src_dir)

if os.path.exists(_src_perception) and _src_perception not in __path__:
    __path__.append(_src_perception)

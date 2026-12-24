"""C48: grep se vyavhaar — meta line safai asal chala kar."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import reel_factory as rf

# 21 Dec meta safai: label/meta line bolne ki line nahi hai.
assert rf._is_meta_line("Hook:") is True
assert rf._is_meta_line("Visuals (har line ke sath photo)") is True
assert rf._is_meta_line("") is True
assert rf._is_meta_line("Bhai aaj toh kamaal ho gaya") is False
print("SAB PASS")

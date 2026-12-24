"""C48: grep se vyavhaar — clean_script_lines asal chala kar."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import reel_factory as rf

out = rf.clean_script_lines(
    "Hook:\nBhai aaj toh kamaal ho gaya\nVisual: ghar ka scene\n"
    "Mummy ne kaha pehle khana kha lo")
assert "Bhai aaj toh kamaal ho gaya" in out, out
assert not any("Visual" in line or line.strip() == "Hook:"
               for line in out), out
print("SAB PASS")

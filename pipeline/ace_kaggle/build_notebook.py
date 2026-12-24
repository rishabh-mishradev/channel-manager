#!/usr/bin/env python3
"""ace_kaggle.ipynb ko ace_kaggle_generate.py se banao (Run #79).

Pehle notebook ke andar script ki poori haath-copy thi. .py fix hone
par Kaggle purani copy chalata rehta tha. Ab notebook ka script cell
isi .py se banta hai; test dono ko barabar rakhta hai.

Chalao:  python pipeline/ace_kaggle/build_notebook.py
         python pipeline/ace_kaggle/build_notebook.py --check
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY_PATH = HERE / "ace_kaggle_generate.py"
NB_PATH = HERE / "ace_kaggle.ipynb"
CELL_PREFIX = "%%writefile ace_kaggle_generate.py\n"


def build_notebook(py_path=PY_PATH, nb_path=NB_PATH):
    """Notebook ki script cell ko .py se sync karo. Badla toh True."""
    script = Path(py_path).read_text(encoding="utf-8")
    nb_path = Path(nb_path)
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    cells = nb.get("cells")
    if not isinstance(cells, list):
        raise ValueError("notebook mein cells list nahi")
    target = None
    for cell in cells:
        if not isinstance(cell, dict):
            continue
        src = "".join(cell.get("source") or [])
        if cell.get("cell_type") == "code" and src.startswith(CELL_PREFIX):
            target = cell
            break
    if target is None:
        raise ValueError("script cell (%%writefile ace_kaggle_generate.py) nahi mili")
    want = CELL_PREFIX + script
    current = "".join(target.get("source") or [])
    if current == want:
        return False
    target["source"] = want.splitlines(keepends=True)
    nb_path.write_text(
        json.dumps(nb, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8", newline="\n")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="likho nahi, sirf batao ki sync hai ya nahi")
    args = ap.parse_args()
    script = PY_PATH.read_text(encoding="utf-8")
    nb = json.loads(NB_PATH.read_text(encoding="utf-8"))
    embedded = None
    for cell in nb.get("cells") or []:
        src = "".join(cell.get("source") or [])
        if cell.get("cell_type") == "code" and src.startswith(CELL_PREFIX):
            embedded = src[len(CELL_PREFIX):]
            break
    if embedded is None:
        print("FAIL: notebook mein script cell nahi")
        return 1
    if embedded == script:
        print("OK: notebook script .py ke barabar hai")
        return 0
    if args.check:
        print("FAIL: notebook script .py se alag hai — build_notebook.py chalao")
        return 1
    changed = build_notebook()
    print("SYNC" if changed else "OK: pehle se barabar")
    return 0


if __name__ == "__main__":
    sys.exit(main())

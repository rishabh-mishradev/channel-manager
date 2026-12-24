#!/usr/bin/env python3
"""C48/C49 ginati-jaanch — source-grep test aur except:pass ka ratchet.

Pehle (24 Dec 2026 audit): source-grep ginati ka koi saboot nahi tha,
except:pass ~156 (grep andaaz) bina wajah-code ke.
Ab ginati yahi tool deta hai, ek hi paribhasha se, aur
tools/repo_health_budget.json se zyada badhna fail hai. Ginati ghate
toh budget bhi ghatao (ratchet sirf neeche).

Paribhasha (badlo toh budget bhi dobara napo):
- source-grep test file: pipeline/tests/test_*.py ya tests/*.test.js
  jo kisi source file (.py/.js/.html/.css/.yml/.yaml/.md/.json/.sql/
  .toml) ko read/open karke uske text par assert karta hai.
  grep-assert ginati unhi fileon mein assertIn/assertNotIn/assertRegex/
  assertNotRegex/"in src"-jaisi/includes(/.test( ki kul sankhya hai.
  (JS/app.js/workflow ke liye grep kabhi-kabhi ekmatra raasta hai;
  isliye katauti nahi, badhat par rok hai — naya vyavhaar test pehle.)
- except:pass: AST se ExceptHandler jiska body sirf [Pass] hai.
  Production = pipeline/** test chhodkar + tools/**; test alag gina.
  Har production except:pass par usi line mein `# C49:<CODE>` wajah
  lazmi hai; bina wajah wala ek bhi ho toh fail.
  CODE matlab: CLEANUP=temp/close safai, OPTIONAL-IMPORT/FEATURE=
  na ho toh bhi kaam chale, PARSE-GUARD=galat input par default,
  SAMEFILE/STAT-GUARD=jaanch na ho sake toh aage badho,
  BEST-EFFORT-WRITE/SYNC=likhna/sync fail ho toh asal kaam na ruke,
  ROLLBACK=wapas rakhna, PROCESS-WAIT/PIPE-DRAIN=band hone ka
  intezaar, PROGRESS-CALLBACK=suchna fail ho toh upload na ruke,
  FALLBACK=doosra raasta hai.
"""
import ast
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUDGET = ROOT / "tools" / "repo_health_budget.json"

_READ_RE = re.compile(r"read_text|\.read\(\)|open\(|readFileSync")
_SRC_EXT_RE = re.compile(r"\.(py|js|html|css|yml|yaml|md|json|sql|toml)[\"']")
_GREP_ASSERT_RE = re.compile(
    r"assertIn|assertNotIn|assertRegex|assertNotRegex|"
    r"in src|in source|in text|includes\(|\.test\(")


def source_grep_counts(root=ROOT):
    files = sorted((root / "pipeline" / "tests").glob("test_*.py"))
    files += sorted((root / "tests").glob("*.test.js"))
    grep_files = 0
    grep_asserts = 0
    for f in files:
        t = f.read_text(encoding="utf-8", errors="ignore")
        if _READ_RE.search(t) and _SRC_EXT_RE.search(t):
            grep_files += 1
            grep_asserts += len(_GREP_ASSERT_RE.findall(t))
    return {"test_files_total": len(files),
            "source_grep_files": grep_files,
            "source_grep_asserts": grep_asserts}


def except_pass_counts(root=ROOT):
    prod = prod_annotated = test = 0
    unannotated = []
    for base in ("pipeline", "tools"):
        for p in sorted((root / base).rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            lines = p.read_text(encoding="utf-8",
                                errors="ignore").splitlines()
            try:
                tree = ast.parse("\n".join(lines))
            except SyntaxError:
                continue
            is_test = ("tests" in p.parts or p.name.startswith("test_"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.ExceptHandler):
                    continue
                if len(node.body) != 1 or not isinstance(
                        node.body[0], ast.Pass):
                    continue
                if is_test:
                    test += 1
                    continue
                prod += 1
                line = lines[node.body[0].lineno - 1]
                if "# C49:" in line:
                    prod_annotated += 1
                else:
                    unannotated.append(
                        f"{p.relative_to(root)}:{node.body[0].lineno}")
    return {"except_pass_prod": prod,
            "except_pass_prod_annotated": prod_annotated,
            "except_pass_test": test,
            "unannotated": unannotated}


def docs_counts(root=ROOT):
    live = sorted((root / "docs").glob("*.md"))
    archive = [p for p in (root / "docs" / "archive").rglob("*")
               if p.is_file()]
    live_nv = [p.name for p in live
               if "NOT VERIFIED" in p.read_text(
                   encoding="utf-8", errors="ignore")]
    return {"docs_live_md": len(live),
            "docs_archive_files": len(archive),
            "docs_live_not_verified": live_nv}


def measure(root=ROOT):
    out = {}
    out.update(source_grep_counts(root))
    out.update(except_pass_counts(root))
    out.update(docs_counts(root))
    return out


OPERATOR_TOOLS = ("telegram_chat_id", "youtube_auth")


def operator_tool_problems(root=ROOT):
    """C46: operator CLI caller-0 rahen, __main__ guard ke saath."""
    problems = []
    for name in OPERATOR_TOOLS:
        src = (root / "pipeline" / f"{name}.py").read_text(
            encoding="utf-8", errors="ignore")
        if '__name__ == "__main__"' not in src:
            problems.append(f"{name}: __main__ guard gayab")
        if "OPERATOR CLI" not in src:
            problems.append(f"{name}: C46 ghoshna gayab")
    for p in sorted((root / "pipeline").rglob("*.py")):
        if "tests" in p.parts or p.name.startswith("test_"):
            continue
        if p.stem in OPERATOR_TOOLS:
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8",
                                         errors="ignore"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module.split(".")[0]]
            for m in mods:
                if m in OPERATOR_TOOLS:
                    problems.append(
                        f"{p.relative_to(root)} operator tool {m} "
                        "import karta hai — docs/OPERATOR-TOOLS.md "
                        "mein faisla badlo pehle")
    doc = root / "docs" / "OPERATOR-TOOLS.md"
    if not doc.is_file():
        problems.append("docs/OPERATOR-TOOLS.md gayab")
    else:
        text = doc.read_text(encoding="utf-8", errors="ignore")
        for name in OPERATOR_TOOLS:
            if name not in text:
                problems.append(f"OPERATOR-TOOLS.md mein {name} nahi")
    return problems


def check(root=ROOT):
    budget = json.loads(BUDGET.read_text(encoding="utf-8"))
    now = measure(root)
    problems = operator_tool_problems(root)
    if now["unannotated"]:
        problems.append("bina C49 wajah-code except:pass: "
                        + ", ".join(now["unannotated"][:20]))
    for key in ("source_grep_files", "source_grep_asserts",
                "except_pass_prod", "except_pass_test", "docs_live_md"):
        if now[key] > budget[key]:
            problems.append(
                f"{key} budget se zyada: {now[key]} > {budget[key]} "
                "(naya grep-test/except:pass jodne se pehle vyavhaar "
                "test ya wajah ke saath budget badhao)")
    if set(now["docs_live_not_verified"]) != set(
            budget["docs_live_not_verified"]):
        problems.append(
            "zinda docs mein NOT VERIFIED soochi badli: "
            f"{now['docs_live_not_verified']} != "
            f"{budget['docs_live_not_verified']} (docs/README.md dekho)")
    return now, problems


if __name__ == "__main__":
    now, problems = check()
    print(json.dumps(now, indent=2, ensure_ascii=False))
    if "--check" in sys.argv and problems:
        for p in problems:
            print("FAIL:", p)
        sys.exit(1)
    print("repo-health OK" if not problems else "problems upar hain")

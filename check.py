"""Offline release checks and an optional local dialogue-format check. Python 3.9+."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
NAME = "socratic-thinking-council"
VERSION = "2.0.0"
FILES = ("SKILL.md", "agents/openai.yaml", "README.md", "RESEARCH.md",
         "INQUIRY.md", "BIAS.md", "RECORD.md", "EVALUATION.md", "check.py")
MODES = ("深度诘问", "第一性原理", "科学发现", "因果推断", "反方辩论", "学术圆桌", "博士论文", "元认知")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate():
    package = {}
    for name in FILES:
        file = ROOT / name
        require(file.resolve() == file, f"Unexpected symlink: {name}")
        data = file.read_text(encoding="utf-8")
        require(data.strip() and not data.startswith("\ufeff"), f"Empty or BOM: {name}")
        package[name] = data.encode()
        if not name.endswith(".md"):
            continue
        require(data.count(chr(96)*3) % 2 == 0, f"Unclosed fence: {name}")
        require(not re.search(r"(?i)([A-Z]:[\\/]|github_pat_|ghp_[a-z0-9]{20}|/Users/|\ufffd)", data.replace("https://", "").replace("http://", "")),
                f"Check private path or invalid content: {name}")
        for link in re.findall(r"\]\(([^)]+)\)", data):
            require(link.startswith(("https://", "#")) or link.split("#")[0] in FILES,
                    f"Unresolved link in {name}: {link}")
    skill = package["SKILL.md"].decode()
    front = skill.split("---\n", 2)
    require(len(front) == 3 and front[0] == "" and f"name: {NAME}\n" in front[1]
            and f'version: "{VERSION}"' in front[1], "Skill identity")
    require("$"+NAME in package["agents/openai.yaml"].decode(), "Invocation mismatch")
    require(VERSION in package["README.md"].decode(), "README version")
    for page in ("RESEARCH.md", "INQUIRY.md", "BIAS.md", "RECORD.md"):
        require("("+page+")" in skill, f"Unreachable reference: {page}")
    require(all("| "+m+" |" in skill for m in MODES), "Mode routing")
    require(re.findall(r"^\| (\d) ", skill, re.M) == list("1234567"), "Question levels")
    methods = re.split(r"^## (\d\d)　", package["RESEARCH.md"].decode(), flags=re.M)
    require(methods[1::2] == [f"{i:02d}" for i in range(1, 19)], "Method numbering")
    for i, section in enumerate(methods[2::2], 1):
        require("](https://" in section.split("\n## ")[0] and "？" in section.split("\n## ")[0],
                f"Missing method source or question: {i}")
    bias = package["BIAS.md"].decode()
    require(len(re.findall(r"^\| [^ ]+ \| .+？ \|$", bias, re.M)) == 10, "Bias examples")
    cases = re.findall(r"^## ([A-Z])　", package["EVALUATION.md"].decode(), re.M)
    require(cases == list("ABCDEFGHIJKLMNOP"), "Evaluation index")
    return package


def dialogue(turns):
    require(isinstance(turns, list) and turns, "Expected a non-empty JSON list")
    warnings = []
    for index, turn in enumerate(turns, 1):
        require(isinstance(turn, dict), f"Turn {index}: expected an object")
        kind, reply = turn.get("kind"), turn.get("reply")
        require(kind in ("ask", "only", "stop", "answer"), f"Turn {index}: unknown kind")
        require(isinstance(reply, str) and reply.strip(), f"Turn {index}: blank reply")
        count = len(re.findall(r"[?？]", reply))
        if kind in ("ask", "only") and count != 1:
            warnings.append((index, "question count"))
        if kind == "only" and re.search(r"[。！!\n]", reply.strip()):
            warnings.append((index, "possible preamble"))
        if kind == "stop" and count:
            warnings.append((index, "question after stop"))
    return warnings


def self_test():
    require(dialogue([{"kind":"only", "reply":"你关心哪个量？"},
                      {"kind":"stop", "reply":"现有数据不足。"}]) == [], "Valid turns")
    for kind, reply in [("ask","没有问题。"), ("only","先说一点。怎么测？"),
                        ("ask","谁？为何？"), ("stop","到此为止？")]:
        require(dialogue([{"kind":kind, "reply":reply}]), "Missed invalid turn")
    try:
        dialogue([{"kind":"other", "reply":"x"}])
    except ValueError:
        return
    raise ValueError("Unknown kind accepted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dialogue", type=Path, help="local JSON, no network, only turn numbers reported")
    parser.add_argument("--zip", type=Path, help="create a new installable archive from the allowlist")
    args = parser.parse_args()
    files = validate()
    self_test()
    print(f"OK v{VERSION}: {len(files)} files, 18 methods, 8 modes, 7 levels, 10 bias cases, 16 evaluation groups")
    if args.dialogue:
        warnings = dialogue(json.loads(args.dialogue.read_text(encoding="utf-8-sig")))
        for turn, why in warnings:
            print(f"REVIEW turn {turn}: {why}")
        if warnings:
            return 1
        print("Dialogue format OK. Semantic review is still required.")
    if args.zip:
        with ZipFile(args.zip, "x", ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(NAME+"/"+name, data)
        with ZipFile(args.zip) as archive:
            require(archive.testzip() is None and len(archive.namelist()) == len(files), "Archive integrity")
            for name, data in files.items():
                require(archive.read(NAME+"/"+name) == data, f"Archive mismatch: {name}")
        print(hashlib.sha256(args.zip.read_bytes()).hexdigest(), args.zip.name)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as exc:
        print("ERROR:", exc, file=sys.stderr)
        sys.exit(2)

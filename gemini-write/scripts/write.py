"""Send a UTF-8 writing request to Antigravity CLI."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import argparse
import re

CACHE = Path(os.environ["LOCALAPPDATA"]) / "gemini-write/models.txt"
EFFORTS = ("low", "medium", "high", "xhigh")
MODEL = re.compile(r"gemini-[a-z0-9][a-z0-9._-]*")
UNSTABLE = re.compile(r"(?:^|[-_.])(preview|experimental|exp|alpha|beta|canary|dev)(?:[-_.]|$)")


def parse(raw):
    return [line.split()[0] for line in raw.splitlines()
            if line.strip() and MODEL.fullmatch(line.split()[0])]


def discover(exe, folder):
    try:
        response = subprocess.run([str(exe), "models"], cwd=folder, timeout=40,
                                  capture_output=True, stdin=subprocess.DEVNULL, check=True)
        ids = parse(response.stdout.decode("utf-8", errors="replace"))
        if not ids:
            raise ValueError("没有可识别的 Gemini 模型")
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        try:
            ids = parse(CACHE.read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            ids = []
        if not ids:
            sys.exit(f"模型查询失败且无缓存，{error}")
        print(f"模型查询失败，使用上次列表。{error}", file=sys.stderr)
        return ids
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=CACHE.parent, delete=False, mode="w") as tmp:
            tmp.write("\n".join(ids))
        os.replace(tmp.name, CACHE)
    except OSError as error:
        print(f"无法更新模型缓存，{error}", file=sys.stderr)
    return ids


def choose(ids, model=None, effort=None):
    if model:
        model = "-".join(model.lower().split())
        base, _, suffix = model.rpartition("-")
        if suffix in EFFORTS:
            if effort and suffix != effort:
                sys.exit("模型 ID 和指定的思考强度冲突")
            model, effort = base, suffix
    level = effort or "medium"
    if model:
        target = f"{model}-{level}"
        if target in ids:
            return target
        sys.exit(f"无法使用 {target}，可选 ID 为 {', '.join(ids)}")
    candidates = [m for m in ids if m.endswith("-" + level) and not UNSTABLE.search(m)]
    if not candidates:
        sys.exit(f"找不到支持 {level} 的 Gemini 正式版，请检查 agy models")
    versions = [re.match(r"gemini-(\d+(?:\.\d+)*)(?:-|$)", m) for m in candidates]
    if not all(versions):
        return candidates[0]
    return max(zip(candidates, versions),
               key=lambda pair: tuple(map(int, pair[1][1].split("."))))[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", help="Gemini 系列 ID 或完整 ID")
    parser.add_argument("--effort", type=str.lower, choices=EFFORTS)
    args = parser.parse_args()
    agy = Path(os.environ["LOCALAPPDATA"]) / "agy/bin/agy.exe"
    task = sys.stdin.buffer.read().decode("utf-8-sig").strip()
    if not task:
        sys.exit("缺少写作任务")
    if not agy.is_file():
        sys.exit(f"未找到 {agy}")
    instruction = ("仅完成以下写作任务。只输出成稿，不调用工具，不访问文件或网络。"
                   "保留具体细节和不确定性，不编造事实或来源。用直白自然的语言，避免空话和机械排比。")
    if len(task.encode("utf-16-le")) + task.count(chr(34))*2 > 60000:
        sys.exit("材料过长，请分段交给 Gemini")
    with tempfile.TemporaryDirectory() as folder:
        selected = choose(discover(agy, folder), args.model, args.effort)
        print(f'Gemini model: {selected}', file=sys.stderr)
        try:
            result = subprocess.run(
                [str(agy), "--model", selected, "--disable-slash-commands", "--print-timeout", "240s", "-p", instruction + "\n" + task],
                stdin=subprocess.DEVNULL, capture_output=True, cwd=folder, timeout=270)
        except subprocess.TimeoutExpired:
            sys.exit("Antigravity 超时")
        if result.returncode or not result.stdout.strip():
            sys.exit((result.stderr or result.stdout).decode(errors="replace")[:800] or "未收到正文")
        sys.stdout.buffer.write(result.stdout)


if __name__ == '__main__':
    main()

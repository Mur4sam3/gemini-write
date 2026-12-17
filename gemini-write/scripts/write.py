"""Send a UTF-8 writing request to Antigravity CLI."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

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
    try:
        result = subprocess.run(
            [str(agy), "--model", "gemini-4-hydrogen-medium", "--disable-slash-commands", "--print-timeout", "240s", "-p", instruction + "\n" + task],
            stdin=subprocess.DEVNULL, capture_output=True, cwd=folder, timeout=270)
    except subprocess.TimeoutExpired:
        sys.exit("Antigravity 超时")
    if result.returncode or not result.stdout.strip():
        sys.exit((result.stderr or result.stdout).decode(errors="replace")[:800] or "未收到正文")
    sys.stdout.buffer.write(result.stdout)



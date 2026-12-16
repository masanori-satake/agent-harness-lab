"""最小ハーネス（Phase 1〜2）。

目的は賢いエージェントを作ることではなく、
1ターンごとに「何を・どの順で・どれだけ」モデルへ送るかを観察すること。
標準ライブラリのみ。モデルは台本どおりに返すモック。
"""
from __future__ import annotations

import json
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).parent
WORKSPACE = ROOT / "fixtures" / "workspace"

SYSTEM = "あなたは学習用の小さなエージェントです。必要ならツールを使い、最後に短く答えてください。"

TOOL_DEFS = {
    "read_file": "read_file(path): 実験用ワークスペース内のテキストファイルを読む",
    "list_files": "list_files(): 実験用ワークスペース内のファイル一覧を返す",
    "run_command": "run_command(command): 承認を得てコマンドを実行し、標準出力を返す",
}

# 観察ページ（visualizer.html）の E1〜E7 と共通の Skill カタログ。
# SKILL.md の Frontmatter（name / description）と場所を並べたもので、
# スキル本文は含まない。使われない場合でも毎回の送信に入る。
SKILL_ENTRIES = [
    "<skill><name>code-review</name><description>コードレビューの観点と手順</description><location>skills/code-review/SKILL.md</location></skill>",
    "<skill><name>doc-writing</name><description>文書作成の作法</description><location>skills/doc-writing/SKILL.md</location></skill>",
    "<skill><name>test-design</name><description>テスト設計の観点</description><location>skills/test-design/SKILL.md</location></skill>",
]
SKILL_CATALOG = "<available_skills>\n" + "\n".join(SKILL_ENTRIES) + "\n</available_skills>"


@dataclass
class Block:
    name: str
    text: str
    stable: bool | str  # True=毎回同じ / "usually"=ふだんは同じ・選択や追加で変わる / False=ターンごとに変わる

    @property
    def chars(self) -> int:
        return len(self.text)


@dataclass
class Request:
    blocks: list[Block]

    @property
    def text(self) -> str:
        return "\n".join(f"[{b.name}]\n{b.text}" for b in self.blocks)

    @property
    def chars(self) -> int:
        return len(self.text)


def common_prefix(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


class MockModel:
    """台本どおりに返すモック。賢さは再現しない。

    script の各要素は ("tool", 名前, 引数dict) か ("final", 文章)。
    台本が尽きたら、直前のツール結果を引用して最終回答にする。
    """

    def __init__(self, script: list[tuple], final_text: str = "確認しました。"):
        self.script = list(script)
        self.final_text = final_text
        self.calls = 0

    def __call__(self, request: Request) -> dict:
        self.calls += 1
        if self.script:
            step = self.script.pop(0)
            if step[0] == "tool":
                return {"type": "tool_call", "name": step[1], "args": step[2]}
            return {"type": "final", "text": step[1]}
        return {"type": "final", "text": self.final_text}


def run_tool(name: str, args: dict) -> str:
    if name == "list_files":
        return "\n".join(sorted(p.name for p in WORKSPACE.iterdir()))
    if name == "read_file":
        path = (WORKSPACE / args["path"]).resolve()
        if WORKSPACE.resolve() not in path.parents:
            return "エラー: ワークスペース外は読めません"
        return path.read_text(encoding="utf-8")
    if name == "run_command":
        # 学習用に絞る: 実験用ワークスペース内の .py を python で実行する形だけ。
        # 承認は呼び出し側（Harness.run_turn の approve）が担う。
        parts = shlex.split(args["command"])
        if len(parts) != 2 or parts[0] not in ("python", "python3") or not parts[1].endswith(".py"):
            return "エラー: この実験場では python <ワークスペース内の .py> の形だけ実行できます"
        path = (WORKSPACE / parts[1]).resolve()
        if WORKSPACE.resolve() not in path.parents or not path.is_file():
            return "エラー: ワークスペース内の .py ファイルを指定してください"
        done = subprocess.run([sys.executable, str(path)], capture_output=True,
                              text=True, timeout=5)
        return done.stdout or done.stderr
    return f"エラー: 未知のツール {name}"


@dataclass
class Harness:
    model: MockModel
    tool_order: list[str] = field(default_factory=lambda: ["read_file", "list_files", "run_command"])
    history: list[str] = field(default_factory=list)  # "user: ..." / "tool: ..." 等
    requests: list[Request] = field(default_factory=list)
    trace: list[dict] = field(default_factory=list)
    max_steps: int = 6

    def build_request(self, user_text: str) -> Request:
        tools = "\n".join(TOOL_DEFS[name] for name in self.tool_order)
        blocks = [
            Block("system", SYSTEM, stable=True),
            Block("tools", tools, stable=True),
            Block("skills", SKILL_CATALOG, stable="usually"),
            Block("history", "\n".join(self.history) or "（なし）", stable=False),
            Block("user", user_text, stable=False),
        ]
        return Request(blocks)

    def run_turn(self, user_text: str, approve=lambda name, args: True) -> str:
        """1ターン: 組み立て→呼ぶ→(承認→ツール実行→履歴へ足す→組み立て直す)*→最終回答。"""
        for step in range(self.max_steps):
            request = self.build_request(user_text)
            self.requests.append(request)
            prev = self.requests[-2].text if len(self.requests) >= 2 else ""
            self.trace.append({
                "event": "model_call", "step": step, "chars": request.chars,
                "blocks": [{"name": b.name, "chars": b.chars, "stable": b.stable}
                           for b in request.blocks],
                "common_prefix_with_prev": common_prefix(prev, request.text) if prev else None,
            })
            reply = self.model(request)
            if reply["type"] == "final":
                self.history.append(f"user: {user_text}")
                self.history.append(f"assistant: {reply['text']}")
                self.trace.append({"event": "final", "text": reply["text"]})
                return reply["text"]
            name, args = reply["name"], reply["args"]
            if not approve(name, args):
                result = "（利用者が拒否）"
            else:
                result = run_tool(name, args)
            self.trace.append({"event": "tool", "name": name, "args": args,
                               "result_chars": len(result)})
            # ツール結果は履歴の末尾へ足す。次のリクエストでは history ブロックに入る。
            self.history.append(f"user: {user_text}" if step == 0 else "assistant: （ツール呼び出し）")
            self.history.append(f"tool[{name}]: {result}")
            user_text = "（ツール結果を踏まえて続けてください）"
        raise RuntimeError("max_steps に達しました")

    def save_trace(self, path: Path) -> None:
        path.write_text(
            "\n".join(json.dumps(t, ensure_ascii=False) for t in self.trace) + "\n",
            encoding="utf-8")

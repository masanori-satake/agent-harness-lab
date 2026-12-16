"""Phase 1 実験 E1〜E3 を実行し、読めるレポートを出す。

E1: ツール結果は次のリクエストのどこへ入るか
E2: 履歴が伸びると送信量はどう増えるか
E3: ツール定義の順序を変えると共通接頭辞はどこで途切れるか
"""
from pathlib import Path

from harness import Harness, MockModel, common_prefix

ROOT = Path(__file__).parent
lines = []


def out(s=""):
    lines.append(s)
    print(s)


def block_table(request):
    out("| ブロック | 文字数 | 変わり方 |")
    out("|---|---:|---|")
    for b in request.blocks:
        kind = {True: "毎回同じ内容", "usually": "ふだんは同じ・選択や追加で変わる",
                False: "ターンごとに変わる"}[b.stable]
        out(f"| {b.name} | {b.chars} | {kind} |")
    out(f"| **合計（見出し込み）** | **{request.chars}** | |")


out("# Phase 1 実験結果（E1〜E3）")
out()
out("モックモデル使用。数値は文字数（トークン数の近似ではない）。")
out()

# --- E1 ---
out("## E1: ツール結果は次のリクエストのどこへ入るか")
out()
h = Harness(MockModel([("tool", "read_file", {"path": "notes.txt"})], final_text="要点は、モデルは覚えておらず、ハーネスが毎回組み立て直して送ることです。キャッシュは記憶ではなく、共通接頭辞の再利用です。"))
answer = h.run_turn("notes.txt を読んで、要点を教えて")
out(f"最終回答: {answer}")
out(f"モデル呼び出し回数: {len(h.requests)} 回（ツール要求 → 結果を足して再送）")
out()
out("1回目のリクエスト:")
out()
block_table(h.requests[0])
out()
out("2回目のリクエスト（ツール結果入り）:")
out()
block_table(h.requests[1])
out()
cp = common_prefix(h.requests[0].text, h.requests[1].text)
ratio = cp / h.requests[0].chars
out(f"共通接頭辞: {cp} 文字 / 1回目 {h.requests[0].chars} 文字（{ratio:.0%} が前回と同一の接頭辞）")
out()
out("観察: ツール結果は history ブロックの末尾へ足される。"
    "system / tools / skills は変わらないため、接頭辞は history の途中まで一致する。"
    "ただし user ブロックの文面が変わるため、末尾は一致しない。")
out()
h.save_trace(ROOT / "logs" / "e1-trace.jsonl")

# --- E2 ---
out("## E2: 履歴が伸びると送信量はどう増えるか")
out()
h2 = Harness(MockModel([], final_text="コンテキストを組み立て、ツール実行と履歴保存を担うことです。"))
out("| ターン | 送信文字数 | うち history | 共通接頭辞（前回比） |")
out("|---:|---:|---:|---:|")
for i in range(1, 7):
    h2.run_turn(f"質問{i}: ハーネスの役割を一言で。")
    req = h2.requests[-1]
    hist = next(b.chars for b in req.blocks if b.name == "history")
    if len(h2.requests) >= 2:
        prev = h2.requests[-2].text
        cp = common_prefix(prev, req.text)
        out(f"| {i} | {req.chars} | {hist} | {cp} 文字（{cp / len(prev):.0%}） |")
    else:
        out(f"| {i} | {req.chars} | {hist} | — |")
out()
out("観察: 毎回ほぼ全部を送り直すため、送信量は履歴の分だけ単調に増える。"
    "増分は「前ターンの user + assistant」の長さそのもの。"
    "接頭辞は history の途中まで一致するので、キャッシュが効く余地は大きい。")
out()
h2.save_trace(ROOT / "logs" / "e2-trace.jsonl")

# --- E3 ---
out("## E3: ツール定義の順序を変えると共通接頭辞はどこで途切れるか")
out()
base = Harness(MockModel([], final_text="こんにちは。何をお手伝いしましょうか。"))
base.run_turn("こんにちは")
same = Harness(MockModel([], final_text="こんにちは。何をお手伝いしましょうか。"))
same.run_turn("こんにちは")
swapped = Harness(MockModel([], final_text="こんにちは。何をお手伝いしましょうか。"), tool_order=["list_files", "read_file", "run_command"])
swapped.run_turn("こんにちは")
a, b, c = base.requests[0].text, same.requests[0].text, swapped.requests[0].text
out(f"- 同じ順序: 共通接頭辞 {common_prefix(a, b)} / {len(a)} 文字（完全一致）")
cp = common_prefix(a, c)
out(f"- 順序を入れ替え: 共通接頭辞 {cp} / {len(a)} 文字（{cp / len(a):.0%}）")
out(f"- 途切れる位置の前後: …{a[max(0, cp - 20):cp]}【ここで分岐】{a[cp:cp + 30]}…")
out()
out("観察: 内容が同じでも、並び順が変わるだけで tools ブロックの先頭で接頭辞が途切れる。"
    "それより後ろ（skills カタログや history、user）が同一でも、接頭辞としては再利用できない。"
    "毎回同じ内容のブロックの順序を固定すること自体がキャッシュ対策になる。")
out()

report = ROOT / "docs" / "experiments" / "phase1-e1-e3.md"
report.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"\nレポート: {report}")

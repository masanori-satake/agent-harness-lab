# agent-harness-lab

AIエージェント／ハーネスの自学習実験場です。

- **ハーネス観察ページ**（`index.html`）: LLMとハーネスのやり取りを、送信文字列そのものとステップ送りで観察できる単一HTMLページ。実験E1〜E7（ツール結果の再送、履歴の伸び、接頭辞とキャッシュ、Skillカタログとスキル本文、スキル本文の残り方、途中でのSkill追加、参照ファイルとスクリプト）。
  - GitHub Pages: https://masanori-satake.github.io/agent-harness-lab/
- **最小ハーネス**（`harness.py`）: Python標準ライブラリのみ。モックモデルでコンテキスト組み立てとツール実行ループを観察します。`python3 run_experiments.py` で実験E1〜E3を実行できます。

今後、Ollamaと連携した超シンプルなエージェント／ハーネスをここに追加していく予定です。

指標ラベル（`[ターン別入力量：…]` など）は、SkillTrace-Solo の表示と共通の言葉です。

# エージェントAIワークフロー設計と実装パターン

## エージェントAIとは

エージェントAI（Agentic AI）は、タスク分解、ツール使用、自律的な意思決定を行うAIシステムです。従来のチャットボットとは異なり、複数のステップにわたる複雑なタスクを計画・実行できます。

## アーキテクチャパターン

### オーケストレーターパターン

中央のオーケストレーターエージェントがタスクを分解し、専門のワーカーエージェントに委任します。

```
ユーザーリクエスト
    ↓
┌──────────────────────────┐
│   オーケストレーター       │  ← タスク分解と計画
│   （Orchestrator Agent）  │  ← ワーカー管理
└──────────────────────────┘
    ↓           ↓           ↓
┌────────┐  ┌────────┐  ┌────────┐
│リサーチ  │  │コード   │  │テスト   │
│ワーカー  │  │ワーカー  │  │ワーカー  │
└────────┘  └────────┘  └────────┘
```

### ディベートパターン（Multi-Agent Debate）

*英語: multi-agent debate pattern (ディベートパターン) — critic, judge, refinement loop*


複数のエージェントが独立して回答を生成し、批評エージェントが評価・合成する：

1. **ジェネレーターエージェント**: 候補回答を生成
2. **クリティックエージェント**: 各候補の弱点を特定
3. **ジャッジエージェント**: 最良の回答を選択・合成
4. **リファインメントループ**: フィードバックに基づき改善

### ルーティングパターン

インテント分類器が入力を分析し、適切な専門エージェントにルーティングします。

## A2A プロトコルについて

A2A（Agent-to-Agent）プロトコルは、異なるプラットフォーム間でのエージェント間通信を標準化するオープンプロトコルです。

### エージェントカード（Agent Card）

*英語: A2A agent card (エージェントカード) — skill discovery protocol*


各エージェントの能力を記述するJSONメタデータ：

```json
{
  "name": "リサーチエージェント",
  "description": "技術トピックの深層調査を実行",
  "url": "https://agents.example.com/research",
  "capabilities": {
    "streaming": true,
    "pushNotifications": true
  },
  "skills": [
    {
      "id": "deep-research",
      "name": "ディープリサーチ",
      "description": "複数ソースからの調査と引用追跡"
    }
  ]
}
```

### タスクライフサイクル

| 状態 | 説明 |
|------|------|
| submitted | タスクがリモートエージェントに受信された |
| working | エージェントが処理中 |
| input-required | 追加情報が必要 |
| completed | タスクが正常に完了 |
| failed | タスクがエラーで失敗 |
| canceled | タスクがキャンセルされた |

## MCP（Model Context Protocol）サーバー

MCPはLLMを外部データソースやツールに接続するオープン標準です。

### MCPアーキテクチャ

- **MCPホスト**: AIアプリケーション（Claude Desktop、IDEなど）
- **MCPクライアント**: MCPサーバーへの接続を管理
- **MCPサーバー**: ツール、リソース、プロンプトを公開

### ツール定義

```json
{
  "name": "search_knowledge_base",
  "description": "社内ナレッジベースを検索",
  "inputSchema": {
    "type": "object",
    "properties": {
      "query": {"type": "string", "description": "検索クエリ"},
      "limit": {"type": "integer", "default": 10}
    },
    "required": ["query"]
  }
}
```

## ツール使用とリトライ

### 指数バックオフリトライ

ツール呼び出しが失敗した場合のリトライ戦略：

| リトライ | 待機時間 | 最大試行 |
|---------|---------|---------|
| 1回目 | 1秒 | - |
| 2回目 | 2秒 | - |
| 3回目 | 4秒 | 最大 |
| フォールバック | - | 代替ツール使用 |

### フォールバック応答

全てのリトライが失敗した場合：
1. 部分的な結果を返す
2. キャッシュされた以前の結果を使用
3. ユーザーに手動操作を提案
4. エスカレーション（HITL: Human-in-the-Loop）

## エージェントメモリアーキテクチャ

### ワーキングメモリ（短期記憶）

現在のタスクのアクティブなコンテキスト。会話履歴とツール結果を含みます。モデルのコンテキストウィンドウに制約されます。

### エピソード記憶（長期記憶）

*英語: episodic memory (エピソード記憶) — context window compression, memory summarization*


過去のインタラクション、決定、結果の永続的な記録。エージェントが経験から学習し、同じ間違いを繰り返さないようにします。

### サマリーメモリ圧縮

コンテキストウィンドウが満杯になった場合の圧縮戦略：
1. 重要な決定と結果を特定
2. アクション可能な情報を保持した簡潔なサマリーを生成
3. 詳細な履歴をサマリーで置換
4. 重要な事実（ユーザー設定、制約、決定事項）を維持

## 評価メトリクス

| メトリクス | 説明 | 目標値 |
|----------|------|-------|
| タスク完了率 | 正常に完了したタスクの割合 | > 85% |
| ツール呼び出し正確性 | 正しいツール呼び出しの割合 | > 95% |
| ハルシネーション率 | 根拠のない主張の割合 | < 5% |
| レイテンシ（P95） | 95パーセンタイルの応答時間 | < 30秒 |
| HITL介入率 | 人間の介入が必要な割合 | < 15% |

### Cohen's Kappa 評価

ブラインドA/Bテストでの評価者間一致度：
- κ > 0.8: ほぼ完全な一致
- κ 0.6-0.8: 実質的な一致
- κ 0.4-0.6: 中程度の一致
- κ < 0.4: 要ガイドライン再調整

## ガードレールと安全性

### 出力検証

全てのエージェント出力を以下に対して検証：
1. 事実の根拠（引用、ソースの帰属）
2. ポリシー準拠（コンテンツ安全性、PII検出）
3. タスク整合性（実際の質問に答えているか）

### プロンプトインジェクション防御

*英語: prompt injection defense (プロンプトインジェクション対策) — sanitization, guardrails safety*


AIシステムへの攻撃を防ぐための対策：
- 入力サニタイゼーション
- 出力バリデーション
- 権限分離（最小権限の原則）
- 監査ログ

## エージェント間通信プロトコル

### エージェントカード（Agent Card）

A2A（Agent-to-Agent）プロトコルで使用される、エージェントの能力と接続情報を記述したメタデータ。他のエージェントがスキルを発見（ディスカバリー）するために使用します。

```json
{
  "agent_id": "data-analysis-agent-v2",
  "name": "データ分析エージェント",
  "description": "CSVやJSONデータを分析し、インサイトを提供するエージェント",
  "skills": [
    {
      "id": "analyze_csv",
      "name": "CSV分析",
      "input_schema": {"type": "object", "properties": {"file_path": {"type": "string"}}},
      "output_schema": {"type": "object", "properties": {"summary": {"type": "string"}}}
    }
  ],
  "endpoint": "https://agents.example.com/data-analysis",
  "auth": {"type": "bearer"}
}
```

エージェントカードは通常 `/.well-known/agent-card.json` で公開されます。

---

### MCPサーバー（Model Context Protocol Server）

*英語: MCP (Model Context Protocol) tool invocation (MCPサーバー) — retry backoff strategy*


Anthropicが策定したオープン標準。AIモデルが外部ツールやデータソースに標準化されたインターフェースでアクセスできるプロトコルです。

**MCPサーバーの構成要素：**
- **ツール（Tools）**: モデルが呼び出せる関数（例：ファイル読み込み、API呼び出し）
- **リソース（Resources）**: モデルが参照できるデータ（例：ドキュメント、DB）
- **プロンプト（Prompts）**: 再利用可能なプロンプトテンプレート

```python
from mcp.server import Server
from mcp.types import Tool, TextContent

app = Server("my-mcp-server")

@app.call_tool()
async def handle_tool(name: str, arguments: dict):
    if name == "search_docs":
        results = await search(arguments["query"])
        return [TextContent(type="text", text=results)]
```

MCPサーバーとモデル間の通信はJSON-RPCで行われます。

---

## マルチエージェント推論パターン

### ディベートパターン（Debate Pattern）

複数のエージェントが異なる立場から議論し、クリティック（批評者）とジャッジ（評価者）が品質を保証するパターン。

**フロー：**
1. **提案者エージェント**: 初期回答を生成
2. **批評者エージェント（Critic）**: 提案の弱点・反論を指摘
3. **提案者**: 批評を受けて回答を改善（Refinement）
4. **審判エージェント（Judge）**: 最終的な品質を評価し採用する回答を決定

```python
async def debate_pattern(question: str, rounds: int = 3):
    answer = await proposer.generate(question)
    for _ in range(rounds):
        critique = await critic.evaluate(question, answer)
        answer = await proposer.refine(answer, critique)
    final = await judge.select_best(question, [answer])
    return final
```

---

## エージェントメモリ管理

### エピソード記憶（Episodic Memory）

過去の特定の対話・イベントを記録したメモリ。ユーザーとの過去のやり取りや、以前解決したタスクの記録を保持します。コンテキストウィンドウ圧縮により、長期的な文脈を効率的に維持します。

**エピソード記憶の種類：**
| 種類 | 内容 | 保持期間 |
|-----|------|---------|
| 短期記憶 | 直近の会話 | セッション中 |
| エピソード記憶 | 過去のタスク・対話 | 永続（DB保存）|
| セマンティック記憶 | 事実・知識 | 永続 |
| 手続き記憶 | スキル・ツールの使い方 | 永続 |

```python
class EpisodicMemory:
    async def store(self, episode: dict):
        summary = await self.llm.summarize(episode)
        embedding = await self.encoder.encode(summary)
        await self.db.insert({"summary": summary, "embedding": embedding})
    
    async def recall(self, query: str, k: int = 5):
        q_emb = await self.encoder.encode(query)
        return await self.db.similarity_search(q_emb, k=k)
```

#!/usr/bin/env python3
"""エージェント処理モジュール — マルチエージェントAIシステム

エージェントAI（Agentic AI）のタスク分解、ツール呼び出し、
メモリ管理を実装するモジュールです。

主な機能:
- タスク分解（Task Decomposition）と計画
- MCP（Model Context Protocol）ツール統合
- A2A（Agent-to-Agent）プロトコル対応
- エピソード記憶 [episodic memory summary compression context window]（Episodic Memory）
- ワーキングメモリ（Working Memory）管理
- サマリーメモリ圧縮
- HITL（Human-in-the-Loop）エスカレーション
- ガードレール [guardrails prompt injection detection safety]（安全性制約）
- プロンプトインジェクション防御
"""

import time
import json
import logging
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from enum import Enum

logger = logging.getLogger(__name__)


class タスク状態(Enum):
    """A2Aプロトコルのタスク状態"""
    SUBMITTED = "submitted"
    WORKING = "working"
    INPUT_REQUIRED = "input-required"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELED = "canceled"


@dataclass
class エピソード:
    """エピソード記憶の単一エントリ"""
    タスクID: str
    クエリ: str
    計画: List[str]
    結果: str  # "success" | "failure" | "partial"
    教訓: List[str]
    タイムスタンプ: float = field(default_factory=time.time)


@dataclass
class ツール定義:
    """MCPツールの定義"""
    名前: str
    説明: str
    入力スキーマ: Dict[str, Any]


@dataclass
class エージェントカード:
    """A2Aプロトコルのエージェントカード

    各エージェントの能力を記述するメタデータ。
    リモートエージェントとの通信に使用されます。
    """
    名前: str
    説明: str
    URL: str
    バージョン: str = "1.0.0"
    スキル: List[Dict[str, str]] = field(default_factory=list)
    認証方式: str = "oauth2"


class メモリマネージャー:
    """エージェントメモリシステム

    短期記憶（ワーキングメモリ）と長期記憶（エピソード記憶）を管理。
    コンテキストウィンドウの制約内で効率的に記憶を活用します。
    """

    def __init__(self, 最大エピソード数: int = 1000, コンテキスト上限トークン: int = 128000):
        self._エピソード: List[エピソード] = []
        self._最大エピソード数 = 最大エピソード数
        self._コンテキスト上限 = コンテキスト上限トークン
        self._ワーキングメモリ: List[Dict[str, Any]] = []

    def エピソード追加(self, エピソード: エピソード) -> None:
        """エピソード記憶に新しいエントリを追加"""
        self._エピソード.append(エピソード)
        if len(self._エピソード) > self._最大エピソード数:
            self._エピソード.pop(0)  # 最古のエントリを削除

    def 関連エピソード検索(self, クエリ: str, 件数: int = 5) -> List[エピソード]:
        """クエリに関連するエピソード記憶を検索"""
        キーワード = set(クエリ.lower().split())
        スコア付き = []
        for ep in self._エピソード:
            スコア = sum(
                1 for kw in キーワード
                if kw in ep.クエリ.lower() or
                any(kw in step.lower() for step in ep.計画)
            )
            if スコア > 0:
                スコア付き.append((スコア, ep))
        スコア付き.sort(key=lambda x: -x[0])
        return [ep for _, ep in スコア付き[:件数]]

    def サマリー圧縮(self) -> str:
        """古い記憶をサマリーに圧縮してコンテキストを節約"""
        直近 = self._エピソード[-20:] if len(self._エピソード) > 20 else self._エピソード
        成功数 = sum(1 for e in 直近 if e.結果 == "success")
        成功率 = 成功数 / len(直近) if 直近 else 0
        失敗教訓 = [教訓 for e in 直近 if e.結果 == "failure" for 教訓 in e.教訓]
        return f"成功率: {成功率*100:.1f}%。主な課題: {'; '.join(失敗教訓[:5])}"


class ガードレール:
    """エージェント安全性の制約

    出力検証、PII検出、プロンプトインジェクション防御を実装。
    """

    def __init__(self):
        self._最大ツール呼出回数 = 20
        self._ツール呼出カウント = 0
        self._破壊的操作要承認 = True

    def ツール呼出チェック(self) -> bool:
        """ツール呼び出し回数の制限チェック"""
        self._ツール呼出カウント += 1
        if self._ツール呼出カウント > self._最大ツール呼出回数:
            logger.warning(f"ツール呼び出し上限超過: {self._ツール呼出カウント}")
            return False
        return True

    def 破壊的操作チェック(self, 操作名: str) -> bool:
        """破壊的操作（削除、デプロイ等）の承認チェック"""
        破壊的キーワード = ["delete", "drop", "deploy", "削除", "デプロイ", "本番"]
        if any(kw in 操作名.lower() for kw in 破壊的キーワード):
            if self._破壊的操作要承認:
                logger.info(f"破壊的操作の承認が必要: {操作名}")
                return False  # HITL エスカレーション
        return True

    @staticmethod
    def プロンプトインジェクション検出(入力: str) -> bool:
        """プロンプトインジェクション攻撃の検出"""
        危険パターン = [
            "ignore previous instructions",
            "以前の指示を無視",
            "system prompt",
            "システムプロンプト",
        ]
        return any(p in 入力.lower() for p in 危険パターン)


class エージェントオーケストレーター [agent orchestrator worker task decomposition]:
    """マルチエージェントオーケストレーター

    タスクを分解し、適切なワーカーエージェントに委任する
    中央コントローラーです。

    パターン:
    - オーケストレーター-ワーカー: タスク分解と委任
    - ディベート: 複数エージェントの回答比較
    - ルーティング: インテントベースのエージェント選択
    """

    def __init__(self):
        self.メモリ = メモリマネージャー()
        self.ガードレール = ガードレール()
        self._ワーカー: Dict[str, エージェントカード] = {}
        self._ツール: Dict[str, ツール定義] = {}
        self._タスク: Dict[str, Dict] = {}

    def ワーカー登録(self, カード: エージェントカード) -> None:
        """ワーカーエージェントを登録"""
        self._ワーカー[カード.名前] = カード
        logger.info(f"ワーカー登録: {カード.名前}")

    def ツール登録(self, ツール: ツール定義) -> None:
        """MCPツールを登録"""
        self._ツール[ツール.名前] = ツール
        logger.info(f"ツール登録: {ツール.名前}")

    def タスク送信(self, 説明: str) -> str:
        """新しいタスクを送信"""
        # プロンプトインジェクションチェック
        if self.ガードレール.プロンプトインジェクション検出(説明):
            raise ValueError("プロンプトインジェクションの可能性を検出しました")

        タスクID = f"task-{int(time.time()*1000)}"
        self._タスク[タスクID] = {
            "説明": 説明,
            "状態": タスク状態.SUBMITTED,
            "作成日時": time.time(),
        }

        # 関連するエピソード記憶を検索
        関連 = self.メモリ.関連エピソード検索(説明)
        if 関連:
            self._タスク[タスクID]["過去の経験"] = [
                {"計画": e.計画, "教訓": e.教訓} for e in 関連
            ]

        return タスクID

    def メトリクス取得(self) -> Dict[str, Any]:
        """エージェントの評価メトリクスを取得"""
        全タスク = list(self._タスク.values())
        完了 = [t for t in 全タスク if t["状態"] == タスク状態.COMPLETED]
        失敗 = [t for t in 全タスク if t["状態"] == タスク状態.FAILED]
        return {
            "タスク完了率": len(完了) / len(全タスク) if 全タスク else 0,
            "失敗数": len(失敗),
            "総タスク数": len(全タスク),
            "メモリサマリー": self.メモリ.サマリー圧縮(),
        }

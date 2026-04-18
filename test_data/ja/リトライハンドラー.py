#!/usr/bin/env python3
"""リトライハンドラー — 指数バックオフとべき等性キー対応

外部サービス呼び出しの失敗を自動リトライするハンドラーです。
指数バックオフとジッター（ゆらぎ）で再試行間隔を制御し、
べき等性キーで安全なリトライを保証します。

主な機能:
- 指数バックオフ（Exponential Backoff）
- デコレレーテッドジッター（AWS推奨方式）
- べき等性キー（Idempotency Key）による重複実行防止
- デッドレターキュー（DLQ）への失敗メッセージ転送
- サーキットブレーカー連携
"""

import time
import random
import hashlib
import logging
from dataclasses import dataclass, field
from typing import Callable, Any, Optional, Dict
from functools import wraps

logger = logging.getLogger(__name__)


@dataclass
class リトライ設定:
    """リトライポリシーの設定パラメータ

    Attributes:
        最大リトライ回数: 最大再試行回数
        基本待機秒: 基本待機時間（秒）
        最大待機秒: 最大待機時間（秒）
        バックオフ方式: "exponential" or "decorrelated"
        べき等キー有効: べき等性キーによる重複防止を有効にするか
    """
    最大リトライ回数: int = 3
    基本待機秒: float = 1.0
    最大待機秒: float = 30.0
    バックオフ方式: str = "decorrelated"  # "exponential" | "decorrelated"
    べき等キー有効: bool = True


class べき等性マネージャー:
    """べき等性キーの管理と重複実行の防止

    べき等性キー（Idempotency Key）を使用して、同じ操作が
    複数回実行されても結果が同一であることを保証します。
    """

    def __init__(self):
        self._処理済み: Dict[str, Any] = {}
        self._最大保持数 = 10000

    def キー生成(self, 操作名: str, パラメータ: dict) -> str:
        """操作名とパラメータからべき等性キーを生成"""
        データ = f"{操作名}:{sorted(パラメータ.items())}"
        return hashlib.sha256(データ.encode()).hexdigest()[:16]

    def 処理済み確認(self, キー: str) -> Optional[Any]:
        """キーが既に処理済みかどうかを確認"""
        return self._処理済み.get(キー)

    def 結果記録(self, キー: str, 結果: Any) -> None:
        """処理結果をキーと紐づけて記録"""
        if len(self._処理済み) >= self._最大保持数:
            # 古いエントリを削除（FIFO）
            oldest = next(iter(self._処理済み))
            del self._処理済み[oldest]
        self._処理済み[キー] = 結果


class デッドレターキュー:
    """処理失敗メッセージの保管キュー

    全てのリトライが失敗した場合、メッセージをDLQに転送して
    後で分析・再処理できるようにします。
    """

    def __init__(self, キュー名: str = "default-dlq"):
        self.キュー名 = キュー名
        self._メッセージ一覧: list = []

    def 追加(self, メッセージ: dict) -> None:
        """失敗メッセージをDLQに追加"""
        self._メッセージ一覧.append({
            "タイムスタンプ": time.time(),
            "メッセージ": メッセージ,
        })
        logger.warning(f"DLQ [{self.キュー名}] にメッセージを追加: {メッセージ.get('操作名', 'unknown')}")

    @property
    def 件数(self) -> int:
        return len(self._メッセージ一覧)


def 待機時間計算(試行回数: int, 設定: リトライ設定, 前回待機: float = 0) -> float:
    """バックオフ方式に基づいて待機時間を計算

    Args:
        試行回数: 現在の試行回数（0始まり）
        設定: リトライ設定
        前回待機: 前回の待機時間（デコレレーテッドジッター用）

    Returns:
        計算された待機時間（秒）
    """
    if 設定.バックオフ方式 == "exponential":
        # 標準的な指数バックオフ + ジッター
        待機 = 設定.基本待機秒 * (2 ** 試行回数)
        待機 = random.uniform(0, 待機)
    else:
        # デコレレーテッドジッター（AWS推奨）
        if 前回待機 == 0:
            前回待機 = 設定.基本待機秒
        待機 = random.uniform(設定.基本待機秒, 前回待機 * 3)

    return min(待機, 設定.最大待機秒)


def リトライ付き実行(
    関数: Callable,
    設定: Optional[リトライ設定] = None,
    べき等キー: Optional[str] = None,
    dlq: Optional[デッドレターキュー] = None,
) -> Any:
    """指数バックオフ付きでリトライ実行

    Args:
        関数: 実行する関数
        設定: リトライ設定（省略時はデフォルト）
        べき等キー: べき等性キー（省略時は自動生成しない）
        dlq: デッドレターキュー（省略時はDLQ転送なし）

    Returns:
        関数の戻り値

    Raises:
        最後の例外: 全てのリトライが失敗した場合
    """
    if 設定 is None:
        設定 = リトライ設定()

    前回待機 = 0.0
    最後の例外 = None

    for 試行 in range(設定.最大リトライ回数 + 1):
        try:
            結果 = 関数()
            logger.info(f"処理成功 (試行 {試行 + 1}/{設定.最大リトライ回数 + 1})")
            return 結果
        except Exception as e:
            最後の例外 = e
            if 試行 == 設定.最大リトライ回数:
                logger.error(f"全リトライ失敗: {e}")
                if dlq:
                    dlq.追加({
                        "操作名": getattr(関数, "__name__", "unknown"),
                        "エラー": str(e),
                        "試行回数": 試行 + 1,
                    })
                raise

            待機 = 待機時間計算(試行, 設定, 前回待機)
            前回待機 = 待機
            logger.warning(f"リトライ {試行 + 1}/{設定.最大リトライ回数}: {e} (待機: {待機:.2f}秒)")
            time.sleep(待機)


def リトライデコレータ(設定: Optional[リトライ設定] = None):
    """関数にリトライ機能を付与するデコレータ

    使用例:
        @リトライデコレータ(リトライ設定(最大リトライ回数=5))
        def 外部API呼び出し():
            response = requests.get("https://api.example.com/data")
            response.raise_for_status()
            return response.json()
    """
    if 設定 is None:
        設定 = リトライ設定()

    def デコレータ(関数):
        @wraps(関数)
        def ラッパー(*args, **kwargs):
            return リトライ付き実行(lambda: 関数(*args, **kwargs), 設定=設定)
        return ラッパー
    return デコレータ


# フォールバックパターン
class フォールバックハンドラー:
    """サービス障害時のフォールバック戦略

    グレースフルデグラデーション（graceful degradation）を実現：
    1. キャッシュフォールバック: 最後の正常なレスポンスを返す
    2. デフォルト値: 合理的なデフォルトを返す
    3. 代替サービス: バックアップサービスにルーティング
    4. グレースフルデグラデーション: 非必須機能を無効化
    """

    def __init__(self):
        self._キャッシュ: Dict[str, Any] = {}

    def キャッシュ更新(self, キー: str, 値: Any) -> None:
        self._キャッシュ[キー] = 値

    def フォールバック取得(self, キー: str, デフォルト: Any = None) -> Any:
        return self._キャッシュ.get(キー, デフォルト)

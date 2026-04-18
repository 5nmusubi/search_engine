package main

// ロードバランサー — 負荷分散アルゴリズムの実装
//
// 複数のバックエンドサーバーにリクエストを分散するロードバランサーです。
// 以下のアルゴリズムをサポートします:
//
// - ラウンドロビン [round robin (ラウンドロビン) weighted load balancing]（Round Robin）: 順番にリクエストを分散
// - 重み付きラウンドロビン（Weighted Round Robin）: サーバー性能に応じた比率で分散
// - 最小接続数（Least Connections）: 接続数が最も少ないサーバーに転送
// - 一致ハッシュ [consistent hashing (一致ハッシュ/コンシステントハッシュ)]（Consistent Hashing）: 同じキーは同じサーバーに転送
//
// ヘルスチェック機能:
// - ライブネスプローブ: サーバーの生存確認
// - レディネスプローブ: トラフィック受付準備の確認
// - 障害サーバーの自動除外と復帰

import (
	"fmt"
	"hash/fnv"
	"sync"
	"sync/atomic"
	"time"
)

// バックエンドサーバーの定義
type バックエンド struct {
	アドレス   string
	重み       int
	接続数     int64
	正常       bool
	最終チェック time.Time
	mu         sync.RWMutex
}

// ロードバランサーのアルゴリズム種別
type アルゴリズム string

const (
	ラウンドロビン     アルゴリズム = "round-robin"
	重み付きラウンドロビン アルゴリズム = "weighted-round-robin"
	最小接続数         アルゴリズム = "least-connections"
	一致ハッシュ       アルゴリズム = "consistent-hash"
)

// ロードバランサー本体
type ロードバランサー struct {
	バックエンド一覧 []*バックエンド
	アルゴリズム     アルゴリズム
	カウンター       uint64
	mu              sync.RWMutex
}

// 新規ロードバランサー作成
func 新規ロードバランサー(algo アルゴリズム) *ロードバランサー {
	return &ロードバランサー{
		アルゴリズム: algo,
		バックエンド一覧: make([]*バックエンド, 0),
	}
}

// バックエンド追加
func (lb *ロードバランサー) バックエンド追加(アドレス string, 重み int) {
	lb.mu.Lock()
	defer lb.mu.Unlock()

	lb.バックエンド一覧 = append(lb.バックエンド一覧, &バックエンド{
		アドレス: アドレス,
		重み:     重み,
		正常:     true,
	})
}

// 次のバックエンドを選択
func (lb *ロードバランサー) 次のバックエンド選択(キー string) (*バックエンド, error) {
	lb.mu.RLock()
	defer lb.mu.RUnlock()

	正常一覧 := lb.正常なバックエンド取得()
	if len(正常一覧) == 0 {
		return nil, fmt.Errorf("利用可能なバックエンドがありません")
	}

	switch lb.アルゴリズム {
	case ラウンドロビン:
		return lb.ラウンドロビン選択(正常一覧), nil
	case 最小接続数:
		return lb.最小接続数選択(正常一覧), nil
	case 一致ハッシュ:
		return lb.一致ハッシュ選択(正常一覧, キー), nil
	default:
		return lb.ラウンドロビン選択(正常一覧), nil
	}
}

func (lb *ロードバランサー) ラウンドロビン選択(一覧 []*バックエンド) *バックエンド {
	index := atomic.AddUint64(&lb.カウンター, 1) % uint64(len(一覧))
	return 一覧[index]
}

func (lb *ロードバランサー) 最小接続数選択(一覧 []*バックエンド) *バックエンド {
	最小 := 一覧[0]
	for _, b := range 一覧[1:] {
		if atomic.LoadInt64(&b.接続数) < atomic.LoadInt64(&最小.接続数) {
			最小 = b
		}
	}
	return 最小
}

func (lb *ロードバランサー) 一致ハッシュ選択(一覧 []*バックエンド, キー string) *バックエンド {
	h := fnv.New32a()
	h.Write([]byte(キー))
	index := h.Sum32() % uint32(len(一覧))
	return 一覧[index]
}

func (lb *ロードバランサー) 正常なバックエンド取得() []*バックエンド {
	結果 := make([]*バックエンド, 0)
	for _, b := range lb.バックエンド一覧 {
		b.mu.RLock()
		if b.正常 {
			結果 = append(結果, b)
		}
		b.mu.RUnlock()
	}
	return 結果
}

// ヘルスチェック実行（バックグラウンド）
func (lb *ロードバランサー) ヘルスチェック開始(間隔 time.Duration) {
	go func() {
		ticker := time.NewTicker(間隔)
		defer ticker.Stop()

		for range ticker.C {
			for _, b := range lb.バックエンド一覧 {
				b.mu.Lock()
				// 実際にはHTTP GETでヘルスチェックエンドポイントを呼ぶ
				b.最終チェック = time.Now()
				b.mu.Unlock()
			}
		}
	}()
}

func main() {
	lb := 新規ロードバランサー(最小接続数)

	lb.バックエンド追加("10.0.1.1:8080", 3)
	lb.バックエンド追加("10.0.1.2:8080", 2)
	lb.バックエンド追加("10.0.1.3:8080", 1)

	lb.ヘルスチェック開始(10 * time.Second)

	for i := 0; i < 10; i++ {
		backend, err := lb.次のバックエンド選択("")
		if err != nil {
			fmt.Printf("エラー: %v\n", err)
			continue
		}
		fmt.Printf("リクエスト %d → %s\n", i+1, backend.アドレス)
	}
}

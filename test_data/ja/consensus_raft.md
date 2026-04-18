# Raftコンセンサスアルゴリズム — 分散合意プロトコル
# Raft consensus leader election quorum distributed agreement

## 概要 (Overview)

Raftは分散システムにおけるコンセンサスアルゴリズムです。
Raft consensus is a distributed agreement protocol for replicated state machines.

## リーダー選出 (Leader Election)

# leader election: each node starts as follower, votes for candidates
# quorum: majority (n/2 + 1) of nodes must agree

クラスターの各ノードは以下のいずれかの役割を持ちます:
- **フォロワー (Follower)**: 通常の状態。リーダーからのハートビートを待つ
- **候補者 (Candidate)**: election timeout後にリーダー選出を開始
- **リーダー (Leader)**: クォーラム(多数決)で選出された唯一のコーディネーター

```
# Raft leader election algorithm
# term: logical clock, incremented on each election  
# vote: each node grants one vote per term (quorum required)
election_timeout = random.uniform(150, 300)  # ms

def request_vote(candidate_id, term):
    # grant vote if term > current_term and haven't voted yet
    if term > self.current_term and self.voted_for is None:
        self.voted_for = candidate_id
        return True  # vote granted
    return False  # vote rejected
```

## ログ複製 (Log Replication)

# log replication: leader appends entries, replicates to followers
# commit: entry committed when majority (quorum) acknowledges

リーダーはクライアントリクエストをログエントリとして受け取り、
フォロワーに複製します。エントリはクォーラム（過半数）が確認した時点でコミットされます。

## フォールトトレランス (Fault Tolerance)

# fault tolerance: cluster survives up to (n-1)/2 node failures
# split brain prevention: quorum requirement prevents split-brain

- クラスターサイズ3: 1ノード障害まで許容
- クラスターサイズ5: 2ノード障害まで許容
- ネットワーク分断: クォーラムを持つパーティションのみが継続してリーダーを維持

## etcd / Kubernetes での利用

# etcd uses Raft consensus for Kubernetes cluster state management
Kubernetesのコントロールプレーンはetcdを使用し、
etcdはRaftアルゴリズムでクラスター状態を一貫して管理します。

# CI/CD パイプライン自動化とDevOpsプラクティス

## CI（継続的インテグレーション）

### GitHub Actions ワークフロー

```yaml
name: CI Pipeline
on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: テスト実行
        run: |
          npm ci
          npm run lint
          npm run test:coverage
      - name: SAST（静的解析）
        uses: github/codeql-action/analyze@v3
        with:
          languages: javascript, typescript

  build:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - name: Dockerイメージビルド
        run: |
          docker build -t myapp:${{ github.sha }} .
          docker push gcr.io/my-project/myapp:${{ github.sha }}

  deploy-staging:
    needs: build
    runs-on: ubuntu-latest
    environment: staging
    steps:
      - name: ステージングデプロイ
        run: |
          kubectl set image deployment/myapp \
            myapp=gcr.io/my-project/myapp:${{ github.sha }}
```

## CD（継続的デリバリー / 継続的デプロイ）

### GitOps with ArgoCD

ArgoCD はGitリポジトリをシングルソースオブトゥルースとして使用し、Kubernetesクラスタの状態をGitの宣言的な定義と自動同期します。

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: myapp
spec:
  project: default
  source:
    repoURL: https://github.com/myorg/k8s-manifests
    targetRevision: main
    path: apps/myapp/overlays/production
  destination:
    server: https://kubernetes.default.svc
    namespace: production
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
```

### 承認ゲート（Approval Gate）

本番環境へのデプロイには手動承認を必須とする：

```yaml
deploy-production:
  needs: deploy-staging
  runs-on: ubuntu-latest
  environment:
    name: production
    url: https://app.example.com
  # GitHub環境の「必須レビュアー」設定で承認ゲートを実装
```

## テスト戦略

### テストピラミッド

| レベル | テスト種類 | 実行時間 | カバレッジ目標 |
|-------|----------|---------|-------------|
| ユニットテスト | 関数・メソッド単位 | ミリ秒 | > 80% |
| 結合テスト | コンポーネント間 | 秒 | > 60% |
| E2Eテスト | エンドツーエンド | 分 | クリティカルパス |
| コントラクトテスト | API契約 | 秒 | 全API |

### カオスエンジニアリング

本番環境の回復力をテストするための意図的な障害注入：

| 障害注入 | ツール | テスト対象 |
|---------|-------|---------|
| ネットワーク遅延 | tc netem | レイテンシ耐性 |
| Pod 停止 | Chaos Monkey | 自動復旧 |
| CPU 過負荷 | stress-ng | オートスケーリング |
| DNS 障害 | CoreDNS 設定変更 | フォールバック |

## コード品質

### SAST（静的アプリケーションセキュリティテスト）

コードを実行せずにセキュリティ脆弱性を検出。CI パイプラインに統合：

- **SonarQube**: 包括的なコード品質分析
- **CodeQL**: GitHubネイティブのセマンティック分析
- **Semgrep**: パターンベースの高速スキャン

### DAST（動的アプリケーションセキュリティテスト）

実行中のアプリケーションに対してセキュリティテストを実行：

- **OWASP ZAP**: オープンソースの動的スキャナー
- **Burp Suite**: 商用の包括的テストツール

## アーティファクト管理

### コンテナレジストリ

| レジストリ | プロバイダー | 特徴 |
|----------|-----------|------|
| GCR / Artifact Registry | GCP | Vulnerability Scanning 統合 |
| ECR | AWS | IAMベース認証 |
| ACR | Azure | AAD統合 |
| GitHub Container Registry | GitHub | GitHub Actions連携 |

### イメージセキュリティスキャン

```bash
# Trivy を使用したコンテナイメージスキャン
trivy image myapp:latest --severity HIGH,CRITICAL
```

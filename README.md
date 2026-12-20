# domainfinder

使われていないドメイン（未登録ドメイン）を探せるツールです。キーワードから候補ドメインを生成し、RDAP への問い合わせで登録状況の目安を調べます。

## できること

- キーワード入力から候補ドメインを生成（そのまま／接頭辞 `get` `try` `use` など／接尾辞 `ly` `hub` `lab` `hq` など／ハイフン連結）× TLD（`.com` `.net` `.org` `.io` `.jp` `.app` `.dev` など、APIでは選択可）
- ドメインを直接入力（複数行・カンマ区切り可、最大50件）して空きチェック
- API: `POST /api/generate`、`POST /api/check`、`GET /healthz`

## 判定の仕組みと限界（重要）

- 判定は主に RDAP（`https://rdap.org/domain/<domain>`）の応答に基づきます。200なら登録情報あり（登録済み）、404なら登録情報なし（未登録の可能性が高い）と表示し、通信エラーやレート制限（429）などでは「不明」と正直に表示します。DNS の応答有無も補助情報として併記します。
- これは参考判定であり、登録できることを保証しません。レジストリ側の反映遅れ、プレミアムドメイン、予約語などの事情で結果が変わることがあります。最終確認は必ずレジストラで行ってください。
- 1回のチェックは最大50件までです。同一ドメインへの短時間の再問い合わせはキャッシュで抑えます。

## ローカル起動

```bash
pip install -r requirements.txt
python app.py
# http://localhost:5000
```

本番想定の起動は `gunicorn app:app` です（`render.yaml` / `Procfile` 同梱）。

## テスト

```bash
pip install -r requirements-dev.txt
python -m pytest tests/
```

テストでは RDAP の実通信をモック化しているため、外部ネットワークに依存しません。

## API 例

```bash
curl -X POST localhost:5000/api/generate -H 'Content-Type: application/json' \
  -d '{"keyword":"sakuracafe","tlds":[".com",".jp"]}'
curl -X POST localhost:5000/api/check -H 'Content-Type: application/json' \
  -d '{"domains":["example.com","my-new-idea-12345.com"]}'
```

`status` は `available_likely`（登録できる可能性が高い）／`taken`（登録済み）／`unknown`（不明）のいずれかです。

## ライセンス

MIT License（`LICENSE` を参照）

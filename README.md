# ship-ops-aggregation-demo

仮想の船舶運航データ（AIS風テレメトリ）を時系列DB（InfluxDB）に蓄積し、運航レポートの集計を自動化する最小デモ。

「人が Excel で手作業している運航データの月次集計を、どうシステム化するか」を検証するためのプロトタイプです。3隻 × 24時間 × 1分間隔（4,320点）の位置・対地速度データを生成して書き込み、Flux クエリで次の2つを集計します。

- **船別・1時間ごとの平均速度**（ダウンサンプリング）
- **船別の稼働時間**（対地速度 > 0.5kt の時間の日次集計）

## Quickstart

```bash
# 1. InfluxDB 2.x をローカルに起動
docker run -d --name influxdb-demo -p 8086:8086 \
  -e DOCKER_INFLUXDB_INIT_MODE=setup \
  -e DOCKER_INFLUXDB_INIT_USERNAME=demo \
  -e DOCKER_INFLUXDB_INIT_PASSWORD=demopass123 \
  -e DOCKER_INFLUXDB_INIT_ORG=demo-org \
  -e DOCKER_INFLUXDB_INIT_BUCKET=ships \
  -e DOCKER_INFLUXDB_INIT_ADMIN_TOKEN=demo-token \
  influxdb:2.7

# 2. データ生成 → 書き込み → 集計 (uv が依存を自動解決)
uv run ship_demo.py
```

出力例:

```
書き込み完了: 4320点 (3隻 × 24h × 1分間隔)

=== 集計1: 船別・1時間ごとの平均速度(kt) 直近6時間 ===
  MMSI-431000001  07:00   12.0 kt
  MMSI-431000002  07:00   18.0 kt
  ...

=== 集計2: 船別の稼働時間 (sog > 0.5kt、直近24h) ===
  MMSI-431000001  稼働 17.9 時間 / 24h
  MMSI-431000002  稼働 19.9 時間 / 24h
```

グラフは http://localhost:8086 (demo / demopass123) の Data Explorer で確認できます。

※ トークン等の資格情報はローカルデモ専用です。

## 設計メモ — 手作業集計のシステム化を「入口・貯め方・出口」で考える

実務の運航データ集計は、船・機器ごとにフォーマットの違う CSV / 航海日誌（Noon Report）を人間がコピペ・目視で吸収し、月次レポートに転記する作業になりがちです。システム化の設計は出口から逆算します。

1. **出口（Serve）**: 誰が何を見るか。月次の船別稼働時間・航行距離・平均速度など。まず「現行の手作業レポートを自動で完全再現する」ことを最初のマイルストーンに置くと、移行期に手集計と突合して正しさを検証できる。
2. **貯め方（Store）**: キーは「船ID × 時刻」の追記型。時系列DBはタグ×時間窓の集計（`aggregateWindow`）と保持期間による自動間引きが組み込みで、この形に素直。ただしデータ量によっては RDB + 集計テーブルでも足りるため、「時系列DBが本当に必要か」はデータ量と集計パターンで検証して判断する（このデモはその検証の最小版）。
3. **入口（Ingest）**: 実務で最も重い層。フォーマット正規化・バリデーション・欠損/重複処理・船名の名寄せ。このデモでは生成データで代替している。

## 構成

- `ship_demo.py` — データ生成・書き込み・集計クエリ（uv のインラインスクリプト形式、依存: influxdb-client）

## License

MIT

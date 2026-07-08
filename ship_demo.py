# /// script
# requires-python = ">=3.10"
# dependencies = ["influxdb-client"]
# ///
"""仮想船舶運航データ(AIS風)を InfluxDB に書き込み、集計クエリを実行するデモ。

面談準備用 (2026-07-08): 「手作業の運航データ集計のシステム化」のミニチュア。
- 3隻 × 24時間 × 1分間隔 = 4,320点の時系列データを生成
- measurement: voyage, tags: ship_id, fields: lat/lon/sog(対地速度kt)
- 集計1: 船別・1時間ごとの平均速度 (ダウンサンプリング)
- 集計2: 船別の稼働時間 (sog > 0.5kt の時間) — 日次レポートの種
"""
import math
import random
from datetime import datetime, timedelta, timezone

from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS

URL = "http://localhost:8086"
TOKEN = "demo-token"
ORG = "demo-org"
BUCKET = "ships"

SHIPS = {
    "MMSI-431000001": {"base_speed": 12.0, "port_hours": (0, 6)},   # 夜間停泊
    "MMSI-431000002": {"base_speed": 18.0, "port_hours": (10, 14)}, # 昼に荷役
    "MMSI-431000003": {"base_speed": 8.0,  "port_hours": (20, 24)}, # 夜に入港
}

random.seed(42)


def generate_points():
    """東京湾周辺を動く3隻の1分間隔データを24時間ぶん生成する。"""
    start = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=24)
    points = []
    for ship_id, prof in SHIPS.items():
        lat, lon = 35.45 + random.random() * 0.2, 139.7 + random.random() * 0.3
        heading = random.random() * 2 * math.pi
        for i in range(24 * 60):
            ts = start + timedelta(minutes=i)
            in_port = prof["port_hours"][0] <= ts.hour < prof["port_hours"][1]
            if in_port:
                sog = max(0.0, random.gauss(0.1, 0.1))  # 停泊: ほぼ0kt
            else:
                sog = max(0.0, random.gauss(prof["base_speed"], 1.5))
                heading += random.gauss(0, 0.05)
                # 1分での移動をざっくり度に換算 (1kt ≈ 1852m/h)
                dist_deg = sog * 1852 / 60 / 111_000
                lat += dist_deg * math.cos(heading)
                lon += dist_deg * math.sin(heading)
            points.append(
                Point("voyage")
                .tag("ship_id", ship_id)
                .field("lat", round(lat, 6))
                .field("lon", round(lon, 6))
                .field("sog", round(sog, 2))
                .time(ts, WritePrecision.S)
            )
    return points


def main():
    client = InfluxDBClient(url=URL, token=TOKEN, org=ORG)
    write_api = client.write_api(write_options=SYNCHRONOUS)

    pts = generate_points()
    write_api.write(bucket=BUCKET, record=pts)
    print(f"書き込み完了: {len(pts)}点 (3隻 × 24h × 1分間隔)\n")

    query_api = client.query_api()

    print("=== 集計1: 船別・1時間ごとの平均速度(kt) 直近6時間 ===")
    flux1 = f'''
    from(bucket: "{BUCKET}")
      |> range(start: -6h)
      |> filter(fn: (r) => r._measurement == "voyage" and r._field == "sog")
      |> aggregateWindow(every: 1h, fn: mean)
      |> keep(columns: ["_time", "ship_id", "_value"])
    '''
    for table in query_api.query(flux1):
        for rec in table.records:
            v = rec.get_value()
            if v is not None:
                print(f"  {rec.values['ship_id']}  {rec.get_time():%H:%M}  {v:5.1f} kt")

    print("\n=== 集計2: 船別の稼働時間 (sog > 0.5kt、直近24h) ===")
    flux2 = f'''
    from(bucket: "{BUCKET}")
      |> range(start: -24h)
      |> filter(fn: (r) => r._measurement == "voyage" and r._field == "sog")
      |> map(fn: (r) => ({{ r with _value: if r._value > 0.5 then 1.0 else 0.0 }}))
      |> sum()
      |> keep(columns: ["ship_id", "_value"])
    '''
    for table in query_api.query(flux2):
        for rec in table.records:
            print(f"  {rec.values['ship_id']}  稼働 {rec.get_value() / 60:4.1f} 時間 / 24h")

    print("\nUI で見る: http://localhost:8086 (demo / demopass123) → Data Explorer → bucket: ships")
    client.close()


main()

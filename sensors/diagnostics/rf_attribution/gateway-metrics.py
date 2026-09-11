import json
from pathlib import Path
from datetime import datetime, timezone
from google.protobuf.json_format import MessageToDict
from chirpstack_api import common
from chirpstack_api.api import gateway_pb2, gateway_pb2_grpc
from sensors.chirpstack.client import load_settings, ChirpStackApplicationClient

client = ChirpStackApplicationClient(load_settings(Path(".env")))
stub = gateway_pb2_grpc.GatewayServiceStub(client.channel)
r = gateway_pb2.GetGatewayMetricsRequest(
    gateway_id="647fdafffe01a382", aggregation=common.HOUR
)
r.start.FromDatetime(datetime(2026, 9, 6, 19, tzinfo=timezone.utc))
r.end.FromDatetime(datetime(2026, 9, 9, 18, tzinfo=timezone.utc))
p = MessageToDict(client.call_rpc(stub.GetMetrics, r), preserving_proto_field_name=True)
Path("tmp/task-rf-attribution/gateway-metrics.json").write_text(json.dumps(p, indent=2) + "\n")
print(json.dumps(p.get("rx_packets"), indent=2)[:1400])

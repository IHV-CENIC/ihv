import ast
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from dagster import DagsterInstance
from kubernetes.client import V1JobCondition, V1JobStatus
from ingestion.dagster import dagster_k8s_executor as adapter

run_id = "c0bd3ada-f4cd-4389-b6d5-7c548b9aa820"
instance = DagsterInstance.get()
results = []
for step, expected in [
    (
        "unsorted_intake_extract_set[set_glasses_photo_6325_singular_display_fullPicture_ecb2e86fc4]",
        False,
    ),
    ("unsorted_intake_extract_set[set_iphone16_IMG_3522_3cacd7c662]", True),
]:
    handler = Mock()
    handler._get_step_key.return_value = step
    handler._get_k8s_step_job_name.return_value = "retained-successful-job-status"
    handler._get_container_context.return_value = SimpleNamespace(namespace="ihv-cenic")
    handler._api_client.get_job_status.return_value = V1JobStatus(
        succeeded=1, failed=1, conditions=[V1JobCondition(type="Complete", status="True")]
    )
    context = SimpleNamespace(
        instance=instance, execute_step_args=SimpleNamespace(run_id=run_id)
    )
    result = adapter._check_step_health_after_kubernetes_retries(handler, context)
    assert result.is_healthy is expected, result
    results.append(
        {"step": step, "healthy": result.is_healthy, "reason": result.unhealthy_reason}
    )
print(
    json.dumps(
        {
            "results": results,
            "adapter_ast_sha256": hashlib.sha256(
                ast.dump(ast.parse(Path(adapter.__file__).read_text())).encode()
            ).hexdigest(),
        }
    )
)

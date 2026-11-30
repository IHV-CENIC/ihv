def is_kafka:
  .metadata.name | test("^thingsboard-native-kafka-[0-2]$");

def kafka_budget_matches:
  $kafka_revisions[.metadata.labels["controller-revision-hash"] // ""] as $budget |
  ([.spec.containers[] | select(.name == "kafka") | .resources][0]) as $resources |
  ([.status.containerStatuses[]? | select(.name == "kafka") | .resources][0]) as $enacted |
  ($budget != null and $resources == $budget) and
  ($enacted == null or $enacted == $budget) and
  any(.metadata.ownerReferences[]?;
      .kind == "StatefulSet" and .controller == true and .uid == $kafka_uid) and
  (.status.qosClass == (
    if $budget.requests.cpu == $budget.limits.cpu and
       $budget.requests.memory == $budget.limits.memory then "Guaranteed"
    else "Burstable"
    end
  ));

([.items[] | select(is_kafka)] | length) == 3 and all(
  .items[];
  if (.metadata.name | test("^thingsboard-native-(core|rule-engine)-")) then
    .status.qosClass == "Burstable"
  elif is_kafka then
    kafka_budget_matches
  else
    .status.qosClass == "Guaranteed"
  end
)

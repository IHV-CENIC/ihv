# Turn a Job that kubectl made from the bridge CronJob into the delivery validation Job.
# $runtime: an ihv-failure-runtime reference with its digest, or "" to keep the pinned one.
# A set $runtime replaces the image of each init container of that repository, and needs one.
def runtime_image: (.image // "") | test("/ihv-failure-runtime[@:]");

del(
    .metadata.ownerReferences,
    .metadata.annotations["cronjob.kubernetes.io/instantiate"]
)
| .spec.ttlSecondsAfterFinished = 3600
| .spec.template.spec.containers[0].args = ["--validate-delivery"]
| if $runtime == "" then
    .
  elif ([.spec.template.spec.initContainers[]? | select(runtime_image)] | length) == 0 then
    error("No init container of the bridge uses ihv-failure-runtime.")
  else
    .spec.template.spec.initContainers |= map(if runtime_image then .image = $runtime else . end)
  end

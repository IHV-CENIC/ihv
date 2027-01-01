#!/bin/sh
# Upload each segment of the two streams when the encoder has closed it, and check its size
# in S3. The Job in job.yaml runs this file.
set -eu
root=/source/sam3-semantic-i360-p-20260724
dest=s3://ihv-cenic/_cvat/semantic/i360-p-20260724-161356-001/segments
head_size() {
  aws --endpoint-url "$S3_ENDPOINT_URL" s3api head-object \
    --bucket ihv-cenic --key "$1" --query ContentLength --output text 2>/dev/null || true
}
for stream in 0 1; do
  (
    for index in $(seq 0 31); do
      name=$(printf 'segment-%03d.mp4' "$index")
      next=$(printf 'segment-%03d.mp4' "$((index + 1))")
      path="$root/stream${stream}/$name"
      key="_cvat/semantic/i360-p-20260724-161356-001/segments/stream${stream}/$name"
      while [ ! -s "$path" ] || { [ ! -e "$root/stream${stream}/$next" ] && [ ! -s "$root/stream${stream}.complete" ]; }; do
        remote_size=$(head_size "$key")
        if [ -n "$remote_size" ] && [ "$remote_size" != None ] && [ "$remote_size" -gt 0 ]; then
          break
        fi
        sleep 30
      done
      remote_size=$(head_size "$key")
      if [ -s "$path" ] && { [ -e "$root/stream${stream}/$next" ] || [ -s "$root/stream${stream}.complete" ]; }; then
        local_size=$(stat -c %s "$path")
        if [ "$remote_size" != "$local_size" ]; then
          uploaded=0
          for attempt in 1 2 3 4 5; do
            if aws --endpoint-url "$S3_ENDPOINT_URL" s3 cp "$path" "$dest/stream${stream}/$name" --only-show-errors; then
              remote_size=$(head_size "$key")
              if [ "$remote_size" = "$local_size" ]; then uploaded=1; break; fi
            fi
            sleep "$((attempt * 10))"
          done
          test "$uploaded" -eq 1
        fi
      else
        test -n "$remote_size"
        test "$remote_size" != None
        test "$remote_size" -gt 0
      fi
      echo "published stream=$stream segment=$index bytes=$remote_size"
    done
  ) &
  if [ "$stream" = 0 ]; then first_pid=$!; else second_pid=$!; fi
done
wait "$first_pid"
wait "$second_pid"

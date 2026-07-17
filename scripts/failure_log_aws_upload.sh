#!/usr/bin/env bash

# Purpose: Upload a captured failure-log bundle with the AWS CLI and S3-compatible settings.
# Usage: Source from a Bash failure-log entrypoint, then call failure_log_upload_bundle.
# Inputs: Bundle directory, destination S3 URI, and optional endpoint URL.
# Notes: Requires aws and failure_logging_path_common.sh to be sourced first.

failure_log_upload_bundle() {
    local bundle_dir="$1"
    local s3_uri="$2"
    local endpoint_url="$3"
    local upload_tmp aws_config_file aws_profile config_section
    local -a aws_command

    failure_log_require_command aws || return 1
    upload_tmp="$(mktemp -d "${TMPDIR:-/tmp}/ihv-k8s-log-upload.XXXXXX")"
    aws_config_file="${upload_tmp}/aws-config"
    aws_profile="${AWS_PROFILE:-}"
    config_section='[default]'
    if [[ -n "${aws_profile}" ]]; then
        config_section="[profile ${aws_profile}]"
    fi
    {
        echo "${config_section}"
        echo 'output = json'
        echo 's3 ='
        echo '    signature_version = s3v4'
        echo '    addressing_style = path'
        if [[ -n "${endpoint_url}" ]]; then
            echo "    endpoint_url = ${endpoint_url}"
        fi
    } >"${aws_config_file}"
    aws_command=(aws)
    if [[ -n "${endpoint_url}" ]]; then
        aws_command+=(--endpoint-url "${endpoint_url}")
    fi
    aws_command+=(s3 cp --recursive "${bundle_dir}/" "${s3_uri}")
    if AWS_EC2_METADATA_DISABLED="${AWS_EC2_METADATA_DISABLED:-true}" \
        AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}" \
        AWS_CONFIG_FILE="${aws_config_file}" \
        "${aws_command[@]}" >/dev/null; then
        rm -rf "${upload_tmp}"
        return 0
    fi
    rm -rf "${upload_tmp}"
    return 1
}

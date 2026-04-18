from __future__ import annotations

import unittest

from scripts.dev.gitlab_registry_diagnose import (
    RegistryAuthOutcome,
    build_registry_manifest_url,
    build_v4_project_url,
    build_v4_registry_repositories_url,
    build_v4_registry_tag_url,
    classify_registry_401,
    parse_www_authenticate,
)


class GitlabRegistryDiagnoseTests(unittest.TestCase):
    def test_parse_www_authenticate_extracts_bearer_parameters(self) -> None:
        header = (
            'Bearer realm="https://gitlab.nrp-nautilus.io/jwt/auth",'
            'service="container_registry",'
            'scope="repository:ihv-cenic1/ihv/colmap-runner:pull"'
        )

        parsed = parse_www_authenticate(header)

        self.assertEqual(parsed["scheme"], "Bearer")
        self.assertEqual(parsed["realm"], "https://gitlab.nrp-nautilus.io/jwt/auth")
        self.assertEqual(parsed["service"], "container_registry")
        self.assertEqual(parsed["scope"], "repository:ihv-cenic1/ihv/colmap-runner:pull")

    def test_classify_registry_401_recognizes_gitlab_bearer_challenge(self) -> None:
        header = (
            'Bearer realm="https://gitlab.nrp-nautilus.io/jwt/auth",'
            'service="container_registry",'
            'scope="repository:ihv-cenic1/ihv/colmap-runner:pull"'
        )

        self.assertEqual(classify_registry_401(header), RegistryAuthOutcome.BEARER_CHALLENGE)
        self.assertEqual(
            classify_registry_401('Basic realm="registry"'),
            RegistryAuthOutcome.UNAUTHORIZED,
        )

    def test_build_v4_urls_use_gitlab_api_and_encode_paths(self) -> None:
        api_base = "https://gitlab.nrp-nautilus.io/api/v4"

        self.assertEqual(
            build_v4_project_url(api_base, "ihv-cenic1/ih"),
            "https://gitlab.nrp-nautilus.io/api/v4/projects/ihv-cenic1%2Fih",
        )
        self.assertEqual(
            build_v4_registry_repositories_url(api_base, 6066),
            "https://gitlab.nrp-nautilus.io/api/v4/projects/6066/registry/repositories",
        )
        self.assertEqual(
            build_v4_registry_tag_url(api_base, 6066, 6512, "20260414-rebuild3"),
            "https://gitlab.nrp-nautilus.io/api/v4/projects/6066/registry/repositories/"
            "6512/tags/20260414-rebuild3",
        )
        self.assertEqual(
            build_registry_manifest_url(
                "gitlab-registry.nrp-nautilus.io",
                "ihv-cenic1/ihv/colmap-runner",
                "20260414-rebuild3",
            ),
            "https://gitlab-registry.nrp-nautilus.io/v2/"
            "ihv-cenic1/ihv/colmap-runner/manifests/20260414-rebuild3",
        )


if __name__ == "__main__":
    unittest.main()

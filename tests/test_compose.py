"""Render the production stack without starting containers or loading a local .env."""
import json
import os
from pathlib import Path
import subprocess
import unittest


class ComposeTests(unittest.TestCase):
    def render(self, **overrides):
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(("OTA_", "COMPOSE_"))}
        env.update(AUTHENTIK_CLIENT_ID="example",
                   GITHUB_APP_ID="1", GITHUB_APP_INSTALLATION_ID="2", **overrides)
        return subprocess.run(
            ["docker", "compose", "--env-file", os.devnull, "-f", "docker-compose.yml",
             "config", "--format", "json"],
            cwd=Path(__file__).resolve().parents[1], env=env, text=True, capture_output=True,
        )

    def test_missing_redis_selection_stops_before_deployment(self):
        for settings in ({}, {"OTA_REDIS_VOLUME": ""}):
            result = self.render(**settings)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("OTA_REDIS_VOLUME", result.stderr)

    def test_registry_and_local_images_use_the_selected_queue(self):
        for settings, image, policy in (
            ({}, "ghcr.io/ksp2redux/otacontentadmin:main", "always"),
            ({"OTA_ADMIN_IMAGE": "local/ota:test", "OTA_ADMIN_PULL_POLICY": "missing"},
             "local/ota:test", "missing"),
            ({"OTA_ADMIN_IMAGE": "local/ota:offline", "OTA_ADMIN_PULL_POLICY": "never"},
             "local/ota:offline", "never"),
        ):
            with self.subTest(image=image):
                result = self.render(OTA_REDIS_VOLUME="existing-queue", **settings)
                self.assertEqual(result.returncode, 0, result.stderr)
                stack = json.loads(result.stdout)
                services = stack["services"]
                mount, = services["redis"]["volumes"]
                self.assertEqual(mount["type"], "volume")
                self.assertEqual(mount["target"], "/data")
                volume = stack["volumes"][mount["source"]]
                self.assertTrue(volume["external"])
                self.assertEqual(volume["name"], "existing-queue")
                for role in ("app", "worker", "scheduler"):
                    self.assertEqual(services[role]["image"], image)
                    self.assertEqual(services[role]["pull_policy"], policy)


if __name__ == "__main__":
    unittest.main()

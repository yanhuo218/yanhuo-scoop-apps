import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SYNC_SCRIPT = Path(__file__).resolve().parents[1] / "sync_versions.py"
SPEC = importlib.util.spec_from_file_location("sync_versions", SYNC_SCRIPT)
sync_versions = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sync_versions)


class SyncVersionsTests(unittest.TestCase):
    def test_allowed_version_optional_bounds(self):
        self.assertTrue(sync_versions.allowed_version("1.2.3", {}))
        self.assertTrue(sync_versions.allowed_version("2026H1", {}))
        self.assertFalse(
            sync_versions.allowed_version("26H1", {"excludedVersions": ["26H1"]})
        )
        self.assertTrue(sync_versions.allowed_version("17.6.4", {"majorMin": 9}))
        self.assertFalse(sync_versions.allowed_version("8.0.0", {"majorMin": 9}))
        self.assertFalse(sync_versions.allowed_version("18.0.0", {"majorMax": 17}))

    def test_fetch_tag_based_multi_arch_with_extract_dir(self):
        fake_releases = [
            {
                "tag_name": "v2.1.0",
                "draft": False,
                "prerelease": False,
                "assets": [
                    {
                        "name": "demo-2.1.0-x86_64-windows.zip",
                        "state": "uploaded",
                        "browser_download_url": "https://example.com/demo-2.1.0-x64.zip",
                        "digest": "sha256:" + "a" * 64,
                    },
                    {
                        "name": "demo-2.1.0-arm64-windows.zip",
                        "state": "uploaded",
                        "browser_download_url": "https://example.com/demo-2.1.0-arm64.zip",
                        "digest": "sha256:" + "b" * 64,
                    },
                ],
            },
            {
                "tag_name": "v2.2.0-beta.1",
                "draft": False,
                "prerelease": True,
                "assets": [],
            },
        ]
        rule = {
            "source": "github-releases",
            "repository": "owner/demo",
            "tagPattern": r"^v?(?P<version>[0-9]+\.[0-9]+\.[0-9]+)$",
            "assets": {
                "64bit": {
                    "pattern": r"demo-.*-x86_64-windows\.zip",
                    "extractDir": "demo-$version-x86_64",
                },
                "arm64": r"demo-.*-arm64-windows\.zip",
            },
        }
        with patch.object(sync_versions, "iter_github_releases", return_value=fake_releases):
            result = sync_versions.fetch_github_releases(rule, existing_versions={})

        self.assertEqual(list(result.keys()), ["2.1.0"])
        arch = result["2.1.0"]["architecture"]
        self.assertEqual(arch["64bit"]["url"], "https://example.com/demo-2.1.0-x64.zip")
        self.assertEqual(arch["64bit"]["hash"], "a" * 64)
        self.assertEqual(arch["64bit"]["extract_dir"], "demo-2.1.0-x86_64")
        self.assertEqual(arch["arm64"]["hash"], "b" * 64)

    def test_fetch_asset_based_with_32bit_mirror_and_legacy_rule(self):
        fake_releases = [
            {
                "tag_name": "10.0",
                "draft": False,
                "prerelease": False,
                "assets": [
                    {
                        "name": "App-full-10.0.7-12345.exe",
                        "state": "uploaded",
                        "browser_download_url": "https://example.com/App-10.0.7.exe",
                        "digest": "sha256:" + "c" * 64,
                    },
                    {
                        "name": "App-full-17.6.4-99999.exe",
                        "state": "uploaded",
                        "browser_download_url": "https://example.com/App-17.6.4.exe",
                        "digest": "sha256:" + "d" * 64,
                    },
                ],
            }
        ]
        legacy_rule = {
            "repository": "owner/app",
            "assetPattern": r"App-full-(?P<version>[0-9]+\.[0-9]+\.[0-9]+)-[0-9]+\.exe",
            "installerName": "setup.exe",
            "last32BitMajor": 10,
        }
        with patch.object(sync_versions, "iter_github_releases", return_value=fake_releases):
            result = sync_versions.fetch_github_releases(legacy_rule, existing_versions={})

        self.assertIn("32bit", result["10.0.7"]["architecture"])
        self.assertEqual(
            result["10.0.7"]["architecture"]["64bit"]["url"],
            "https://example.com/App-10.0.7.exe#/setup.exe",
        )
        self.assertNotIn("32bit", result["17.6.4"]["architecture"])

    def test_sync_app_auto_update_default_and_max_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            bucket_dir = Path(tmp)
            manifest_path = bucket_dir / "demo.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "version": "1.0.0",
                        "architecture": {
                            "64bit": {"url": "https://example.com/1.0.0.zip", "hash": "0" * 64}
                        },
                    },
                    indent=4,
                )
                + "\n",
                encoding="utf-8",
            )
            discovered = {
                "1.2.0": {
                    "architecture": {
                        "64bit": {"url": "https://example.com/1.2.0.zip", "hash": "2" * 64}
                    }
                },
                "1.1.0": {
                    "architecture": {
                        "64bit": {"url": "https://example.com/1.1.0.zip", "hash": "1" * 64}
                    }
                },
            }
            rule = {
                "source": "github-releases",
                "repository": "owner/demo",
                "tagPattern": r"^v?(?P<version>[0-9]+\.[0-9]+\.[0-9]+)$",
                "assets": {"64bit": r"demo\.zip"},
                "maxVersions": 2,
                "autoUpdateDefault": True,
            }
            with patch.dict(sync_versions.SOURCES, {"github-releases": lambda r, existing_versions: discovered}):
                ordered = sync_versions.sync_app("demo", {}, rule, bucket_dir=bucket_dir)

            self.assertEqual(list(ordered.keys()), ["1.2.0", "1.1.0"])
            new_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(new_manifest["version"], "1.2.0")
            self.assertEqual(new_manifest["architecture"]["64bit"]["hash"], "2" * 64)

    def test_fetch_http_redirect_multi_arch(self):
        redirects = {
            "https://api.example.com/latest/x64": "https://cdn.example.com/AppSetup-x64-3.33.23.exe",
            "https://api.example.com/latest/arm64": "https://cdn.example.com/AppSetup-arm64-3.33.23.exe",
        }
        hashes = {
            "https://cdn.example.com/AppSetup-x64-3.33.23.exe": "e" * 64,
            "https://cdn.example.com/AppSetup-arm64-3.33.23.exe": "f" * 64,
        }
        rule = {
            "source": "http-redirect",
            "assets": {
                "64bit": {
                    "url": "https://api.example.com/latest/x64",
                    "pattern": r"AppSetup-x64-(?P<version>[0-9]+\.[0-9]+\.[0-9]+)\.exe",
                    "rename": "setup.exe",
                },
                "arm64": {
                    "url": "https://api.example.com/latest/arm64",
                    "pattern": r"AppSetup-arm64-(?P<version>[0-9]+\.[0-9]+\.[0-9]+)\.exe",
                    "rename": "setup.exe",
                },
            },
        }
        with (
            patch.object(sync_versions, "resolve_redirect_url", side_effect=redirects.__getitem__),
            patch.object(sync_versions, "download_sha256", side_effect=hashes.__getitem__),
        ):
            result = sync_versions.fetch_http_redirect(rule, existing_versions={})

        self.assertEqual(list(result.keys()), ["3.33.23"])
        arch = result["3.33.23"]["architecture"]
        self.assertEqual(
            arch["64bit"]["url"],
            "https://cdn.example.com/AppSetup-x64-3.33.23.exe#/setup.exe",
        )
        self.assertEqual(arch["64bit"]["hash"], "e" * 64)
        self.assertEqual(arch["arm64"]["hash"], "f" * 64)

    def test_validate_repo_current_workspace(self):
        repo_root = Path(__file__).resolve().parents[2]
        errors = sync_versions.validate_repo(
            rules_path=repo_root / "version-rules.json",
            catalog_path=repo_root / "versions.json",
            bucket_dir=repo_root / "bucket",
        )
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()

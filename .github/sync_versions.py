import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen

VALID_ARCHES = ("64bit", "32bit", "arm64")
DEFAULT_TAG_PATTERN = r"^v?(?P<version>[0-9]+(?:\.[0-9]+)+)$"


def github_headers():
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "yanhuo-scoop-apps-sync",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def iter_github_releases(repository, include_prerelease=False):
    api_url = f"https://api.github.com/repos/{repository}/releases"
    headers = github_headers()
    page = 1
    while True:
        request = Request(f"{api_url}?per_page=100&page={page}", headers=headers)
        with urlopen(request, timeout=30) as response:
            releases = json.load(response)
        for release in releases:
            if release.get("draft"):
                continue
            if release.get("prerelease") and not include_prerelease:
                continue
            yield release
        if len(releases) < 100:
            break
        page += 1


def parse_major(version):
    major = version.split(".", 1)[0]
    return int(major) if major.isdecimal() else None


def allowed_version(version, rule):
    if version in rule.get("excludedVersions", []):
        return False
    major_min = rule.get("majorMin")
    major_max = rule.get("majorMax")
    if major_min is not None or major_max is not None:
        major = parse_major(version)
        if major is None:
            return False
        if major_min is not None and major < major_min:
            return False
        if major_max is not None and major > major_max:
            return False
    return True


def version_sort_key(version):
    parts = re.split(r"[.-]", version)
    return tuple(
        (1, int(part), "") if part.isdecimal() else (0, 0, part.lower())
        for part in parts
    )


def normalize_asset_rules(rule):
    raw_assets = rule.get("assets")
    if raw_assets is None:
        if "assetPattern" not in rule:
            raise ValueError("规则缺少 assets 或 assetPattern 配置。")
        spec = {"pattern": rule["assetPattern"]}
        if rule.get("installerName"):
            spec["rename"] = rule["installerName"]
        raw_assets = {"64bit": spec}

    if not isinstance(raw_assets, dict) or not raw_assets:
        raise ValueError("assets 必须为非空对象。")

    normalized = {}
    for arch, spec in raw_assets.items():
        if arch not in VALID_ARCHES:
            raise ValueError(f"不支持的架构 {arch}，可选值：{', '.join(VALID_ARCHES)}。")
        if isinstance(spec, str):
            spec = {"pattern": spec}
        if not isinstance(spec, dict) or not spec.get("pattern"):
            raise ValueError(f"架构 {arch} 缺少 pattern 配置。")
        normalized[arch] = {
            "pattern": re.compile(spec["pattern"], re.IGNORECASE),
            "url": spec.get("url"),
            "rename": spec.get("rename"),
            "extractDir": spec.get("extractDir"),
        }
    return normalized


def download_sha256(url):
    request = Request(url, headers={"User-Agent": "yanhuo-scoop-apps-sync"})
    with urlopen(request, timeout=120) as response:
        return hashlib.file_digest(response, "sha256").hexdigest()


def installer_hash(asset):
    digest = asset.get("digest") or ""
    if re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        return digest.removeprefix("sha256:")
    return download_sha256(asset["browser_download_url"])


def build_arch_entry_from_url(url, file_hash, spec, version):
    final_url = f"{url}#/{spec['rename']}" if spec.get("rename") else url
    entry = {
        "url": final_url,
        "hash": file_hash,
    }
    if spec.get("extractDir"):
        entry["extract_dir"] = spec["extractDir"].replace("$version", version)
    return entry


def build_arch_entry(asset, spec, version):
    return build_arch_entry_from_url(
        asset["browser_download_url"],
        installer_hash(asset),
        spec,
        version,
    )


def apply_32bit_mirror(version, architecture, rule):
    last_32bit = rule.get("last32BitMajor")
    if last_32bit is None or "32bit" in architecture or "64bit" not in architecture:
        return
    major = parse_major(version)
    if major is not None and major <= last_32bit:
        architecture["32bit"] = dict(architecture["64bit"])


def resolve_redirect_url(url):
    request = Request(
        url,
        method="HEAD",
        headers={"User-Agent": "yanhuo-scoop-apps-sync"},
    )
    with urlopen(request, timeout=30) as response:
        return response.geturl()


def fetch_http_redirect(rule, existing_versions):
    asset_rules = normalize_asset_rules(rule)
    discovered = {}
    for arch, spec in asset_rules.items():
        source_url = spec.get("url")
        if not source_url:
            raise ValueError(f"http-redirect 来源的架构 {arch} 缺少 url 配置。")
        final_url = resolve_redirect_url(source_url)
        match = spec["pattern"].search(final_url)
        if not match:
            raise ValueError(f"重定向地址 {final_url} 未匹配架构 {arch} 的正则。")
        version = match.group("version")
        if version in existing_versions or not allowed_version(version, rule):
            continue
        entry = discovered.setdefault(version, {"architecture": {}})
        entry["architecture"][arch] = build_arch_entry_from_url(
            final_url,
            download_sha256(final_url),
            spec,
            version,
        )

    for version, entry in discovered.items():
        apply_32bit_mirror(version, entry["architecture"], rule)

    return discovered


def fetch_github_releases(rule, existing_versions):
    repository = rule.get("repository")
    if not repository:
        raise ValueError("github-releases 来源缺少 repository 配置。")

    asset_rules = normalize_asset_rules(rule)
    include_prerelease = bool(rule.get("includePrerelease", False))
    tag_pattern_str = rule.get("tagPattern")
    if not tag_pattern_str and rule.get("versionSource") == "tag":
        tag_pattern_str = DEFAULT_TAG_PATTERN
    tag_pattern = re.compile(tag_pattern_str) if tag_pattern_str else None

    discovered = {}
    releases = iter_github_releases(repository, include_prerelease=include_prerelease)

    if tag_pattern is not None:
        for release in releases:
            tag_match = tag_pattern.fullmatch(release.get("tag_name") or "")
            if not tag_match:
                continue
            version = tag_match.group("version")
            if (
                version in existing_versions
                or version in discovered
                or not allowed_version(version, rule)
            ):
                continue

            architecture = {}
            for asset in release.get("assets", []):
                if asset.get("state") != "uploaded":
                    continue
                for arch, spec in asset_rules.items():
                    if arch in architecture:
                        continue
                    if spec["pattern"].fullmatch(asset["name"]):
                        architecture[arch] = build_arch_entry(asset, spec, version)

            if architecture:
                apply_32bit_mirror(version, architecture, rule)
                discovered[version] = {"architecture": architecture}
    else:
        for release in releases:
            for asset in release.get("assets", []):
                if asset.get("state") != "uploaded":
                    continue
                for arch, spec in asset_rules.items():
                    match = spec["pattern"].fullmatch(asset["name"])
                    if not match:
                        continue
                    version = match.group("version")
                    if version in existing_versions or not allowed_version(version, rule):
                        continue
                    entry = discovered.setdefault(version, {"architecture": {}})
                    if arch in entry["architecture"]:
                        continue
                    entry["architecture"][arch] = build_arch_entry(asset, spec, version)

        for version, entry in discovered.items():
            apply_32bit_mirror(version, entry["architecture"], rule)

    return discovered


SOURCES = {
    "github-releases": fetch_github_releases,
    "http-redirect": fetch_http_redirect,
}


def update_default_manifest(manifest_path, manifest, latest_version, latest_entry, dry_run=False):
    updated_manifest = dict(manifest)
    updated_manifest["version"] = latest_version
    for key, value in latest_entry.items():
        updated_manifest[key] = value
    if updated_manifest == manifest:
        return False
    if not dry_run:
        manifest_path.write_text(
            json.dumps(updated_manifest, ensure_ascii=False, indent=4) + "\n",
            encoding="utf-8",
        )
    return True


def sync_app(app, current, rule, bucket_dir=Path("bucket"), dry_run=False):
    manifest_path = bucket_dir / f"{app}.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"找不到默认清单 {manifest_path}。")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    default = manifest["version"]
    if not allowed_version(default, rule):
        raise ValueError(f"{app} 的默认版本 {default} 已被规则排除，请先调整默认清单。")

    source_name = rule.get("source", "github-releases")
    fetcher = SOURCES.get(source_name)
    if fetcher is None:
        raise ValueError(f"{app} 使用了未知来源 {source_name}。")

    updated = {
        version: entry
        for version, entry in current.items()
        if allowed_version(version, rule)
    }

    discovered = fetcher(rule, existing_versions=updated)
    updated.update(discovered)

    sorted_items = sorted(
        updated.items(),
        key=lambda item: version_sort_key(item[0]),
        reverse=True,
    )

    max_versions = rule.get("maxVersions")
    if max_versions is not None and len(sorted_items) > max_versions:
        kept = sorted_items[:max_versions]
        kept_keys = {v for v, _ in kept}
        if default not in kept_keys and default in updated:
            kept.append((default, updated[default]))
        sorted_items = kept

    ordered = dict(sorted_items)

    default_updated = False
    if rule.get("autoUpdateDefault") and ordered:
        latest_version = next(iter(ordered))
        default_updated = update_default_manifest(
            manifest_path,
            manifest,
            latest_version,
            ordered[latest_version],
            dry_run=dry_run,
        )
        if default_updated:
            default = latest_version

    added = sorted(ordered.keys() - current.keys(), key=version_sort_key, reverse=True)
    removed = sorted(current.keys() - ordered.keys(), key=version_sort_key, reverse=True)
    suffix = "（已更新默认清单）" if default_updated else ""
    print(f"{app} 共 {len(ordered)} 个版本，新增 {added}，排除 {removed}，默认 {default}{suffix}。")
    return ordered


def validate_repo(
    rules_path=Path("version-rules.json"),
    catalog_path=Path("versions.json"),
    bucket_dir=Path("bucket"),
):
    errors = []

    try:
        rules = json.loads(rules_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"无法解析 {rules_path}: {exc}"]

    try:
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"无法解析 {catalog_path}: {exc}"]

    for manifest_file in sorted(bucket_dir.glob("*.json")):
        try:
            data = json.loads(manifest_file.read_text(encoding="utf-8"))
            if "version" not in data:
                errors.append(f"{manifest_file} 缺少 version 字段。")
        except Exception as exc:
            errors.append(f"无法解析 {manifest_file}: {exc}")

    for app, rule in rules.items():
        manifest_path = bucket_dir / f"{app}.json"
        if not manifest_path.is_file():
            errors.append(f"规则 {app} 缺少对应的默认清单 {manifest_path}。")
            continue

        source_name = rule.get("source", "github-releases")
        if source_name not in SOURCES:
            errors.append(f"{app} 使用了未知来源 {source_name}。")

        major_min = rule.get("majorMin")
        major_max = rule.get("majorMax")
        if major_min is not None and major_max is not None and major_min > major_max:
            errors.append(f"{app} 的 majorMin ({major_min}) 大于 majorMax ({major_max})。")

        try:
            asset_rules = normalize_asset_rules(rule)
        except Exception as exc:
            errors.append(f"{app} 资产规则无效: {exc}")
            asset_rules = {}

        if source_name == "github-releases" and not rule.get("repository"):
            errors.append(f"{app} 使用 github-releases 来源时必须配置 repository。")
        elif source_name == "http-redirect":
            for arch, spec in asset_rules.items():
                if not spec.get("url"):
                    errors.append(f"{app} 使用 http-redirect 来源时，架构 {arch} 必须配置 url。")

        tag_pattern_str = rule.get("tagPattern")
        if not tag_pattern_str and rule.get("versionSource") == "tag":
            tag_pattern_str = DEFAULT_TAG_PATTERN
        if tag_pattern_str:
            try:
                compiled = re.compile(tag_pattern_str)
                if "version" not in compiled.groupindex:
                    errors.append(f"{app} 的 tagPattern 必须包含命名分组 (?P<version>...)。")
            except re.error as exc:
                errors.append(f"{app} 的 tagPattern 正则无效: {exc}")
        else:
            for arch, spec in asset_rules.items():
                if "version" not in spec["pattern"].groupindex:
                    errors.append(
                        f"{app} 未使用 tagPattern 时，架构 {arch} 的 pattern 必须包含 (?P<version>...)。"
                    )

        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            default = manifest.get("version", "")
            if default and not allowed_version(default, rule):
                errors.append(f"{app} 的默认版本 {default} 不符合规则。")
        except Exception:
            pass

        for version in catalog.get(app, {}):
            if not allowed_version(version, rule):
                errors.append(f"versions.json 中 {app} 的版本 {version} 不符合当前规则。")

    return errors


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="同步 Scoop 软件源的历史版本目录。")
    parser.add_argument(
        "--app",
        action="append",
        dest="apps",
        help="仅同步指定软件（可重复传入多个）。",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅预览同步结果，不写入文件。",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="仅校验清单、规则与版本目录配置，不请求网络。",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    rules_path = Path("version-rules.json")
    catalog_path = Path("versions.json")
    bucket_dir = Path("bucket")

    if args.check:
        errors = validate_repo(rules_path, catalog_path, bucket_dir)
        if errors:
            for error in errors:
                print(f"错误: {error}", file=sys.stderr)
            return 1
        print("配置校验通过。")
        return 0

    rules = json.loads(rules_path.read_text(encoding="utf-8"))
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))

    target_apps = args.apps or list(rules.keys())
    unknown = [app for app in target_apps if app not in rules]
    if unknown:
        print(f"错误: version-rules.json 中未配置软件: {', '.join(unknown)}", file=sys.stderr)
        return 1

    updated = catalog.copy()
    failed = []
    for app in target_apps:
        try:
            updated[app] = sync_app(
                app,
                catalog.get(app, {}),
                rules[app],
                bucket_dir=bucket_dir,
                dry_run=args.dry_run,
            )
        except Exception as exc:
            failed.append((app, exc))
            print(f"同步 {app} 失败: {exc}", file=sys.stderr)

    if updated != catalog and not args.dry_run:
        catalog_path.write_text(
            json.dumps(updated, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

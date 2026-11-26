import hashlib
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen


def release_assets(repository):
    api_url = f"https://api.github.com/repos/{repository}/releases"
    page = 1
    while True:
        request = Request(
            f"{api_url}?per_page=100&page={page}",
            headers={"Accept": "application/vnd.github+json"},
        )
        with urlopen(request, timeout=30) as response:
            releases = json.load(response)
        for release in releases:
            if not release["draft"] and not release["prerelease"]:
                yield from release["assets"]
        if len(releases) < 100:
            break
        page += 1


def allowed_version(version, rule):
    major = version.split(".", 1)[0]
    return (
        major.isdecimal()
        and rule["majorMin"] <= int(major) <= rule["majorMax"]
        and version not in rule["excludedVersions"]
    )


def installer_hash(asset):
    digest = asset.get("digest") or ""
    if re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        return digest.removeprefix("sha256:")
    with urlopen(asset["browser_download_url"], timeout=60) as response:
        return hashlib.file_digest(response, "sha256").hexdigest()


def sync_app(app, current, rule):
    manifest_path = Path("bucket") / f"{app}.json"
    default = json.loads(manifest_path.read_text(encoding="utf-8"))["version"]
    if not allowed_version(default, rule):
        raise ValueError(f"{app} 的默认版本 {default} 已被规则排除，请先调整默认清单。")

    updated = {
        version: manifest
        for version, manifest in current.items()
        if allowed_version(version, rule)
    }
    pattern = re.compile(rule["assetPattern"], re.IGNORECASE)
    for asset in release_assets(rule["repository"]):
        match = pattern.fullmatch(asset["name"])
        if not match or asset["state"] != "uploaded":
            continue
        version = match["version"]
        if version in updated or not allowed_version(version, rule):
            continue

        url = asset["browser_download_url"]
        installer = {
            "url": f"{url}#/{rule['installerName']}",
            "hash": installer_hash(asset),
        }
        architecture = {"64bit": installer}
        if int(version.split(".", 1)[0]) <= rule.get("last32BitMajor", 0):
            architecture["32bit"] = installer
        updated[version] = {"architecture": architecture}

    added = sorted(updated.keys() - current.keys())
    removed = sorted(current.keys() - updated.keys())
    print(f"{app} 共 {len(updated)} 个版本，新增 {added}，排除 {removed}，默认 {default}。")
    return dict(
        sorted(
            updated.items(),
            key=lambda entry: tuple(map(int, entry[0].split("."))),
            reverse=True,
        )
    )


def main():
    rules = json.loads(Path("version-rules.json").read_text(encoding="utf-8"))
    catalog_path = Path("versions.json")
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    updated = catalog.copy()
    for app, rule in rules.items():
        updated[app] = sync_app(app, catalog.get(app, {}), rule)
    if updated != catalog:
        catalog_path.write_text(
            json.dumps(updated, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()

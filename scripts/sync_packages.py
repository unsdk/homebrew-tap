#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PACKAGES_DIR = ROOT / "packages"
FORMULA_DIR = ROOT / "Formula"
CASK_DIR = ROOT / "Casks"

PACKAGE_SUFFIXES = (".json",)


def github_json(url: str) -> dict[str, Any]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "homebrew-tap-sync",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request) as response:
        return json.load(response)


def load_package_configs() -> list[dict[str, Any]]:
    configs: list[dict[str, Any]] = []
    for path in sorted(PACKAGES_DIR.iterdir()):
        if path.suffix not in PACKAGE_SUFFIXES:
            continue
        configs.append(json.loads(path.read_text(encoding="utf-8")))
    return configs


def latest_github_release(repo: str) -> dict[str, Any]:
    return github_json(f"https://api.github.com/repos/{repo}/releases/latest")


def release_asset_map(release: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {asset["name"]: asset for asset in release["assets"]}


def asset_sha256(asset: dict[str, Any]) -> str:
    digest = asset.get("digest", "")
    prefix = "sha256:"
    if not digest.startswith(prefix):
        raise RuntimeError(f"asset {asset['name']} is missing a sha256 digest")
    return digest[len(prefix):]


def render_livecheck(livecheck: dict[str, Any] | None) -> str:
    strategy = (livecheck or {}).get("strategy", "github_latest")
    if strategy != "github_latest":
        raise RuntimeError(f"unsupported livecheck strategy: {strategy}")
    return f"""  livecheck do
    url :stable
    regex(/^v?(\\d+(?:\\.\\d+)+)$/i)
    strategy :github_latest
  end
"""


def render_formula(config: dict[str, Any], release: dict[str, Any]) -> str:
    formula = config["formula"]
    version = release["tag_name"].removeprefix("v")
    assets = release_asset_map(release)
    binary = formula["binary"]
    test = formula.get("test", {})

    resolved: dict[str, dict[str, str]] = {}
    for key, data in formula["platforms"].items():
        asset_name = data["asset"].format(version=version)
        if asset_name not in assets:
            raise RuntimeError(f"missing release asset for {config['token']}: {asset_name}")
        asset = assets[asset_name]
        resolved[key] = {
            "url": asset["browser_download_url"],
            "sha256": asset_sha256(asset),
        }

    macos = f"""  on_macos do
    if Hardware::CPU.arm?
      url "{resolved['macos_arm']['url']}"
      sha256 "{resolved['macos_arm']['sha256']}"
    else
      url "{resolved['macos_intel']['url']}"
      sha256 "{resolved['macos_intel']['sha256']}"
    end
  end
"""

    linux = f"""  on_linux do
    if Hardware::CPU.arm?
      url "{resolved['linux_arm']['url']}"
      sha256 "{resolved['linux_arm']['sha256']}"
    else
      url "{resolved['linux_intel']['url']}"
      sha256 "{resolved['linux_intel']['sha256']}"
    end
  end
"""

    test_block = ""
    if test:
        test_block = f"""
  test do
    assert_match {test['assert_match']}, shell_output("{test['shell_output']}")
  end
"""

    return f"""class {config['class_name']} < Formula
  desc "{config['desc']}"
  homepage "{config['homepage']}"
  license "{config['license']}"
  version "{version}"

{render_livecheck(formula.get('livecheck'))}
{macos}
{linux}
  def install
    bin.install "{binary}"
  end
{test_block}
end
"""


def render_cask(config: dict[str, Any], release: dict[str, Any]) -> str:
    cask = config["cask"]
    version = release["tag_name"].removeprefix("v")
    assets = release_asset_map(release)

    def resolve(platform_key: str) -> tuple[str, str]:
        asset_name = cask["platforms"][platform_key]["asset"].format(version=version)
        if asset_name not in assets:
            raise RuntimeError(f"missing release asset for {config['token']}: {asset_name}")
        asset = assets[asset_name]
        return asset["browser_download_url"], asset_sha256(asset)

    macos_arm_url, macos_arm_sha = resolve("macos_arm")
    macos_intel_url, macos_intel_sha = resolve("macos_intel")

    artifacts = []
    for artifact in cask.get("artifacts", []):
        kind = artifact["type"]
        target = artifact["target"]
        if kind == "app":
            artifacts.append(f'  app "{target}"')
        elif kind == "pkg":
            artifacts.append(f'  pkg "{target}"')
        elif kind == "binary":
            artifacts.append(f'  binary "{target}"')
        else:
            raise RuntimeError(f"unsupported cask artifact type: {kind}")

    artifact_block = "\n".join(artifacts)

    return f"""cask "{config['token']}" do
  version "{version}"
  desc "{config['desc']}"
  homepage "{config['homepage']}"

  on_arm do
    url "{macos_arm_url}"
    sha256 "{macos_arm_sha}"
  end

  on_intel do
    url "{macos_intel_url}"
    sha256 "{macos_intel_sha}"
  end

{artifact_block}
end
"""


def render_package(config: dict[str, Any], release: dict[str, Any]) -> tuple[Path, str]:
    kind = config["kind"]
    token = config["token"]
    if kind == "formula":
        return FORMULA_DIR / f"{token}.rb", render_formula(config, release)
    if kind == "cask":
        return CASK_DIR / f"{token}.rb", render_cask(config, release)
    raise RuntimeError(f"unsupported package kind: {kind}")


def sync_package(config: dict[str, Any]) -> bool:
    source = config["source"]
    if source["type"] != "github_release":
        raise RuntimeError(f"unsupported source type: {source['type']}")

    release = latest_github_release(source["repo"])
    output_path, rendered = render_package(config, release)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    previous = output_path.read_text(encoding="utf-8") if output_path.exists() else None
    output_path.write_text(rendered, encoding="utf-8")

    changed = previous != rendered
    tag = release["tag_name"]
    print(f"{config['token']}: synced {kind_label(config)} from {source['repo']} {tag}")
    return changed


def kind_label(config: dict[str, Any]) -> str:
    return "Formula" if config["kind"] == "formula" else "Cask"


def main() -> int:
    configs = load_package_configs()
    if not configs:
        print("No package configs found.")
        return 0

    changed_any = False
    for config in configs:
        changed_any = sync_package(config) or changed_any

    print("changed=true" if changed_any else "changed=false")
    return 0


if __name__ == "__main__":
    sys.exit(main())

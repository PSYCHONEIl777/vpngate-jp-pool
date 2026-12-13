#!/usr/bin/env python3
"""Run build_clash.py for JP and export a Worker-ready jp-pool.json."""

import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_SCRIPT = ROOT / "scripts" / "build_clash.py"
OUT_JSON = ROOT / "jp-pool.json"


def extract_proxies_block(yaml_text: str) -> tuple[str, list[str], list[str]]:
    lines = yaml_text.splitlines()
    start = None
    end = len(lines)
    for i, line in enumerate(lines):
        if line == "proxies:":
            start = i + 1
            continue
        if start is not None and re.match(r"^[a-zA-Z0-9_-]+:", line):
            end = i
            break
    if start is None:
        raise RuntimeError("No proxies: section found in generated YAML")

    # Split into individual proxy blocks starting with "  - name: "
    blocks: list[list[str]] = []
    cur: list[str] = []
    for line in lines[start:end]:
        if line.startswith("  - name:"):
            if cur:
                blocks.append(cur)
            cur = [line]
        elif cur:
            cur.append(line)
    if cur:
        blocks.append(cur)

    if not blocks:
        raise RuntimeError("Zero proxy entries extracted")

    residential_names: list[str] = []
    spare_names: list[str] = []
    out_blocks: list[str] = []

    for blk in blocks:
        # Trim trailing blank lines inside block
        while blk and not blk[-1].strip():
            blk.pop()
        m = re.match(r'^  - name:\s*"?([^"]+)"?\s*$', blk[0])
        if not m:
            continue
        name = m.group(1).strip()
        if "pubvpn" in name.lower():
            spare_names.append(name)
        else:
            residential_names.append(name)

        # Ensure dialer-proxy: "前置" is appended once
        if not any(l.strip().startswith("dialer-proxy:") for l in blk):
            blk.append('    dialer-proxy: "前置"')
        out_blocks.append("\n".join(blk))

    return "\n".join(out_blocks) + "\n", residential_names, spare_names


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        raw_yaml = Path(td) / "vpngate-jp.yaml"
        cmd = [
            sys.executable,
            str(BUILD_SCRIPT),
            "--country",
            "JP",
            "--top-n",
            "12",
            "--out",
            str(raw_yaml),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            sys.stderr.write(res.stderr)
            raise RuntimeError(f"build_clash.py failed with code {res.returncode}")

        yaml_text = raw_yaml.read_text(encoding="utf-8")
        proxies_yaml, residential_names, spare_names = extract_proxies_block(yaml_text)

        payload = {
            "updated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "total": len(residential_names) + len(spare_names),
            "residential_names": residential_names,
            "spare_names": spare_names,
            "proxies_yaml": proxies_yaml,
        }

        tmp_out = OUT_JSON.with_suffix(".json.tmp")
        tmp_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp_out, OUT_JSON)
        print(
            json.dumps(
                {
                    "updated_at": payload["updated_at"],
                    "total": payload["total"],
                    "residential": len(residential_names),
                    "spare": len(spare_names),
                },
                ensure_ascii=False,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Display a local fixture without connecting to any providers."""

import json
from pathlib import Path

SAMPLE = Path(__file__).with_name("snapshot.json")


def preview(snapshot):
    if snapshot["version"] != 1:
        raise ValueError("Unsupported snapshot version")
    lines = []
    for account in snapshot["accounts"]:
        lines.append(account["name"])
        for metric in account["metrics"]:
            value = metric["value"]
            display = "未取得" if value is None else f"{value} {metric['unit']}"
            if metric.get("resets_at"):
                display += f"  リセット {metric['resets_at']}"
            lines.append(f"  {metric['label']}  {display}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(preview(json.loads(SAMPLE.read_text(encoding="utf-8"))))

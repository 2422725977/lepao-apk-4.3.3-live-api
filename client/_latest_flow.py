#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在 mitmproxy 的 .flows 文件里找最新一条匹配 path 的 flow，把 req/resp 以 JSON 打到 stdout。

需要用装有 mitmproxy 的解释器运行（pip install mitmproxy），例如：
  /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 _latest_flow.py mitm6.flows quickLoginV339
"""
import json
import sys

from mitmproxy import io


def main() -> None:
    if len(sys.argv) < 2:
        print("usage: _latest_flow.py <flows-file> [needle]", file=sys.stderr)
        sys.exit(2)
    path = sys.argv[1]
    needle = sys.argv[2] if len(sys.argv) > 2 else "quickLoginV339"
    best = None
    with open(path, "rb") as f:
        r = io.FlowReader(f)
        try:
            for fl in r.stream():
                if fl.request and needle in fl.request.path:
                    best = {
                        "path": fl.request.path,
                        "t": fl.request.timestamp_start,
                        "status": fl.response.status_code if fl.response else None,
                        "req": fl.request.get_text(strict=False),
                        "resp": fl.response.get_text(strict=False) if fl.response else None,
                    }
        except Exception:
            pass  # 文件尾部可能还在写
    if best is None:
        print("null")
        sys.exit(3)
    print(json.dumps(best, ensure_ascii=False))


if __name__ == "__main__":
    main()

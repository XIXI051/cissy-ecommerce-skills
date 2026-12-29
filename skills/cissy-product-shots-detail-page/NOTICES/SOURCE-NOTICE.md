# 来源与转发声明

## 完整性说明

- 发布包内提供 `manifest.json` 与 `CHECKSUMS.sha256`，用于核验文件是否发生变化。
- 离线 HTML、PNG、PDF、Markdown 和 ZIP 均无法在技术上阻止被复制或修改。
- 只读权限和哈希校验可以降低误改并提供变更检测，但不能替代在线授权或在线验签。

## 如何判断是否被改

1. 将 ZIP 的 SHA-256 与发布页 `LATEST.txt` 中的官方值比对。
2. 解压后进入包根目录，运行 `python3 verify_package.py`。
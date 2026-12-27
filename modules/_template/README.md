# 模块接入模板

1. 复制本目录为 `modules/<name>/`
2. 填写 `module.yaml`、`commands.yaml`、`slo.yaml`、`baseline.yaml`
3. 实现 `scripts/` 下各步脚本，成功时写出 `artifact`
4. 运行：`PYTHONPATH=. python3 -m framework.orchestrator --module modules/<name> --run-dir runs/<name>/round_001 --dry-run`

不要改 `framework/`。模块命令字符串只放在本目录。

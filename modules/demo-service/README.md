# demo-service 示例插件

这是生产级性能演进 Agent 的第一个示例模块。

- 基线：通用可运行回退基线，见 `baseline.yaml`
- `--dry-run` 跑完 10 步；真实编译、上传、流量回放、压测命令只放在 `scripts/run_tool.py`

运行：

```bash
cd perf-evolve-agent-harness
PYTHONPATH=. python3 -m framework.orchestrator \
  --module modules/demo-service \
  --run-dir runs/demo-service/round_001 \
  --dry-run
```

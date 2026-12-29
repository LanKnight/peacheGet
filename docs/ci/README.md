# GitHub Actions 工作流模板（可选）

本目录的 `ci.yml` 与 `release.yml` 是可选的 GitHub Actions 工作流。**不使用 Actions 也完全可以**——发布只需在本地执行：

```bash
python tools/build_exe.py --release
# 产物：dist/release/PeachGet-v{版本}-win64.exe 与 .zip，手动上传到 GitHub Release 即可
```

## 为什么默认没有启用？

本仓库账号目前被 GitHub 限制（Actions 任务提示 `your account is locked due to a billing issue`），工作流无法启动。为保持仓库干净、避免每次 push / 打 tag 都出现失败记录，工作流文件放在这里作为模板，而不是 `.github/workflows/`。

## 以后想启用自动构建

1. 确认 GitHub 账号的 Billing / Actions 可用；
2. 把工作流复制回 `.github/workflows/` 并推送：

   ```bash
   mkdir -p .github/workflows
   cp docs/ci/ci.yml docs/ci/release.yml .github/workflows/
   git add .github/workflows && git commit -m "ci: enable GitHub Actions" && git push
   ```

   - `ci.yml`：push / PR 时在 `windows-latest` 上运行 `tools/validate.py --stress` 与 `--self-check`；
   - `release.yml`：推送 `v*` 标签（或手动触发）时自动校验、打包 `PeachGet.exe`、运行打包后自检，并通过 `gh release create` 创建 Release、上传 exe 与 zip。

3. 之后打 tag 推送即可自动发布；不再需要时也可以在仓库 Settings → Actions 里停用。

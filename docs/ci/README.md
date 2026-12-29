# GitHub Actions 工作流模板

本目录中的 `ci.yml` 与 `release.yml` 可直接作为 GitHub Actions 工作流使用：

- **`ci.yml`**：每次 push / PR 时在 `windows-latest` 上安装依赖，运行 `tools/validate.py --stress` 和 `--self-check`。
- **`release.yml`**：推送 `v*` 标签（或手动触发）时自动校验、用 PyInstaller 打包 `PeachGet.exe`、运行打包后自检，并通过 `gh release create` 创建 Release、上传 exe 与绿色版 zip。

## 为什么放在这里？

仓库初始提交使用的 Token 只有 `repo` 权限、没有 `workflow` 权限，GitHub 会拒绝推送 `.github/workflows/*` 下的文件（`refusing to allow a Personal Access Token to create or update workflow ... without workflow scope`）。因此工作流文件暂存于此，启用只需一步。

## 启用方法

### 方法一：在 GitHub 网页上创建（最简单）

1. 打开仓库 → **Add file → Create new file**；
2. 文件名填 `.github/workflows/ci.yml`，把 `docs/ci/ci.yml` 的内容粘贴进去并提交；
3. 同样创建 `.github/workflows/release.yml`；
4. 之后推送版本标签即可自动发布：

   ```bash
   git tag v1.0.1
   git push origin v1.0.1
   ```

### 方法二：用带 `workflow` 权限的 Token 推送

```bash
mkdir -p .github/workflows
cp docs/ci/ci.yml docs/ci/release.yml .github/workflows/
git add .github/workflows
git commit -m "ci: enable GitHub Actions"
git push
```

## 不开 Actions 也能发布

本地一条命令即可生成 Release 资产，再手动上传到 GitHub Release 页面：

```bash
python tools/build_exe.py --release
# 产物：dist/release/PeachGet-v{版本}-win64.exe 与 .zip
```

<<<<<<< HEAD
# ima-import — 亳州学院 + 网易新闻 → ima 知识库自动导入

基于 GitHub Actions 的公开仓免费额度，自动抓取亳州学院官网与网易矩阵号，
导入 ima 知识库对应文件夹。无需服务器。

## 架构：一公一私

| 仓 | 可见性 | 内容 |
|---|---|
| `ima-import`（本仓） | **公开** | 爬取/导入脚本 + workflow。公开仓 Actions 免费额度无限 |
| `ima-config` | 私有 | 进度状态、网易号清单等私有数据 |

## 抓取范围

- **亳州学院官网**（www.bzuu.edu.cn）：主站导航 + 12 个快捷栏目 + 子站（招生就业/国际教育/亳文化研究/信息公开）
- **网易矩阵号**：网易新闻矩阵文章（网易线迁移后启用）

## ima 配置

| Secret | 说明 |
|---|---|
| `IMA_CLIENT_ID` | ima openapi client_id |
| `IMA_API_KEY` | ima openapi api_key |
| `IMA_KB_ID` | 目标知识库 ID（可选，代码有默认值） |

配置入口：本仓 **Settings → Secrets and variables → Actions**。

## 栏目映射

`sites_to_folders.yaml`（本仓根目录）：栏目 URL → ima 文件夹 ID。
改栏目后手动触发一次 **Actions → 导入** → **Run workflow**。

## 运行节奏

- cron `0 18 */2 * *`（隔天 18:00 UTC = 北京时间隔天 02:00）
- 手动触发：Actions 页 → **亳州学院 + 网易新闻 → ima 知识库导入** → **Run workflow**

## 隐私说明

- 栏目名/网易号清单是订阅偏好，非敏感信息，直接在仓内维护
- ima 凭证只走 secret，绝不提交
- 爬取进度（crawl_results_*.json）随产物提交在本仓
=======
# ima-import
亳州学院官网 + 网易矩阵号 → ima 知识库自动导入（公开仓跑 Actions）
>>>>>>> db928d718828807c81f8d108570cf1d1f18c281e

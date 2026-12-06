## 变更概述
- 目标模块：
- 主要改动：

## 个人自检清单（Solo Maintainer Checklist）
- [ ] 前端 `npx tsc -b && npm run build` 本地通过
- [ ] 后端 `ruff check`、`bandit -ll` 与 `pytest -v` 全部通过
- [ ] 浏览器真机操作验证核心交互与网络请求（0 JS 报错）
- [ ] 无敏感密钥（`.env` / API Key）、本地数据库或二进制文件误入库

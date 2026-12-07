import json
import time

from sqlalchemy.orm import Session

from .config import PROJECT_ROOT, settings
from .models_db import (
    AppSettingDB,
    ConversationDB,
    EvalTemplateDB,
    ModelConfigDB,
    RepoDB,
    ReportTemplateDB,
)
from .services.git_service import inspect_local_git
from .services.llm_service import fetch_remote_models, normalize_base_url
from .services.workspace_service import ensure_repo_workspace

INITIAL_REPORT_MD = """# 企业 PR 缺陷诊断单

> 仓库：{{ repo_name }} · 分支：{{ branch }} · 提交：{{ commit_sha }} · 模型：{{ models }}

## 1. 跨模型审阅发现

{{ cross_review_findings }}

## 2. 自动化测试与集成校验快照

{{ sandbox_results }}

## 3. 质量门禁结论

综合判定：**{{ block_status }}**
"""


async def seed_initial_data(db: Session) -> None:
    """Populate clean baseline templates, workspace settings, and auto-discovered DeepSeek models on first boot."""
    now_ms = int(time.time() * 1000)

    # 1. Global default report dir setting
    if not db.get(AppSettingDB, "default_report_dir"):
        db.add(
            AppSettingDB(
                key="default_report_dir",
                value=str(settings.default_report_dir),
            )
        )

    # 2. Report Templates
    if db.query(ReportTemplateDB).count() == 0:
        default_reports = [
            ReportTemplateDB(
                id="rtpl-1",
                name="企业 PR 缺陷诊断单",
                tags_json=json.dumps(["PR", "缺陷"], ensure_ascii=False),
                enabled=True,
                markdown=INITIAL_REPORT_MD,
                created_at=now_ms,
            ),
            ReportTemplateDB(
                id="rtpl-2",
                name="版本全量验收报告",
                tags_json=json.dumps(["回归", "全量"], ensure_ascii=False),
                enabled=True,
                markdown="# 版本全量验收报告\n\n> 仓库：{{ repo_name }} · 分支：{{ branch }} · 提交：{{ commit_sha }} · 门禁判定：**{{ block_status }}**\n\n## 1. 验收指标汇总\n\n{{ cross_review_findings }}\n\n## 2. 沙箱集成与系统验证\n\n{{ sandbox_results }}",
                created_at=now_ms + 1,
            ),
            ReportTemplateDB(
                id="rtpl-3",
                name="AI 价值与幻觉审计",
                tags_json=json.dumps(["AI", "交叉"], ensure_ascii=False),
                enabled=True,
                markdown="# AI 价值与幻觉审计单\n\n> 评测模型：{{ models }} · 门禁判定：**{{ block_status }}**\n\n## RAG & Agent 指标明细\n\n{{ sandbox_results }}\n\n## 交叉审阅结论\n\n{{ cross_review_findings }}",
                created_at=now_ms + 2,
            ),
            ReportTemplateDB(
                id="rtpl-4",
                name="开源发布自检清单",
                tags_json=json.dumps(["合规"], ensure_ascii=False),
                enabled=False,
                markdown="# 开源发布自检清单\n\n- 仓库：{{ repo_name }}\n- 提交：`{{ commit_sha }}`\n- 门禁判定：**{{ block_status }}**\n\n{{ cross_review_findings }}",
                created_at=now_ms + 3,
            ),
            ReportTemplateDB(
                id="rtpl-5",
                name="极简冒烟结论摘要",
                tags_json=json.dumps(["快检"], ensure_ascii=False),
                enabled=True,
                markdown="# 极简冒烟结论摘要\n\n提交 `{{ commit_sha }}` 冒烟结果：**{{ block_status }}**\n\n{{ cross_review_findings }}",
                created_at=now_ms + 4,
            ),
        ]
        db.add_all(default_reports)

    # 3. Models: auto-fetch real DeepSeek models if key exists in backend/.env
    primary_model_name = "deepseek-chat"
    secondary_model_name = "deepseek-reasoner"

    if db.query(ModelConfigDB).count() == 0:
        if settings.deepseek_api_key:
            fetched, resolved_base, _source, _msg = await fetch_remote_models(
                provider="deepseek",
                api_key=settings.deepseek_api_key,
                base_url=settings.deepseek_base_url,
            )
            if fetched:
                primary_model_name = fetched[0]
                secondary_model_name = fetched[1] if len(fetched) > 1 else fetched[0]
            for idx, model_name in enumerate(fetched):
                db.add(
                    ModelConfigDB(
                        id=f"m-ds-{idx + 1}",
                        name=model_name,
                        provider="deepseek",
                        provider_label="DeepSeek",
                        enabled=True,
                        base_url=resolved_base,
                        api_key=settings.deepseek_api_key,
                        created_at=now_ms + idx,
                    )
                )
        else:
            db.add(
                ModelConfigDB(
                    id="m-ds-1",
                    name="deepseek-chat",
                    provider="deepseek",
                    provider_label="DeepSeek",
                    enabled=True,
                    base_url=normalize_base_url("deepseek", None),
                    api_key="",
                    created_at=now_ms,
                )
            )
    else:
        first_enabled = (
            db.query(ModelConfigDB)
            .filter(ModelConfigDB.enabled == True)  # noqa: E712
            .order_by(ModelConfigDB.created_at.asc())
            .all()
        )
        if first_enabled:
            primary_model_name = first_enabled[0].name
            secondary_model_name = first_enabled[1].name if len(first_enabled) > 1 else first_enabled[0].name

    # 4. Eval Templates
    if db.query(EvalTemplateDB).count() == 0:
        default_eval_tpls = [
            EvalTemplateDB(
                id="etpl-1",
                name="feat/fix 提测模板",
                tags_json=json.dumps(["提测", "交叉"], ensure_ascii=False),
                desc="覆盖等价类与落库集成校验",
                enabled=True,
                hierarchy_mode="3级",
                inherit_chat_model=True,
                primary_model=primary_model_name,
                candidate_models_json=json.dumps([secondary_model_name], ensure_ascii=False),
                eval_mode="交叉评测",
                layers_json=json.dumps([["cap-dual", "cap-lint"], ["cap-eq", "cap-sql", "cap-rag-faith"], ["cap-fact"]]),
                bound_report_template_id="rtpl-1",
                created_at=now_ms,
            ),
            EvalTemplateDB(
                id="etpl-2",
                name="PR 双审阅模板",
                tags_json=json.dumps(["快检", "双模型"], ensure_ascii=False),
                desc="交叉审阅与规范卫生快速流",
                enabled=True,
                hierarchy_mode="2级",
                inherit_chat_model=True,
                primary_model=primary_model_name,
                candidate_models_json=json.dumps([secondary_model_name], ensure_ascii=False),
                eval_mode="交叉评测",
                layers_json=json.dumps([["cap-dual", "cap-lint"], ["cap-fact"]]),
                bound_report_template_id="rtpl-1",
                created_at=now_ms + 1,
            ),
            EvalTemplateDB(
                id="etpl-3",
                name="传统 + RAG 混合验收模板",
                tags_json=json.dumps(["全量", "AI"], ensure_ascii=False),
                desc="全链路集成与防幻觉联合验收",
                enabled=True,
                hierarchy_mode="3级",
                inherit_chat_model=False,
                primary_model=primary_model_name,
                candidate_models_json=json.dumps([secondary_model_name], ensure_ascii=False),
                eval_mode="同步评测",
                layers_json=json.dumps([["cap-lint"], ["cap-eq", "cap-bound", "cap-sql"], ["cap-rag-ret", "cap-rag-faith"]]),
                bound_report_template_id="rtpl-2",
                created_at=now_ms + 2,
            ),
            EvalTemplateDB(
                id="etpl-4",
                name="安全红线阻断快检",
                tags_json=json.dumps(["安全", "2级"], ensure_ascii=False),
                desc="高危注入与死锁快速阻断",
                enabled=True,
                hierarchy_mode="2级",
                inherit_chat_model=True,
                primary_model=primary_model_name,
                candidate_models_json=json.dumps([secondary_model_name], ensure_ascii=False),
                eval_mode="交叉评测",
                layers_json=json.dumps([["cap-dual"], ["cap-sql"]]),
                bound_report_template_id="rtpl-1",
                created_at=now_ms + 3,
            ),
        ]
        db.add_all(default_eval_tpls)

    # 5. Default Local Repo: bind current EVALS-Studio workspace if no repos exist
    if db.query(RepoDB).count() == 0:
        repo_id = "repo-evals-studio"
        ws = ensure_repo_workspace(repo_id)
        branches, commits, _err = inspect_local_git(str(PROJECT_ROOT))
        db.add(
            RepoDB(
                id=repo_id,
                name="EVALS-Studio",
                type="Local Git",
                address=str(PROJECT_ROOT),
                custom_report_dir=str(ws["reports"]),
                pinned=True,
                sort_order=0,
                archived=False,
                branches_json=json.dumps(branches, ensure_ascii=False),
                commits_json=json.dumps(commits, ensure_ascii=False),
                created_at=now_ms,
            )
        )
        db.add(
            ConversationDB(
                id="conv-init-1",
                repo_id=repo_id,
                title="EVALS-Studio 初始评测对话",
                pinned=True,
                archived=False,
                updated_at_label="刚刚",
                messages_json="[]",
                updated_at=now_ms,
            )
        )

    db.commit()

# 参与 LifeTrack 开发

感谢你的兴趣。LifeTrack 是一款完全本地离线的 Windows 桌面应用，代码以「可验证、不弄脏用户数据」为第一原则。

## 1. 开发环境

- Windows 10/11，Python 3.11（推荐 conda 环境名 `lifetrack`）
- 运行依赖：`pip install -r requirements.txt`
- 打包依赖：`pip install -r requirements-dev.txt`
- 可选依赖（XLSX 账单导入）：`pip install -r requirements-optional.txt`

```bash
conda create -n lifetrack python=3.11 -y
conda activate lifetrack
pip install -r requirements.txt -r requirements-dev.txt
python run.py
```

## 2. 测试（提交前必跑）

```bash
python tools/run_tests.py          # 248 项业务与稳定性测试
python tools/ui_acceptance.py      # 99 项界面级验收
```

- 单元测试统一用 `tools/run_tests.py` 入口：直接 `python -m unittest discover -s tests` 会缺少 top-level 目录而漏跑部分模块。
- 界面验收会创建独立临时数据目录；无桌面环境下可设置 `QT_QPA_PLATFORM=offscreen`，Windows 离屏环境如出现字体缺失可补 `QT_QPA_FONTDIR=C:/Windows/Fonts`。
- 专项验证：`tools/scenario_week.py`、`tools/perf_test.py`、`tools/verify_*.py`。

## 3. 代码约定

- 保持 `ui / services / repo` 分层：SQL 只写在 `repo/` 与 `db.py`，业务规则放 `services/`，界面不直接拼接 SQL。
- 金额一律用整数「分」（`amount_fen`），解析用 `Decimal`，不使用浮点存储。
- 数据库结构变更只在 `db.py` 的 `MIGRATIONS` 末尾追加新版本；版本号只进不退，禁止修改已发布的迁移。
- 所有用户输入使用参数绑定；导出的 CSV 需防公式注入；用户内容以 `Qt.PlainText` 渲染。
- 新增功能保持现有蓝白视觉体系（`lifetrack/ui/theme.py`），不要整体换肤。
- 仅面向 Windows 10/11；平台相关调用需对非 Windows 做降级，不引入网络请求与遥测。

## 4. 提交与 PR

- 提交信息使用约定式前缀：`feat:` / `fix:` / `perf:` / `refactor:` / `docs:` / `chore:` / `test:`。
- 一个 PR 只做一件事，附带对应的测试用例，并在描述中写清验证命令与结果。
- CI 会在 Windows 上自动跑单元测试与界面验收；红灯不合并。

## 5. 隐私红线

- **绝不提交个人数据**：`data/`、`demo_data/`、`dist/` 与预打包 zip 均被 `.gitignore` 排除；请勿在 issue、PR 或截图中附带真实数据库、备份、账单或包含本机路径的界面截图。
- 演示与复现请使用 `python tools/demo_seed.py`，它会生成虚构数据。

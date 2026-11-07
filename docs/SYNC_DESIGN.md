# LifeTrack 跨平台与同步技术方案（v1.1.0 设计稿）

> 本文是设计方案，**本轮不实现 Android 客户端、不实现网络同步**。
> 目的是把当前 Windows 版的数据结构、迁移机制和边界提前梳理清楚，避免未来为了同步而推翻已有数据。

## 1. 现状评估

### 1.1 分层是否与 UI 解耦

当前结构：

```
lifetrack/
├─ db.py            连接、迁移、备份、恢复校验
├─ models.py        纯 dataclass，无 Qt 依赖
├─ repo/            SQL 与行映射（不依赖 Qt）
├─ services/        业务规则、校验、统计（不依赖 Qt）
├─ ui/              PyQt5 界面、组件、图表
└─ app.py           进程入口
```

核查结果：

- `repo/` 与 `services/` **没有导入 PyQt5**，可以脱离界面单独测试（现有 118 项测试中大部分直接调用服务层）。
- `ui/` 只通过 `Services` 门面访问数据，没有页面直接写 SQL（少量页面读取 `services.*_repo` 的只读方法）。
- 因此，未来 Android 端有两条可行路线：
  1. **Kotlin + Room 重写数据层**，以本文定义的接口与同步协议为准；
  2. **Python-for-Android + Kivy/原生 UI**，直接复用 `services/`（比 PyQt5 更容易移植，但生态与体验弱于 Kotlin）。

推荐路线 1：Android 端体验更好，服务层逻辑（校验、统计口径）以测试用例为契约在 Kotlin 侧重写。

### 1.2 现有数据库

| 表 | 主键 | 时间元数据 | 备注 |
|---|---|---|---|
| categories | INTEGER 自增 | created_at | 名称 + 类型唯一 |
| time_entries | INTEGER 自增 | created_at / updated_at | v1.1 新增 schedule_id、occurrence_date |
| expenses | INTEGER 自增 | created_at / updated_at | 金额以「分」存储 |
| budgets | month 文本主键 | updated_at | 按月唯一 |
| schedules | INTEGER 自增 | created_at / updated_at | 重复规则查询时展开 |
| schedule_status | (schedule_id, occurrence_date) 复合主键 | updated_at | 单次完成/取消 |
| diaries | INTEGER 自增 | created_at / updated_at | date 唯一 |
| habits | INTEGER 自增 | created_at | 无 updated_at |
| habit_logs | INTEGER 自增 | created_at | (habit_id, date) 唯一 |
| timer_state | 固定 id=1 | updated_at | 单例 |
| activity_templates | INTEGER 自增 | created_at / updated_at | v1.1 新增 |
| trash | INTEGER 自增 | deleted_at / restored_at | 删除墓碑 + 快照 |
| reminder_log | 复合主键 | fired_at | 提醒去重 |
| settings | 文本主键 | — | 偏好 |

## 2. 稳定唯一标识

### 2.1 问题

`INTEGER PRIMARY KEY AUTOINCREMENT` 只在本机唯一。两端各自新增记录时，`id=5` 在 Windows 和 Android 上可能指向完全不同的记录，直接合并会串数据。

### 2.2 建议方案

为需要同步的表增加两列：

```sql
ALTER TABLE time_entries ADD COLUMN uid TEXT;        -- UUIDv4，全局唯一
ALTER TABLE time_entries ADD COLUMN device_id TEXT;  -- 首次创建该记录的设备
CREATE UNIQUE INDEX idx_time_entries_uid ON time_entries(uid);
```

- `uid`：客户端生成 UUIDv4，写入后不再改变；
- `device_id`：安装时生成一次（存 `settings`），用于冲突排查与「最后修改来自哪台设备」；
- 本地仍保留自增 `id` 作为外键与索引键，**同步层只认 `uid`**；
- 迁移时为已有行批量生成 `uid`（SQLite 没有内置 uuid 函数，需要在 Python 迁移函数里逐行生成，或使用 `lower(hex(randomblob(16)))` 作为近似 UUID）。

### 2.3 何时做

建议在真正开始双端开发时，作为 schema v3 一次性完成；本轮只在 `trash` 中保留了删除墓碑，已经为同步打基础，不需要提前给所有表加空列。

## 3. 元数据与删除状态

### 3.1 已有

- 主要业务表都有 `created_at` / `updated_at`（`habits.created_at` 为日期，`habit_logs` 只有 `created_at`）。
- v1.1 的 `trash` 表保存了被删除记录的完整快照与 `deleted_at`，恢复后写 `restored_at`，**本身就是删除墓碑**。

### 3.2 缺口

| 缺口 | 影响 | 建议 |
|---|---|---|
| `habits` 没有 `updated_at` | 改名/改色无法判断新旧 | v3 增加 |
| `habit_logs` 没有 `updated_at` | 取消打卡无法同步 | v3 增加 |
| `categories` 没有 `updated_at` | 分类改名冲突 | v3 增加 |
| 没有统一的 `deleted_at` 列 | 同步时需要读 `trash` 表推断 | 保持 trash 方案，同步层把 trash 当作 tombstone 流 |

### 3.3 冲突规则（建议）

- **时间记录 / 花销 / 日记**：同一 `uid` 以 `updated_at` 较新者为准（Last-Write-Wins）。日记若两端同时写同一天，保留较新版本，另一版本进入冲突箱（可人工查看）。
- **日程状态**：`schedule_status` 以 `(uid, occurrence_date)` 为键，完成/取消状态独立合并，避免整条日程覆盖。
- **习惯打卡**：`(habit_uid, date, done)` 以 `updated_at` 较新者为准；取消打卡通过 `done=0` 记录而不是删除行，便于同步。
- **删除**：墓碑优先。若 A 删除、B 修改，默认「删除优先」，但把 B 的版本放进回收站，用户可恢复。

## 4. 迁移机制（已落地）

v1.1.0 的迁移实现：

1. 版本号存在 `PRAGMA user_version`，同时用 `schema_migrations(version, name, applied_at)` 记录审计信息；
2. `MIGRATIONS` 是 `(version, name, apply(conn))` 列表，**只追加，不修改历史**；
3. 每个版本在独立事务中执行：`BEGIN IMMEDIATE → apply → 写 user_version → 写 schema_migrations → COMMIT`；
4. 失败立即 `ROLLBACK`，数据库停留在上一个可用版本；
5. 升级前自动把整库备份到 `backups/pre_migrate_v{old}_to_v{new}_{时间}.db`；
6. 旧版本数据库（v1.0.1）打开时自动升级到 v2，历史数据完整保留（已有测试覆盖）；
7. 结构变更只做「加列 / 加表 / 加索引」，不做破坏性修改；新列必须有默认值或允许 NULL。

## 5. 同步架构建议

### 5.1 不要用「云盘同步 SQLite 文件」

把 `lifetrack.db` 放进 OneDrive/坚果云等实时同步目录，会出现：

- 两端同时写入时文件级冲突，产生 `lifetrack (1).db` 之类的副本；
- WAL 模式下 `-wal` / `-shm` 文件不同步会导致数据库损坏；
- 没有合并语义，只能整库覆盖，必然丢数据。

因此：**SQLite 只作为本地存储，同步走记录级协议。**

### 5.2 推荐结构

```
Windows 客户端 ─┐
                ├─ HTTPS API ─ 服务端（PostgreSQL）
Android 客户端 ─┘                 ├─ 账号与设备表
                                  ├─ 记录表（按 uid 唯一）
                                  └─ 操作日志（可选）
```

- 客户端本地仍是 SQLite（离线优先）；
- 每次写操作在本地事务中同时写入 `outbox`（待上传变更）；
- 联网后按 `updated_at` 游标增量上传/下载；
- 服务端按 `uid` UPSERT，并用版本号/时间戳拒绝旧数据；
- 客户端收到远端变更后写入本地，并更新 `last_sync_at`。

### 5.3 为什么用「操作日志」而不是「整表对比」

- 整表对比在数据量大时流量与计算都高；
- 操作日志天然支持删除墓碑、冲突检测与断点续传；
- `trash` 表已经记录了删除快照，可以直接转换为 `delete` 操作。

### 5.4 附件（未来日记图片）

- 图片不放进 SQLite，走对象存储（S3 兼容）；
- 数据库只存 `attachment_uid`、`sha256`、`size`；
- 上传前去重（按 sha256），下载按需缓存；
- 端到端加密时，图片与数据库字段使用同一密钥体系。

## 6. 加密与隐私评估

### 6.1 现状风险

- 数据库与备份都是**明文 SQLite**；
- 任何能登录 Windows 账户或拿到数据目录的人都能直接读取日记与消费记录；
- 备份文件复制到 U 盘/网盘后同样明文。

### 6.2 可选方案

| 方案 | 优点 | 代价 |
|---|---|---|
| SQLCipher（`pysqlcipher3` / `sqlcipher3`） | 整库加密，SQL 不变 | 需要替换驱动与打包 DLL；密钥丢失无法恢复 |
| 字段级加密（日记正文、备注） | 可只保护敏感字段 | 无法对密文做搜索/统计，改动大 |
| 备份加密（AES-GCM + 口令） | 改动小，保护导出文件 | 运行中的数据库仍明文 |
| Windows 账户 + BitLocker | 零开发成本 | 依赖系统配置，跨设备无效 |

### 6.3 本轮结论

**不强行上线加密**。原因：

1. 密钥管理没有完善方案时，用户忘记口令会永久丢失全部生活记录；
2. SQLCipher 会改变数据库文件格式，备份/恢复/迁移链路都要重新验证；
3. 当前更紧迫的是功能与可靠性。

建议下一阶段按以下顺序推进：

1. 先做**备份口令加密**（导出时可选），解决「备份被复制」的风险；
2. 再评估 SQLCipher：密钥存 Windows Credential Manager / Android Keystore，提供「恢复码」；
3. 文档中明确告知用户：数据目录等同于隐私目录，建议启用系统磁盘加密。

## 7. Android 端建议

### 7.1 技术栈

- Kotlin + Jetpack Compose；
- Room（SQLite）作为本地库；
- WorkManager 负责后台同步与提醒；
- 通知使用 `NotificationManager` + `AlarmManager`（比桌面端更可靠）。

### 7.2 需要复刻的业务契约

以现有测试为规格：

- 金额：整数分；
- 时间记录：跨午夜拆分、重叠拦截、计时器 24 小时按天拆分；
- 日程：重复规则查询时展开，`schedule_status` 按 occurrence 独立；
- 日记：按日期唯一；
- 习惯：连续天数、完成率（从创建日起算）、停用保留历史；
- 统计：周期对比、计划/实际只统计关联记录。

### 7.3 分阶段

| 阶段 | 内容 | 验收 |
|---|---|---|
| A | 本地 CRUD + 统计，无同步 | 与 Windows 端同数据得到同样统计 |
| B | 账号 + 单向备份（手机→云） | 换机可恢复 |
| C | 双向增量同步 | 两端各改一条，合并后都不丢 |
| D | 冲突箱与附件 | 冲突可人工选择 |

## 8. 本轮已为未来做的准备

1. `trash` 表：删除墓碑 + 完整快照，可直接转为同步操作；
2. `schema_migrations`：迁移可审计、可重复执行；
3. `settings` 表：偏好与设备级配置有统一位置（未来放 `device_id`）；
4. 服务层与 UI 解耦：业务规则可被 Android 端按测试契约复刻；
5. 时间记录与日程的关联使用 `(schedule_id, occurrence_date)`，重复日程的每次执行都有独立标识，天然适合同步。

## 9. 明确不做的事

- 不把 SQLite 文件放进云盘做「实时同步」；
- 不在没有密钥恢复方案时启用整库加密；
- 不在本轮为「可能用到」的字段大改稳定表结构。

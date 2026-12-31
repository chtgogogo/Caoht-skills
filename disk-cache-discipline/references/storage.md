# 落盘与迁移

示例从技能根目录执行，按环境替换 Python 启动命令和路径。脚本读取本机配置，文件缺失时按通用默认值工作。

## 一、缓存与环境重定向

| 工具 | 环境变量 | 说明 |
|---|---|---|
| pip | `PIP_CACHE_DIR` | 或 `pip install --cache-dir <非系统盘>` |
| npm / pnpm | `npm_config_cache` / `PNPM_HOME` | pnpm 的真实位置**只认 `pnpm store path` 的实查值**，`PNPM_HOME` 只是提示 |
| HuggingFace | `HF_HOME` | **下载模型前**先设，否则权重直落系统盘 |
| 其它 | — | 任何"默认往用户目录 `.cache` 写"的工具，**先查它的缓存环境变量**，指到非系统盘 |

**原则**：动手前先问"这个工具默认写哪"，而不是装完了才发现系统盘少了 20G。

---

## 目录位置与迁移核对

程序固定写到系统盘时，先看自身是否支持设置位置。只在明确需要时用目录联接。看链接属性和真实目标，确认源目录、非系统盘空目标及登记文件彼此独立。已指向正确位置就结束。错误链接需先核实真实数据位置和现有使用者。不要递归删除链接，不能假定所有平台和工具的链接处理相同。

先从占用最大的目录向下看，找到能识别内容的层次。浏览器状态库、离线缓存、应用工具目录和普通下载可能并存。不能按父目录名整批清理。按情况留好单独备份，停止相关写入。迁移时检查占用后复制，比对大小与 SHA-256，旧目录改名保留，建链并试写，成功后才清理原实体。哈希只比文件内容，不能证明访问权限等元数据相同。

## 操作示例

```text
python -B scripts/disk_check.py --json --no-personal-config
python -B scripts/disk_check.py --scan-user
python -B scripts/disk_check.py --clean --target "<已核实的缓存目录>"
python -B scripts/disk_check.py --migrate --from "<源目录>" --to "<非系统盘空目标>"
python -B scripts/disk_check.py --migrate --rollback --journal "<迁移登记文件>"
```

示例均只预演或体检。核对输出及授权后，将 `--apply` 追加到对应动作。回退只用于未完成的迁移，检查登记阶段和实际文件。复制阶段只回收经校验确认属于源的副本，切换阶段恢复原目录并保留目标。失败先看现场，不删登记文件硬重跑。已完成的迁移另作计划。

**配置化（全部四项都能覆盖，内置默认不含任何具体盘符）**：

| 键（`personal.local.md` 里写 `键: 值`） | 命令行开关 | 内置默认 |
|---|---|---|
| `system_drive` | `--system-drive` | 探测 `%SystemDrive%`，探不到才回落 `C:` |
| `data_drives` | `--data-drives` | `auto`（枚举本机在场的所有盘） |
| `free_gb_threshold` | `--threshold` | `15`（GB） |
| `clean_roots` | `--clean-root`（可重复） | 用户目录下的 `AppData\Local`、`AppData\Roaming`、`Temp`、`.cache` |
| `user_suspects` / `max_scan_entries` | — | 空 / `4000`（扫描项上限，超限则判「没看完，按需确认」） |

- 不想让它读个人层：`--no-personal-config`（发布仓的访客没有 `personal.local.md`，行为自动走通用默认）。
- 键名写错会**报警并不采用**，不会静默按默认值跑（防止"我明明配了"）。

清理受允许根、数据类型和链接限制。`clean_allowlist.local.md` 只能在已授权并逐项核实的目录上使用，不随包分发。体检退出码 0 表示已检查项未报告异常，1 为失败，2 表示有警告。命令行用法错误也返回 2，结合输出判断。

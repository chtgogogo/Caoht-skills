# 磁盘与缓存纪律（disk-cache-discipline · v1.3.0）

> [← 返回总目录](../README.md#skills-index) · [技能入口](../disk-cache-discipline/SKILL.md) · [本版变化](../disk-cache-discipline/CHANGELOG.md)

迁移缓存后，目标目录可能已经收到新文件。回退要先判断哪些内容必须保留。

## 试着这样问

> 下载后系统盘空间变少。先查模型权重、临时文件和缓存分别落在哪，不要移动或清理。

## 关键判断

核对应用的实际路径和当前进程配置，分别估算下载、解压和运行时空间。目录名相同也可能分别装着可重建缓存和离线队列。迁移时记录原件、目标与复制结果，回退前重新比较内容。

## 怎样检查结果

先交付占用来源和可回收判断。只有授权与现状都覆盖同一对象时才执行。若回退发现新增文件，应保留文件并指出差异。

在技能目录执行以下命令。

```sh
python -B evals/test_disk_contract.py
```

测试只用临时数据。非 Windows 环境会跳过 Windows 专用场景，检查输出中的跳过数。

## 适用边界

预演不会自动取得清理权限。Windows 目录联接操作只用于支持该机制的系统。默认落点建议要结合本机容量和工具实际行为。

## 深入阅读

- [选择缓存位置并核对迁移条件](../disk-cache-discipline/references/storage.md)
- [查看体检、迁移和回退参数](../disk-cache-discipline/scripts/disk_check.py)
- [在临时目录检查预演与新增内容保护](../disk-cache-discipline/evals/test_disk_contract.py)

---

[← 返回总目录](../README.md#skills-index) · 下一篇 → [踩坑日志](A-Cao-踩坑日志-经验教训沉淀.md)

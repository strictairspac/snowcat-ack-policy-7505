"""维护剧本更正（维护窗记错）的领域逻辑。

更正只允许调整备机维护窗（中断区间）。回放中的批次始终使用入队时冻结的剧
本版本；更正登记后，故障前维护窗发生变化的已完成批次先暂停交班，再按最新版
本重算。重算结果与原批次留档比对：答复路径或可恢复凭条变化即撤回交班。
"""

from .inputs import parse
from .admission import simulate


def outage_windows(payload):
    """提取剧本中各备机的维护窗，按备机名建立索引。"""
    replicas, _, _, _, _ = parse(payload)
    return {item.name: item.outages for item in replicas}


def windows_before_crash(windows, crash):
    """只保留故障时点（含故障时刻本身）之前的维护窗，窗口在故障点截断。"""
    trimmed = {}
    for name, spans in windows.items():
        kept = []
        for start, end in spans:
            if start >= crash:
                break
            kept.append((start, min(end, crash)))
        trimmed[name] = tuple(kept)
    return trimmed


def maintenance_changed(previous_payload, corrected_payload):
    """故障前的维护窗是否发生变化；变化只看故障点之前的区间。"""
    old = windows_before_crash(outage_windows(previous_payload), previous_payload["failure_at"])
    new = windows_before_crash(outage_windows(corrected_payload), corrected_payload["failure_at"])
    if set(old) != set(new):
        return True
    return any(old[name] != new[name] for name in old)


def _row_index(result):
    return {row["写入号"]: row for row in result["rows"]}


def _diff_codes(original, recomputed):
    """比对两次结果，返回答复路径或可恢复凭条发生变化的写入号（有序）。"""
    before = _row_index(original)
    after = _row_index(recomputed)
    changed = []
    for code in sorted(set(before) | set(after), key=lambda item: item):
        old_row = before.get(code)
        new_row = after.get(code)
        if old_row is None or new_row is None:
            changed.append(code)
            continue
        if (old_row.get("答复路径") != new_row.get("答复路径")
                or old_row.get("恢复时缺失") != new_row.get("恢复时缺失")):
            changed.append(code)
    return changed


def recompute(original_result, corrected_payload, parameter):
    """用更正后的最新剧本重算，并与原批次结果逐项比对。"""
    replicas, writes, quorum, crash, promoted = parse(corrected_payload)
    rows, strict, planned, lost = simulate(writes, replicas, quorum, crash, promoted, parameter)
    result = {
        "summary": f"严格同步在故障前可答复 {strict} 笔，当前策略可答复 {planned} 笔；从{promoted}恢复时已答复但缺失 {lost} 笔。",
        "metrics": {"严格答复": strict, "策略答复": planned, "已答复缺失": lost},
        "rows": rows,
    }
    changed_codes = _diff_codes(original_result, result)
    return result, changed_codes

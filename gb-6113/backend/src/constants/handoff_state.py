from enum import StrEnum


class HandoffState(StrEnum):
    # 更正前完成、且不受任何更正影响：可正常交班
    CLEARED = "cleared"
    # 故障前维护窗有变化，暂停交班，等待最新版本重算
    PAUSED = "paused"
    # 最新版本重算完成，答复路径与可恢复凭条均未变化：恢复交班
    RENEWED = "renewed"
    # 重算发现答复路径或可恢复凭条变化：撤回交班，原批次与签字留档
    WITHDRAWN = "withdrawn"

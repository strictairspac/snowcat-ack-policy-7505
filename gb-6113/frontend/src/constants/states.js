export const States = Object.freeze({
  queued: "等待执行", done: "已完成", failed: "执行失败", skipped: "旧版跳过",
});

export const Handoffs = Object.freeze({
  cleared: "可以交班",
  paused: "暂停交班",
  renewed: "重算放行",
  withdrawn: "撤回交班",
});

export const Actions = Object.freeze({
  create_case: "登记资料", enqueue: "提交执行", done: "执行完成", failed: "执行失败",
  review: "复核签署", correction: "登记更正", recompute_done: "重算完成",
  recompute_skip: "旧版跳过", recompute_failed: "重算失败",
});

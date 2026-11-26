import { api } from "../api/workbench.js";
import { empty, pageHeading, section } from "../components/common/panel.js";
import { status } from "../components/common/status.js";
import { table } from "../components/common/table.js";
import { Actions, Handoffs } from "../constants/states.js";
import { el } from "../utils/dom.js";
import { time } from "../utils/format.js";

export async function overview(config) {
  const [cases, runs, corrections, audit] = await Promise.all([
    api.cases(), api.runs(), api.corrections(), api.audit()]);
  const latest = runs[0];
  const openHandoffs = runs.filter(run => run.handoff === "paused" || run.handoff === "withdrawn");
  return el("div", {class: "page overview"},
    pageHeading(config.modules[0], config.team, el("a", {class: "button", href: "#cases"}, config.modules[1])),
    el("div", {class: "feature"},
      el("div", {}, el("h2", {}, config.title), el("p", {}, config.description)),
      el("aside", {}, el("h3", {}, config.direction), el("p", {}, config.mechanism))),
    el("div", {class: "split"},
      section(`现有${config.unit}`,
        cases.length ? table(["编号", "名称", "登记人"], cases.slice(0, 4).map(item => [item.code, item.title, item.created_by]), "近期资料") : empty("进入资料页登记第一条资料。")),
      section("最近执行", latest ?
        el("div", {class: "stack"}, status(latest.status), el("strong", {}, latest.case_title),
          el("span", {class: `handoff handoff-${latest.handoff}`}, Handoffs[latest.handoff] || latest.handoff),
          el("a", {href: `#runs/${latest.id}`}, "查看执行进度")) :
        empty("选择演示资料并提交执行，此处会显示处理进度。"))),
    section("交班提醒", openHandoffs.length ? table(
      ["批次", "资料", "交班状态", "原因"],
      openHandoffs.map(run => [
        el("a", {href: `#evidence/${run.id}`}, `#${run.id}`), run.case_title,
        el("span", {class: `handoff handoff-${run.handoff}`}, Handoffs[run.handoff] || run.handoff),
        run.handoff_reason || "—",
      ]), "待处理交班") :
      empty("没有暂停或撤回的批次；登记更正后受影响批次会在这里提示。")),
    section("剧本更正版本", corrections.length ? table(
      ["版本", "名称", "受影响批次", "登记人", "时间"],
      corrections.slice(-5).map(item =>
        [`#${item.seq}`, item.title, item.affected_runs, item.actor, time(item.created_at)]),
      "更正登记顺序") : empty("尚无更正登记。")),
    section("操作记录", audit.length ?
      table(["动作", "账号", "对象编号", "时间"], audit.slice(0, 8).map(item =>
        [Actions[item.action] || item.action, item.actor, item.entity_id, time(item.created_at)]), "审计操作记录") :
      empty("登记、执行与签核会留下操作记录。")));
}

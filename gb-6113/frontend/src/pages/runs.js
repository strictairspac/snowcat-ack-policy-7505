import { api } from "../api/workbench.js";
import { empty, pageHeading, section } from "../components/common/panel.js";
import { status } from "../components/common/status.js";
import { table } from "../components/common/table.js";
import { poll } from "../hooks/poll.js";
import { Handoffs, States } from "../constants/states.js";
import { el } from "../utils/dom.js";
import { time } from "../utils/format.js";

function handoffBadge(run) {
  return el("span", {class: `handoff handoff-${run.handoff}`, "data-handoff": run.handoff},
    Handoffs[run.handoff] || run.handoff);
}

function recomputePanel(jobs) {
  if (!jobs.length) return empty("该批次没有更正重算记录。");
  return table(["版本", "状态", "受影响", "变化写入号", "摘要", "失败原因", "完成时间"],
    jobs.map(job => [
      `#${job.correction_seq}`,
      el("span", {class: `status state-${job.status}`, "data-state": job.status}, States[job.status] || job.status),
      job.affected ? "是" : "否",
      job.changed_codes?.length ? job.changed_codes.join("、") : "—",
      job.digest ? el("code", {}, job.digest.slice(0, 18)) : "—",
      job.failure || "—",
      time(job.finished_at),
    ]), "更正重算记录");
}

function reportState(run, jobs) {
  const busy = run.status === "queued" || jobs.some(job => job.status === "queued");
  const message = run.status === "queued"
    ? "后台正在按入队版本回放，页面会自动更新。"
    : run.failure || run.result?.summary;
  return el("div", {class: "stack", id: "run-state"},
    status(run.status),
    el("p", {}, message),
    el("div", {class: "handoff-line"},
      el("strong", {}, "交班结论："), handoffBadge(run),
      el("p", {class: "handoff-reason"}, run.handoff_reason || "当前版本可以交班。")),
    el("p", {class: "muted"}, `入队冻结版本：#${run.snapshot_seq ?? 0}`),
    run.status === "done" ? el("a", {class: "button", href: `#evidence/${run.id}`}, "查看业务证据") : null,
    busy ? el("p", {class: "muted"}, "重算队列处理中，结论会自动刷新。") : null);
}

export async function runsPage(config, route, signal) {
  const items = await api.runs();
  const latest = route.id ? await api.run(route.id, signal) : items[0];
  let jobs = latest ? await api.runRecomputes(latest.id) : [];
  const detail = latest ? reportState(latest, jobs) : empty("进入资料页，选用一个业务样本并提交执行。");

  async function refresh() {
    try {
      const next = await api.run(latest.id, signal);
      jobs = await api.runRecomputes(latest.id);
      if (!signal.aborted) {
        detail.replaceChildren(...reportState(next, jobs).childNodes);
        const badge = document.querySelector(`[data-run="${next.id}"] .status`);
        if (badge) badge.replaceWith(status(next.status));
      }
      const busy = next.status === "queued" || jobs.some(job => job.status === "queued");
      return busy;
    } catch (error) {
      if (!signal.aborted) detail.append(el("p", {role: "alert"}, error.message));
      return false;
    }
  }
  const initialBusy = latest?.status === "queued" || jobs.some(job => job.status === "queued");
  if (initialBusy) poll(refresh, signal);

  return el("div", {class: "page"},
    pageHeading(config.modules[2], config.parameter_label),
    latest ? section(latest.case_title, detail) : detail,
    latest ? section("更正重算留档", recomputePanel(jobs)) : null,
    section("执行批次", items.length ? table(["资料", "编号", "冻结版本", "参数", "状态", "交班", "提交时间"],
      items.map(run => [
        el("a", {"data-run": run.id, href: `#runs/${run.id}`}, run.case_title), run.id,
        `#${run.snapshot_seq ?? 0}`, run.parameter,
        el("span", {"data-run": run.id}, status(run.status)), handoffBadge(run), time(run.created_at),
      ]), "执行批次") : empty("暂无执行记录。")));
}

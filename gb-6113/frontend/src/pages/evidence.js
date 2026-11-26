import { api } from "../api/workbench.js";
import { errorText, field } from "../components/common/fields.js";
import { empty, pageHeading, section } from "../components/common/panel.js";
import { resultTable } from "../components/common/table.js";
import { submit } from "../hooks/submit.js";
import { Handoffs } from "../constants/states.js";
import { el } from "../utils/dom.js";
import { cell, download, time } from "../utils/format.js";

function reviewForm(id, saved) {
  const form = el("form", {id: "review-form"},
    field("复核意见", el("textarea", {name: "note", required: true, minlength: 3, maxlength: 500, rows: 3})),
    errorText(), el("button", {type: "submit"}, "签署复核"));
  submit(form, async values => saved(await api.submitReview(id, {note: values.get("note")})));
  return form;
}

function signature(review) {
  return el("div", {"data-testid": "reviewed", class: "signature"},
    el("strong", {}, `已签署 · ${review.actor}`), el("p", {}, review.note), el("time", {}, time(review.created_at)));
}

function handoffBanner(run) {
  const allowed = run.handoff === "cleared" || run.handoff === "renewed";
  return el("div", {class: `handoff-banner handoff-${run.handoff}`, "data-handoff": run.handoff, role: "status"},
    el("strong", {}, `交班结论：${Handoffs[run.handoff] || run.handoff}`),
    el("p", {}, run.handoff_reason || (allowed ? "当前剧本版本下可以交班。" : "当前不能交班。")),
    el("small", {}, `入队冻结版本 #${run.snapshot_seq ?? 0}；撤回批次的原结果与签字仍在本页留档。`));
}

export async function evidencePage(config, user, route) {
  const runs = (await api.runs()).filter(item => item.status === "done");
  const run = route.id ? await api.run(route.id) : runs[0];
  if (!run?.result) return el("div", {class: "page"},
    pageHeading(config.modules[3], null), empty("成功执行一个批次后可以查看、签核和下载证据。"),
    el("a", {href: "#runs"}, config.modules[2]));

  const [review, recomputes] = await Promise.all([
    api.review(run.id), api.runRecomputes(run.id),
  ]);
  const signable = run.handoff === "cleared" || run.handoff === "renewed";
  const issue = errorText();
  const button = el("button", {type: "button", onclick: async () => {
    button.disabled = true;
    issue.textContent = "";
    try {
      await download(await api.export(run.id), `evidence-${run.id}.json`);
    } catch (error) {
      issue.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  }}, "导出证据");
  const signing = el("div", {});
  if (review) {
    signing.append(signature(review));
  } else if (user.role !== "reviewer") {
    signing.append(empty("待复核员签署。"));
  } else if (!signable) {
    signing.append(el("p", {class: "feedback", role: "alert"},
      `当前状态「${Handoffs[run.handoff] || run.handoff}」不能签署放行：${run.handoff_reason || "等待最新版重算"}`));
  } else {
    signing.append(reviewForm(run.id, data => signing.replaceChildren(signature(data))));
  }
  const options = el("select", {"aria-label": "选择已完成的批次", onchange: event => {
    location.hash = `evidence/${event.target.value}`;
  }}, runs.map(item => el("option", {value: item.id, selected: item.id === run.id}, `#${item.id} ${item.case_title}`)));
  return el("div", {class: "page evidence"},
    pageHeading(config.modules[3], run.case_title, button),
    issue, options,
    handoffBanner(run),
    el("section", {class: "feature evidence-summary"}, el("div", {}, el("h2", {}, "批次判定"), el("p", {}, run.result.summary)),
      el("details", {}, el("summary", {}, "证据摘要"), el("code", {}, run.digest))),
    el("dl", {class: "metrics"}, Object.entries(run.result.metrics).map(([label, value]) =>
      el("div", {}, el("dt", {}, label), el("dd", {}, cell(value))))),
    section("业务结果明细", run.result.rows.length ? resultTable(run.result.rows) : empty("此批次无明细。")),
    section("更正重算留档", recomputes.length ? resultTable(recomputes.map(job => ({
      "更正版本": `#${job.correction_seq}`,
      "状态": job.status,
      "受影响": job.affected ? "是" : "否",
      "变化写入号": job.changed_codes?.length ? job.changed_codes.join("、") : "—",
      "失败原因": job.failure || "—",
      "完成时间": time(job.finished_at),
    }))) : empty("该批次没有更正重算记录。")),
    section("复核签署", signing));
}

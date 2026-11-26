import { api } from "../api/workbench.js";
import { errorText, field } from "../components/common/fields.js";
import { empty, pageHeading, section } from "../components/common/panel.js";
import { table } from "../components/common/table.js";
import { submit } from "../hooks/submit.js";
import { navigate } from "../router/router.js";
import { Handoffs, States } from "../constants/states.js";
import { el } from "../utils/dom.js";
import { time } from "../utils/format.js";

function registrationForm(config, latestPayload, latestSeq, feedback) {
  const data = latestPayload ? JSON.stringify(latestPayload, null, 2) : "{}";
  const form = el("form", {id: "correction-form"},
    field("更正名称", el("input", {name: "title", required: true, minlength: 2, maxlength: 120,
      placeholder: "例如：北坡维护窗更正"})),
    field("更正说明", el("input", {name: "reason", maxlength: 420, placeholder: "值班员发现维护窗记错的情况"})),
    field(`${config.unit}更正内容（仅维护窗变化会影响交班）`,
      el("textarea", {name: "payload", spellcheck: "false", required: true, rows: 14}, data),
      latestSeq === 0 ? "当前为最初版本，登记后成为第 1 版。" : `已带入第 ${latestSeq} 版剧本，可只改维护窗。`),
    errorText(), el("button", {type: "submit"}, "登记更正"));
  submit(form, async values => {
    let payload;
    try {
      payload = JSON.parse(values.get("payload"));
    } catch {
      throw new Error("剧本 JSON 无法解析，请检查括号、引号和逗号");
    }
    const entry = await api.registerCorrection({
      title: values.get("title"), reason: values.get("reason") || "", payload,
    });
    feedback.textContent = `第 ${entry.seq} 版已登记，${entry.affected_runs} 个批次暂停交班，等待最新版重算。`;
    navigate(`corrections/${entry.id}`);
  });
  return form;
}

function recomputeBadge(job) {
  return el("span", {class: `status state-${job.status}`, "data-state": job.status}, States[job.status] || job.status);
}

export async function correctionsPage(config, user, route) {
  const [corrections, runs] = await Promise.all([api.corrections(), api.runs()]);
  const isOperator = user.role === "operator";
  const latest = corrections.at(-1);
  const latestPayload = latest?.payload;
  const latestSeq = latest?.seq ?? 0;
  const inlineFeedback = el("p", {role: "status", class: "feedback"});

  const selected = route.id ? corrections.find(item => item.id === route.id) : latest;
  let recomputePanel = empty("登记更正后，这里显示受影响批次的重算进度。");
  if (selected) {
    const jobs = await api.correctionRecomputes(selected.id);
    recomputePanel = jobs.length ? table(
      ["批次", "版本", "状态", "受影响", "变化写入号", "失败原因"],
      jobs.map(job => [
        el("a", {href: `#runs/${job.run_id}`}, `#${job.run_id}`),
        `#${job.correction_seq}`,
        recomputeBadge(job),
        job.affected ? "是" : "否",
        job.changed_codes?.length ? job.changed_codes.join("、") : "—",
        job.failure || "—",
      ]), "更正重算任务") : empty("本版更正没有需要重算的批次。");
  }

  const handoffPanel = table(
    ["批次", "资料", "冻结版本", "交班状态", "原因"],
    runs.map(run => [
      el("a", {href: `#runs/${run.id}`}, `#${run.id}`),
      run.case_title,
      run.snapshot_seq ?? 0,
      el("span", {class: `handoff handoff-${run.handoff}`}, Handoffs[run.handoff] || run.handoff),
      run.handoff_reason || "—",
    ]), "批次交班状态");

  return el("div", {class: "page corrections"},
    pageHeading(config.modules[4], "回放按入队版本执行；更正后故障前维护窗变化的批次先暂停，再用最新版重算。"),
    section("更正登记顺序", corrections.length ? table(
      ["版本", "名称", "说明", "登记人", "受影响批次", "时间", ""],
      corrections.map(item => [
        `#${item.seq}`, item.title, item.reason || "—", item.actor, item.affected_runs,
        time(item.created_at),
        el("a", {href: `#corrections/${item.id}`, "aria-current": item.id === selected?.id ? "true" : null}, "查看重算"),
      ]), "更正登记顺序") : empty("还没有更正登记。两份更正同时提交时，以这里的登记顺序为准。")),
    el("div", {class: "split case-split"},
      section("批次交班总览", handoffPanel),
      isOperator
        ? section("登记维护窗更正", [inlineFeedback, registrationForm(config, latestPayload, latestSeq, inlineFeedback)])
        : section("剧本更正（只读）", empty("仅资料操作员可以登记更正；当前账号可查看登记顺序与重算留档。"))),
    section(selected ? `第 ${selected.seq} 版重算留档` : "重算留档", recomputePanel));
}

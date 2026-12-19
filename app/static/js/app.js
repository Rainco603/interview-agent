/* Interview-Agent 前端逻辑（原生 JS，无外部依赖，可离线运行） */
const App = {
  meta: null,
  state: { ivSid: null, ivTotal: 0, ivIndex: 0, codeSnippets: [], codeCurrent: null },

  async api(path, options = {}) {
    const opts = Object.assign({ headers: { "Content-Type": "application/json" } }, options);
    if (opts.body && typeof opts.body !== "string") opts.body = JSON.stringify(opts.body);
    let res;
    try {
      res = await fetch(path, opts);
    } catch (e) {
      // 网络层失败：本地后端未启动 / 黑窗口被关闭 / 端口不通，给出可操作的中文提示
      const err = new Error("无法连接本地服务（127.0.0.1:5000）。请确认 run.bat 弹出的黑色命令行窗口仍在运行（不要关闭，可最小化）；若已关闭，请重新双击 run.bat，待浏览器自动打开后按 Ctrl+F5 强制刷新本页。");
      err.network = true;
      throw err;
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok && data.error) throw new Error(data.error);
    if (!res.ok) throw new Error(`服务返回错误（HTTP ${res.status}），请查看 run.bat 黑色窗口中的报错信息。`);
    return data;
  },

  /* 连接状态守护：后端窗口被关闭时在顶部给出明确横幅，恢复后自动隐藏 */
  startConnWatch() {
    if (this._connTimer) return;
    const bar = document.createElement("div");
    bar.id = "conn-banner";
    bar.style.cssText = "display:none;position:fixed;top:0;left:0;right:0;z-index:9999;" +
      "padding:10px 18px;background:#dc2626;color:#fff;font-size:14px;line-height:1.6;" +
      "box-shadow:0 2px 10px rgba(0,0,0,.25);font-family:inherit";
    document.body.appendChild(bar);
    let fails = 0;
    const check = async () => {
      try {
        const r = await fetch("/api/health", { cache: "no-store" });
        if (r.ok) {
          fails = 0;
          bar.style.display = "none";
        } else {
          fails += 1;
          if (fails >= 2) this._showConnBanner(bar, `服务异常（HTTP ${r.status}）`);
        }
      } catch (e) {
        fails += 1;
        if (fails >= 2) this._showConnBanner(bar, "无法连接本地服务");
      }
    };
    this._connTimer = setInterval(check, 4000);
    check();
  },

  _showConnBanner(bar, reason) {
    bar.style.display = "block";
    bar.innerHTML = "⚠️ " + reason + "：run.bat 的黑色窗口可能已被关闭，或服务尚未启动完成。" +
      "请重新双击 <b>run.bat</b> 并保持黑窗口打开（可最小化，不要点右上角 × 关闭），" +
      "然后按 <b>Ctrl + F5</b> 强制刷新本页。";
  },

  async init() {
    await this.loadMeta();
    this.bindTabs();
    this.bindHome();
    this.bindQA();
    this.bindInterview();
    this.bindScore();
    this.bindBank();
    this.bindWrong();
    this.bindReport();
    this.bindCode();
    await this.loadHealth();
    this.startConnWatch();
    await this.loadHomeStats();
    const initial = (location.hash || "").replace("#", "");
    const valid = ["home", "qa", "interview", "score", "bank", "wrong", "report", "code"];
    this.goto(valid.includes(initial) ? initial : "home");
    window.addEventListener("hashchange", () => {
      const t = (location.hash || "").replace("#", "");
      if (valid.includes(t)) this.goto(t);
    });
    // 演示深链：?demo=qa|score|interview|bank 可自动填充并执行，便于截图/演示
    if (new URLSearchParams(location.search).get("demo")) {
      setTimeout(() => this.runDemo(), 400);
    }
  },

  async runDemo() {
    const params = new URLSearchParams(location.search);
    const demo = params.get("demo");
    try {
      if (demo === "qa") {
        this.goto("qa");
        document.getElementById("qa-input").value = "请说明 HashMap 的底层结构和 put 流程";
        document.getElementById("qa-send").click();
      } else if (demo === "score") {
        this.goto("score");
        const qs = await this.api("/api/questions?q=HashMap&top_k=1");
        const qid = qs.items && qs.items[0] && qs.items[0].id;
        const sel = document.getElementById("score-qid");
        if (qid && [...sel.options].some(o => o.value === qid)) {
          sel.value = qid;
          sel.dispatchEvent(new Event("change"));
        } else {
          document.getElementById("score-question").value = "请说明 HashMap 的底层结构和 put 流程";
        }
        document.getElementById("score-answer").value =
          "HashMap 基于数组+链表+红黑树。put 时先对 key 的 hash 做扰动，再用 (n-1)&hash 定位桶；" +
          "桶为空直接插入，否则先比较 hash 与 equals，key 相同则覆盖 value，不同则尾插链表；" +
          "链表长度达到 8 且数组长度不小于 64 时树化为红黑树；元素数超过 容量×负载因子 时扩容为 2 倍并重新哈希。" +
          "它线程不安全，并发场景应使用 ConcurrentHashMap。";
        document.getElementById("score-run").click();
      } else if (demo === "interview" || demo === "interview_done") {
        this.goto("interview");
        document.getElementById("iv-direction").value = "java";
        document.getElementById("iv-difficulty").value = "";
        // 单题演示：答完即停，题目/作答/反馈/总结同屏对应；多题总结演示：连答 3 题
        document.getElementById("iv-count").value = demo === "interview_done" ? "3" : "1";
        await this.startInterview();
        await new Promise(r => setTimeout(r, 250));
        // 用当前题目的参考答案作答，保证演示得分真实且较高
        let qid = (await this.api(`/api/interview/${this.state.ivSid}`)).session.question.id;
        const rounds = demo === "interview_done" ? 3 : 1;
        let last = null;
        for (let i = 0; i < rounds; i++) {
          const detail = await this.api(`/api/questions/${qid}`);
          document.getElementById("iv-answer").value = detail.item.answer;
          last = await this.submitAnswer();
          if (!last || last.finished) break;
          qid = last.next_question.id;
          await new Promise(r => setTimeout(r, 200));
        }
        if (demo === "interview_done" && last && last.finished) {
          // 仅保留总结面板，便于整屏截图
          document.getElementById("interview-room").style.display = "none";
          window.scrollTo({ top: 0 });
        }
      } else if (demo === "bank") {
        this.goto("bank");
        const q = params.get("q") || "HashMap";
        document.getElementById("bank-search").value = q;
        await this.loadBank();
        await new Promise(r => setTimeout(r, 400));
        const first = document.querySelector("#bank-list .bank-item .q-head");
        if (first) first.click();
      } else if (demo === "code") {
        this.goto("code");
        await this.loadCode();
        await new Promise(r => setTimeout(r, 200));
        await this.runCode();
      }
    } catch (e) {
      console.error("demo 执行失败：", e);
    }
  },

  async loadMeta() {
    this.meta = await this.api("/api/meta");
    const dirSel = document.getElementById("iv-direction");
    const bankCat = document.getElementById("bank-category");
    const scoreQid = document.getElementById("score-qid");
    const allOpt = '<option value="">综合（全方向）</option>';
    dirSel.innerHTML = allOpt + this.meta.categories.map(c => `<option value="${c.id}">${c.name}</option>`).join("");
    bankCat.innerHTML = '<option value="">全部方向</option>' + this.meta.categories.map(c => `<option value="${c.id}">${c.name}</option>`).join("");
    // 评分页题目下拉
    const qs = await this.api("/api/questions?top_k=200");
    scoreQid.innerHTML = '<option value="">— 手动输入题目 —</option>' +
      qs.items.map(q => `<option value="${q.id}">【${q.category_name}】${q.q}</option>`).join("");
    scoreQid.addEventListener("change", () => {
      const q = qs.items.find(x => x.id === scoreQid.value);
      if (q) document.getElementById("score-question").value = q.q;
    });
  },

  async loadHealth() {
    try {
      const h = await this.api("/api/health");
      const bc = document.getElementById("badge-classifier");
      const bs = document.getElementById("badge-scorer");
      bc.textContent = h.classifier_available ? "✓ TextCNN 分类模型已加载" : "✗ 分类模型未加载";
      bc.className = "badge " + (h.classifier_available ? "ok" : "err");
      bs.textContent = h.scorer_available ? "✓ 评分模型已加载" : "✗ 评分模型未加载";
      bs.className = "badge " + (h.scorer_available ? "ok" : "err");
      document.getElementById("stat-questions").textContent = h.question_count;
    } catch (e) { /* ignore */ }
  },

  async loadHomeStats() {
    try {
      const r = (await this.api("/api/report")).report;
      document.getElementById("stat-practice").textContent = r.total_practice;
      document.getElementById("stat-wrong").textContent = r.wrong_total;
      document.getElementById("stat-avg").textContent = r.total_practice ? r.overall_avg_score.toFixed(1) : "–";
    } catch (e) { /* ignore */ }
  },

  bindTabs() {
    document.getElementById("tabnav").addEventListener("click", e => {
      const btn = e.target.closest("button[data-tab]");
      if (btn) this.goto(btn.dataset.tab);
    });
  },

  goto(tab) {
    document.querySelectorAll(".tabnav button").forEach(b => b.classList.toggle("active", b.dataset.tab === tab));
    document.querySelectorAll(".view").forEach(v => v.classList.toggle("active", v.id === "view-" + tab));
    if (location.hash !== "#" + tab) history.replaceState(null, "", "#" + tab);
    if (tab === "report") this.loadReport();
    if (tab === "wrong") this.loadWrong();
    if (tab === "bank" && !this._bankLoaded) this.loadBank();
    if (tab === "code" && !this._codeLoaded) this.loadCode();
    if (tab === "home") this.loadHomeStats();
    window.scrollTo({ top: 0, behavior: "smooth" });
  },

  bindHome() { /* 卡片通过 onclick=App.goto 绑定 */ },

  /* ---------------- 智能问答 ---------------- */
  bindQA() {
    const input = document.getElementById("qa-input");
    const send = document.getElementById("qa-send");
    const doSend = async () => {
      const text = input.value.trim();
      if (!text) return;
      this.addQAMsg("user", text);
      input.value = "";
      send.disabled = true;
      try {
        const data = await this.api("/api/chat", { method: "POST", body: { message: text } });
        this.renderQAReply(data);
      } catch (e) {
        this.addQAMsg("agent", "出错了：" + e.message);
      } finally { send.disabled = false; }
    };
    send.addEventListener("click", doSend);
    input.addEventListener("keydown", e => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) doSend(); });
    document.querySelectorAll(".quick-tags .chip").forEach(c =>
      c.addEventListener("click", () => {
        input.value = c.dataset.q;
        input.focus();
        send.click();
      }));
    this.addQAMsg("agent", "你好！我是面试智能体。输入任意计算机岗位面试题，我会识别方向与题型、检索参考答案并给出讲解。试试下面的快捷问题。");
  },

  addQAMsg(role, text) {
    const box = document.getElementById("qa-messages");
    const div = document.createElement("div");
    div.className = "msg " + role;
    div.textContent = text;
    box.appendChild(div);
    box.scrollTop = box.scrollHeight;
    return div;
  },

  renderQAReply(data) {
    const box = document.getElementById("qa-messages");
    const div = document.createElement("div");
    div.className = "msg agent";
    let html = "";
    if (data.reply) html += `<div>${this.escape(data.reply).replace(/\n/g, "<br>")}</div>`;
    if (data.classification) {
      const c = data.classification;
      html += `<div class="msg-meta" style="margin-top:8px">
        <span class="tag">方向：${c.category_name || "未知"}</span>
        <span class="tag green">题型：${c.qtype_name || "—"}</span>
        <span class="tag amber">难度估算：${c.difficulty_name || "—"}</span>
        <span class="tag gray">来源：${c.source || "—"}</span>
      </div>`;
    }
    if (data.trace && data.trace.length) {
      html += `<div class="trace"><details><summary>查看智能体思考与执行轨迹（${data.trace.length} 步）</summary><ol>` +
        data.trace.map(t => `<li><b>${t.step}</b> · ${t.tool}：${this.escape(t.detail)}</li>`).join("") +
        `</ol></details></div>`;
    }
    if (data.sources && data.sources.length) {
      html += `<div class="sources"><b>检索来源：</b>` + data.sources.map(s =>
        `<div class="src">【${s.category_name}·${s.difficulty_name}】${this.escape(s.q)} <span class="tag gray">相似度 ${s.score}</span></div>`).join("") + `</div>`;
    }
    div.innerHTML = html;
    box.appendChild(div);
    box.scrollTop = box.scrollHeight;
  },

  /* ---------------- 模拟面试 ---------------- */
  bindInterview() {
    document.getElementById("iv-start").addEventListener("click", () => this.startInterview());
    document.getElementById("iv-submit").addEventListener("click", () => this.submitAnswer());
    document.getElementById("iv-end").addEventListener("click", () => this.endInterview());
  },

  async startInterview() {
    const direction = document.getElementById("iv-direction").value || null;
    const difficulty = document.getElementById("iv-difficulty").value || null;
    const count = parseInt(document.getElementById("iv-count").value, 10);
    const btn = document.getElementById("iv-start");
    btn.disabled = true; btn.textContent = "正在出题…";
    try {
      const data = await this.api("/api/interview/start", { method: "POST", body: { direction, difficulty: difficulty ? +difficulty : null, count } });
      if (!data.ok) { alert(data.error); return; }
      this.state.ivSid = data.sid;
      this.state.ivTotal = data.total;
      this.state.ivIndex = data.index;
      document.getElementById("interview-setup").style.display = "none";
      document.getElementById("interview-room").style.display = "block";
      document.getElementById("interview-summary").style.display = "none";
      const plan = document.getElementById("iv-plan");
      plan.style.display = "block";
      plan.innerHTML = `<h4>面试规划 · 子目标拆解</h4><ol>` + data.plan.map(p => `<li><b>${p.step}</b>：${p.detail}</li>`).join("") + `</ol>`;
      this.renderQuestion(data.question, data.index, data.total);
      document.getElementById("iv-feedback").innerHTML = "";
      document.getElementById("iv-answer").value = "";
    } catch (e) { alert("启动失败：" + e.message); }
    finally { btn.disabled = false; btn.textContent = "开始面试"; }
  },

  renderQuestion(q, index, total) {
    this.state.ivIndex = index; this.state.ivTotal = total;
    document.getElementById("iv-progress-fill").style.width = `${(index / total) * 100}%`;
    document.getElementById("iv-progress-text").textContent = `第 ${index + 1} / ${total} 题`;
    const dmap = { "基础": 1, "进阶": 2, "困难": 3 };
    const d = dmap[q.difficulty_name] || q.difficulty || 1;
    document.getElementById("iv-q-meta").innerHTML =
      `<span class="tag">${q.category_name}</span><span class="tag diff-${d}">${q.difficulty_name}</span>`;
    document.getElementById("iv-q-text").textContent = q.q;
    document.getElementById("iv-q-tags").innerHTML = (q.tags || []).map(t => `<span class="tag gray">${t}</span>`).join("");
  },

  async submitAnswer() {
    const answer = document.getElementById("iv-answer").value.trim();
    if (!answer) { alert("请先输入你的作答"); return; }
    const btn = document.getElementById("iv-submit");
    btn.disabled = true; btn.textContent = "AI 评分中…";
    try {
      const data = await this.api(`/api/interview/${this.state.ivSid}/answer`, { method: "POST", body: { answer } });
      if (!data.ok) { alert(data.error); return; }
      this.renderFeedback(data.score, data.reflection);
      if (data.finished) {
        document.getElementById("iv-submit").style.display = "none";
        document.getElementById("iv-answer").disabled = true;
        document.getElementById("iv-progress-fill").style.width = "100%";
        document.getElementById("iv-progress-text").textContent = `第 ${data.total} / ${data.total} 题`;
        this.renderSummary(data.summary);
      } else {
        this.renderQuestion(data.next_question, data.index + 1, data.total);
        document.getElementById("iv-answer").value = "";
      }
      return data;
    } catch (e) { alert("提交失败：" + e.message); return null; }
    finally { btn.disabled = false; btn.textContent = "提交作答并评分"; }
  },

  renderFeedback(score, reflection) {
    const s = score;
    const color = this.scoreColor(s.score);
    const covPct = Math.round(s.coverage.coverage_ratio * 100);
    const points = [
      ...s.coverage.covered.map(p => `<div class="pt ok">✓ ${this.escape(p.point)}</div>`),
      ...s.coverage.missing.map(p => `<div class="pt miss">✗ 遗漏：${this.escape(p.point)}</div>`),
    ].join("");
    document.getElementById("iv-feedback").innerHTML = `
      <div class="feedback">
        <div class="score-head">
          <div class="score-ring" style="background:${color}">
            <span class="num">${s.score.toFixed(1)}</span><span class="lbl">${s.level}</span>
          </div>
          <div class="score-info">
            <h4>AI 评分反馈</h4>
            <p>深度学习模型分 <b>${s.model_score.toFixed(2)}</b> ｜ 要点覆盖率 <b>${covPct}%</b>（覆盖分 ${s.coverage_score.toFixed(1)}）</p>
            <div class="coverage-bar"><div style="width:${covPct}%"></div></div>
            <p>${this.escape(s.advice)}</p>
          </div>
        </div>
        <div class="point-list">${points || "<p class='empty'>暂无要点分析</p>"}</div>
        <div class="reflection"><b>复盘建议</b>　${this.escape(reflection)}</div>
      </div>`;
    document.getElementById("iv-feedback").scrollIntoView({ behavior: "smooth", block: "nearest" });
  },

  async endInterview() {
    if (!this.state.ivSid) return;
    const data = await this.api(`/api/interview/${this.state.ivSid}/end`, { method: "POST" });
    if (data.ok) this.renderSummary(data.summary);
  },

  renderSummary(sum) {
    if (!sum || !sum.total) { alert("本场还没有作答记录"); return; }
    const box = document.getElementById("interview-summary");
    box.style.display = "block";
    const color = this.scoreColor(sum.avg_score);
    box.innerHTML = `
      <h3>本场面试总结报告</h3>
      <div class="summary-grid">
        <div class="stat-card"><div class="stat-num">${sum.total}</div><div class="stat-label">作答题目</div></div>
        <div class="stat-card"><div class="stat-num" style="color:${color}">${sum.avg_score.toFixed(2)}</div><div class="stat-label">平均得分</div></div>
        <div class="stat-card"><div class="stat-num">${Math.round(sum.avg_coverage * 100)}%</div><div class="stat-label">平均要点覆盖率</div></div>
        <div class="stat-card"><div class="stat-num" style="color:${color}">${sum.level}</div><div class="stat-label">综合评价</div></div>
      </div>
      <p style="color:var(--ink-2)">${this.escape(sum.suggestion)}</p>
      ${sum.weak_questions && sum.weak_questions.length ? `<div class="weak-list"><h4 style="margin:12px 0 6px">需要复习的题目：</h4>` +
        sum.weak_questions.map(w => `<div class="src">【${w.score.toFixed(1)} 分】${this.escape(w.q)}</div>`).join("") + `</div>` : ""}
      <div class="btn-row">
        <button class="btn btn-primary" onclick="App.restartInterview()">再来一场</button>
        <button class="btn btn-ghost" onclick="App.goto('report')">查看完整学习报告</button>
      </div>`;
    box.scrollIntoView({ behavior: "smooth" });
  },

  restartInterview() {
    document.getElementById("interview-summary").style.display = "none";
    document.getElementById("interview-room").style.display = "none";
    document.getElementById("interview-setup").style.display = "block";
    document.getElementById("iv-submit").style.display = "";
    document.getElementById("iv-answer").disabled = false;
    this.state.ivSid = null;
  },

  /* ---------------- 智能评分 ---------------- */
  bindScore() {
    document.getElementById("score-run").addEventListener("click", () => this.runScore());
  },

  async runScore() {
    const question = document.getElementById("score-question").value.trim();
    const answer = document.getElementById("score-answer").value.trim();
    const qid = document.getElementById("score-qid").value || null;
    if (!question && !qid) { alert("请输入或选择题目"); return; }
    if (!answer) { alert("请输入作答内容"); return; }
    const btn = document.getElementById("score-run");
    btn.disabled = true; btn.textContent = "评分中…";
    try {
      const data = await this.api("/api/score", { method: "POST", body: { question, answer, qid } });
      this.renderScoreResult(data);
    } catch (e) { alert("评分失败：" + e.message); }
    finally { btn.disabled = false; btn.textContent = "开始评分"; }
  },

  renderScoreResult(data) {
    const s = data.score;
    const c = data.classification;
    const color = this.scoreColor(s.score);
    const covPct = Math.round(s.coverage.coverage_ratio * 100);
    const points = [
      ...s.coverage.covered.map(p => `<div class="pt ok">✓ ${this.escape(p.point)}</div>`),
      ...s.coverage.missing.map(p => `<div class="pt miss">✗ 遗漏：${this.escape(p.point)}</div>`),
    ].join("");
    document.getElementById("score-result").innerHTML = `
      <div class="score-detail">
        <div class="score-gauge">
          <div class="big" style="color:${color}">${s.score.toFixed(1)}</div>
          <span class="level" style="background:${color}1a;color:${color}">${s.level}</span>
          <div class="score-meta">
            <div>模型评分：<b>${s.model_score.toFixed(2)}</b> / 5</div>
            <div>要点覆盖：<b>${covPct}%</b>（${s.coverage_score.toFixed(1)} 分）</div>
            <div style="margin-top:6px">方向：${c.category_name || "—"}</div>
            <div>题型：${c.qtype_name || "—"}</div>
          </div>
        </div>
        <div>
          <p style="color:var(--ink-2)">${this.escape(s.advice)}</p>
          <div class="coverage-bar"><div style="width:${covPct}%"></div></div>
          <div class="point-list">${points || "<p class='empty'>该题未提供评分要点</p>"}</div>
          ${data.reference_answer ? `<div class="ref-answer"><b>参考答案</b><br>${this.escape(data.reference_answer)}</div>` : ""}
        </div>
      </div>`;
  },

  /* ---------------- 题库 ---------------- */
  bindBank() {
    document.getElementById("bank-search-btn").addEventListener("click", () => this.loadBank());
    document.getElementById("bank-search").addEventListener("keydown", e => { if (e.key === "Enter") this.loadBank(); });
    document.getElementById("bank-category").addEventListener("change", () => this.loadBank());
    document.getElementById("bank-difficulty").addEventListener("change", () => this.loadBank());
  },

  async loadBank() {
    this._bankLoaded = true;
    const category = document.getElementById("bank-category").value;
    const difficulty = document.getElementById("bank-difficulty").value;
    const q = document.getElementById("bank-search").value.trim();
    const params = new URLSearchParams();
    if (category) params.set("category", category);
    if (difficulty) params.set("difficulty", difficulty);
    if (q) params.set("q", q);
    params.set("top_k", "50");
    const list = document.getElementById("bank-list");
    const countEl = document.getElementById("bank-count");
    list.innerHTML = `<div class="empty">检索中…</div>`;
    try {
      const data = await this.api("/api/questions?" + params.toString());
      const items = data.items || [];
      countEl.textContent = `共 ${items.length} 题`;
      if (!items.length) {
        list.innerHTML = `<div class="empty">没有符合条件的题目，可换个关键词（如 HashMap、TCP、索引）或清空筛选条件。</div>`;
        return;
      }
      // 缓存当前列表与已展开详情，供点击展开时复用
      this._bankItems = items;
      this._bankDetail = {};
      list.innerHTML = items.map((it, i) => {
        const d = it.difficulty || 1;
        return `
        <div class="bank-item" id="bank-${i}">
          <div class="q-head" onclick="App.toggleBank(${i})">
            <span class="q-idx">${String(i + 1).padStart(2, "0")}</span>
            <span class="q-text">${this.escape(it.q)}</span>
            <span class="q-meta-tags">
              <span class="tag gray">${this.escape(it.category_name)}</span>
              <span class="tag diff-${d}">${this.escape(it.difficulty_name)}</span>
            </span>
            <span class="q-caret" aria-hidden="true">⌄</span>
          </div>
          <div class="q-body" id="bank-body-${i}">
            <div class="empty">点击展开查看评分要点与参考答案…</div>
          </div>
        </div>`;
      }).join("");
    } catch (e) {
      countEl.textContent = "检索失败";
      list.innerHTML = `<div class="empty" style="color:#dc2626;line-height:1.8">题库检索失败：${this.escape(e.message)}<br/>请确认 run.bat 黑色窗口仍在运行，然后点击“检索”重试。</div>`;
    }
  },

  async toggleBank(i) {
    const item = document.getElementById(`bank-${i}`);
    if (!item) return;
    const willOpen = !item.classList.contains("open");
    item.classList.toggle("open");
    if (!willOpen) return;
    const body = document.getElementById(`bank-body-${i}`);
    if (this._bankDetail && this._bankDetail[i]) {
      body.innerHTML = this._bankDetail[i];
      return;
    }
    const it = (this._bankItems || [])[i];
    if (!it) return;
    // 关键词检索（search 模式）后端已返回 points/answer，直接渲染，无需再请求
    if (it.points && it.answer) {
      const html = this._bankDetailHtml(it);
      this._bankDetail[i] = html;
      body.innerHTML = html;
      return;
    }
    // 列表模式：点击展开时才请求该题详情（避免一次性并发上百个请求）
    body.innerHTML = `<div class="empty" style="padding:10px 0">加载中…</div>`;
    try {
      const d = await this.api(`/api/questions/${it.id}`);
      const html = this._bankDetailHtml(d.item);
      this._bankDetail[i] = html;
      body.innerHTML = html;
    } catch (e) {
      body.innerHTML = `<div class="empty" style="color:#dc2626;padding:10px 0">详情加载失败：${this.escape(e.message)}</div>`;
    }
  },

  _bankDetailHtml(q) {
    return `<ul class="q-points">${(q.points || []).map(p => `<li>${this.escape(p)}</li>`).join("")}</ul>
            <div class="q-answer"><b>参考答案：</b>${this.escape(q.answer)}</div>`;
  },

  /* ---------------- 错题本 ---------------- */
  bindWrong() {
    document.getElementById("wrong-refresh").addEventListener("click", () => this.loadWrong());
    document.getElementById("wrong-show-mastered").addEventListener("change", () => this.loadWrong());
  },

  async loadWrong() {
    const include = document.getElementById("wrong-show-mastered").checked ? "1" : "0";
    const data = await this.api("/api/wrongbook?include_mastered=" + include);
    const items = data.items || [];
    const box = document.getElementById("wrong-list");
    if (!items.length) { box.innerHTML = `<div class="empty">暂无错题。去模拟面试或智能评分练习吧～</div>`; return; }
    box.innerHTML = items.map(w => `
      <div class="wrong-item ${w.mastered ? "mastered" : ""}">
        <div class="w-main">
          <div class="w-meta"><span class="tag">${w.category_name}</span> 错 ${w.wrong_count} 次 ${w.mastered ? '<span class="tag green">已掌握</span>' : ""}</div>
          <div class="w-q">${this.escape(w.question)}</div>
        </div>
        ${w.mastered ? "" : `<button class="btn btn-ghost" onclick="App.masterWrong('${w.qid}')">标记掌握</button>`}
      </div>`).join("");
  },

  async masterWrong(qid) {
    await this.api(`/api/wrongbook/${qid}/master`, { method: "POST" });
    this.loadWrong();
    this.loadHomeStats();
  },

  /* ---------------- 学习报告 ---------------- */
  bindReport() { /* 进入时加载 */ },

  async loadReport() {
    const data = await this.api("/api/report");
    const r = data.report;
    document.getElementById("report-cards").innerHTML = `
      <div class="stat-card"><div class="stat-num">${r.total_practice}</div><div class="stat-label">累计练习</div></div>
      <div class="stat-card"><div class="stat-num">${r.total_practice ? r.overall_avg_score.toFixed(2) : "–"}</div><div class="stat-label">平均得分</div></div>
      <div class="stat-card"><div class="stat-num">${r.wrong_total}</div><div class="stat-label">未掌握错题</div></div>
      <div class="stat-card"><div class="stat-num">${Object.values(r.by_category).filter(c => c.practice_count > 0).length}/8</div><div class="stat-label">已练习方向</div></div>`;
    this.renderRadar(r.by_category);
    this.renderBars(r.by_category);
    const recent = r.recent || [];
    document.getElementById("report-recent").innerHTML = recent.length ? `
      <table class="recent-table"><thead><tr><th>时间</th><th>方向</th><th>题目</th><th>得分</th><th>覆盖率</th></tr></thead><tbody>
      ${recent.map(p => `<tr>
        <td>${new Date(p.ts * 1000).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" })}</td>
        <td>${this.meta.categories.find(c => c.id === p.category)?.name || p.category}</td>
        <td style="max-width:320px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${this.escape(p.question)}</td>
        <td><span class="score-pill" style="color:${this.scoreColor(p.score)};background:${this.scoreColor(p.score)}14">${p.score.toFixed(1)}</span></td>
        <td>${Math.round(p.coverage * 100)}%</td>
      </tr>`).join("")}</tbody></table>` : `<div class="empty">还没有练习记录，先去模拟面试吧～</div>`;
  },

  renderRadar(byCat) {
    const SHORT = { java: "Java", frontend: "前端", algorithm: "算法", os: "操作系统",
      network: "网络", database: "数据库", ml: "机器学习", se: "软工" };
    const cats = this.meta.categories;
    const cx = 180, cy = 170, R = 108;
    const n = cats.length;
    const pt = (i, r) => {
      const ang = -Math.PI / 2 + (i * 2 * Math.PI) / n;
      return [cx + r * Math.cos(ang), cy + r * Math.sin(ang)];
    };
    let grid = "";
    [0.25, 0.5, 0.75, 1].forEach(k => {
      const pts = cats.map((_, i) => pt(i, R * k).join(",")).join(" ");
      grid += `<polygon points="${pts}" fill="none" stroke="#e9e9e9" stroke-width="1"/>`;
    });
    cats.forEach((c, i) => {
      const [x, y] = pt(i, R);
      grid += `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="#e9e9e9"/>`;
      const [lx, ly] = pt(i, R + 24);
      grid += `<text x="${lx}" y="${ly}" text-anchor="middle" dominant-baseline="middle" font-size="11" fill="#666">${SHORT[c.id] || c.name}</text>`;
    });
    const dataPts = cats.map((c, i) => pt(i, R * (byCat[c.id]?.mastery || 0) / 100).join(",")).join(" ");
    const dots = cats.map((c, i) => {
      const [x, y] = pt(i, R * (byCat[c.id]?.mastery || 0) / 100);
      return `<circle cx="${x}" cy="${y}" r="3.5" fill="#f97316"/>`;
    }).join("");
    document.getElementById("report-radar").innerHTML =
      `<svg width="360" height="340" viewBox="0 0 360 340">${grid}
        <polygon points="${dataPts}" fill="rgba(249,115,22,.16)" stroke="#f97316" stroke-width="2"/>${dots}</svg>`;
  },

  renderBars(byCat) {
    const rows = this.meta.categories.map(c => {
      const s = byCat[c.id] || {};
      const avg = s.avg_score || 0;
      const count = s.practice_count || 0;
      const pct = count ? (avg / 5) * 100 : 0;
      return `<div class="bar-row">
        <div>${c.name}</div>
        <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
        <div class="bar-val">${count ? avg.toFixed(1) + " 分 · " + count + " 次" : "未练习"}</div>
      </div>`;
    }).join("");
    document.getElementById("report-bars").innerHTML = rows;
  },

  /* ---------------- 代码库 ---------------- */
  bindCode() {
    document.getElementById("code-run").addEventListener("click", () => this.runCode());
  },

  async loadCode() {
    this._codeLoaded = true;
    const data = await this.api("/api/code/list");
    this.state.codeSnippets = data.items || [];
    const topics = await this.api("/api/code/topics");
    const box = document.getElementById("code-topics");
    box.innerHTML = Object.entries(topics.topics).map(([topic, snips]) => `
      <div class="code-topic">
        <div class="t-title">${topic}</div>
        ${snips.map(s => `<button data-id="${s.id}">${s.title}</button>`).join("")}
      </div>`).join("");
    box.querySelectorAll("button").forEach(b => b.addEventListener("click", () => this.selectSnippet(b.dataset.id)));
    if (this.state.codeSnippets.length) this.selectSnippet(this.state.codeSnippets[0].id);
  },

  selectSnippet(id) {
    const s = this.state.codeSnippets.find(x => x.id === id);
    if (!s) return;
    this.state.codeCurrent = s;
    document.getElementById("code-editor").textContent = s.code;
    document.getElementById("code-output").textContent = "点击“运行代码”查看输出…";
    document.querySelectorAll("#code-topics button").forEach(b => b.classList.toggle("active", b.dataset.id === id));
    document.getElementById("code-tabs").innerHTML =
      `<span class="tag">${s.topic}</span><span class="tag gray">${s.title}</span>`;
  },

  async runCode() {
    if (!this.state.codeCurrent) return;
    const out = document.getElementById("code-output");
    out.textContent = "运行中…";
    const data = await this.api("/api/code/run", { method: "POST", body: { code: this.state.codeCurrent.code } });
    const r = data.result;
    out.textContent = (r.ok ? "✓ 运行成功\n" : "✗ 运行失败\n") +
      (r.stdout ? r.stdout : "") + (r.stderr ? "\n[stderr]\n" + r.stderr : "");
  },

  // 与后端五级评分口径一致的配色：>=4.5 优秀 / >=3.5 良好 / >=2.5 一般 / >=1.5 待加强 / 其余薄弱
  scoreColor(v) {
    v = Number(v) || 0;
    if (v >= 4.5) return "#16a34a";
    if (v >= 3.5) return "#ea580c";
    if (v >= 2.5) return "#d97706";
    if (v >= 1.5) return "#dc2626";
    return "#991b1b";
  },

  escape(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, m =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
  }
};

document.addEventListener("DOMContentLoaded", () => App.init());

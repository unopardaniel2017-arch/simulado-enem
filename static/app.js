const state = {
  meta: null,
  numVersions: 1,
  currentSim: null,
  currentQuiz: null,
  currentVersionIndex: null,
  currentSimId: null,
};

const $ = (sel) => document.querySelector(sel);
const views = {
  config: $("#view-config"),
  result: $("#view-result"),
  quiz: $("#view-quiz"),
};

const VERSION_COLORS = {
  Amarela: "#F2C94C",
  Azul: "#2F80ED",
  Rosa: "#EB5288",
  Cinza: "#8C93A0",
  Verde: "#27AE60",
  Laranja: "#F2994A",
  Roxa: "#9B51E0",
  Branca: "#C4C4C4",
};

const AREA_COLORS = {
  linguagens: "#D6336C",
  matematica: "#2B6CB0",
  "ciencias-humanas": "#DD8B1E",
  "ciencias-natureza": "#2F9E67",
};

const AREA_SHORT = {
  linguagens: "Linguagens",
  matematica: "Matemática",
  "ciencias-humanas": "Humanas",
  "ciencias-natureza": "Natureza",
};

function swatchColor(name) {
  return VERSION_COLORS[name] || "#173b40";
}

function showView(name) {
  Object.values(views).forEach((v) => v.classList.add("hidden"));
  views[name].classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

// ---------------------------------------------------------------------
// Meta / config screen
// ---------------------------------------------------------------------

async function loadMeta() {
  const res = await fetch("/api/meta");
  const meta = await res.json();
  state.meta = meta;

  const yearMin = $("#yearMin");
  const yearMax = $("#yearMax");
  meta.years.forEach((y) => {
    yearMin.innerHTML += `<option value="${y}">${y}</option>`;
    yearMax.innerHTML += `<option value="${y}">${y}</option>`;
  });
  yearMin.value = meta.years[0];
  yearMax.value = meta.years[meta.years.length - 1];

  const list = $("#disciplineList");
  list.innerHTML = "";
  meta.disciplines.forEach((d) => {
    const div = document.createElement("div");
    div.className = "discipline-item";
    div.style.setProperty("--area-color", AREA_COLORS[d.value] || "#14213D");
    div.innerHTML = `
      <div>
        <div class="name">${d.label}</div>
        <div class="avail">${d.available} disponíveis</div>
      </div>
      <div class="qty-stepper">
        <button type="button" data-dir="-1" aria-label="Diminuir">−</button>
        <input type="number" min="0" max="${d.available}" value="0" readonly data-discipline="${d.value}" />
        <button type="button" data-dir="1" aria-label="Aumentar">+</button>
      </div>
    `;
    const input = div.querySelector("input");
    div.querySelectorAll(".qty-stepper button").forEach((btn) => {
      btn.addEventListener("click", () => {
        const dir = parseInt(btn.dataset.dir, 10);
        const next = Math.max(0, Math.min(d.available, (parseInt(input.value, 10) || 0) + dir));
        input.value = next;
      });
    });
    list.appendChild(div);
  });

  renderVersionSwatches();
}

function renderVersionSwatches() {
  const names = Object.keys(VERSION_COLORS).slice(0, state.numVersions);
  const container = $("#versionSwatches");
  container.innerHTML = names
    .map(
      (name) => `
      <span class="version-swatch">
        <span class="dot" style="background:${swatchColor(name)}"></span>
        ${name}
      </span>`
    )
    .join("");
}

$("#vDecrease").addEventListener("click", () => {
  state.numVersions = Math.max(1, state.numVersions - 1);
  renderVersionSwatches();
});
$("#vIncrease").addEventListener("click", () => {
  state.numVersions = Math.min(8, state.numVersions + 1);
  renderVersionSwatches();
});

// ---------------------------------------------------------------------
// Generate
// ---------------------------------------------------------------------

async function generateSimulado() {
  const counts = {};
  document.querySelectorAll("#disciplineList input").forEach((inp) => {
    const n = parseInt(inp.value || "0", 10);
    if (n > 0) counts[inp.dataset.discipline] = n;
  });

  const body = {
    title: $("#titleInput").value || "Simulado ENEM",
    year_min: parseInt($("#yearMin").value, 10),
    year_max: parseInt($("#yearMax").value, 10),
    language: $("#languageSelect").value,
    num_versions: state.numVersions,
    shuffle_alternatives: $("#shuffleAlts").checked,
    counts,
  };

  $("#genWarnings").textContent = "";

  if (Object.keys(counts).length === 0) {
    $("#genWarnings").textContent = "Escolha ao menos uma questão em alguma área.";
    return;
  }

  const res = await fetch("/api/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();

  if (!res.ok) {
    $("#genWarnings").textContent = data.error || "Erro ao gerar simulado.";
    return;
  }

  state.currentSim = data;
  renderResult(data);
  showView("result");
}

function renderResult(data) {
  $("#resultTitle").textContent = data.title;
  $("#resultSummary").textContent =
    `${data.num_questions} questões · ${data.versions.length} versão(ões)`;

  $("#genWarnings").textContent = (data.warnings || []).join(" ");

  const list = $("#versionsList");
  list.innerHTML = "";
  data.versions.forEach((v) => {
    const div = document.createElement("div");
    div.className = "version-card";
    div.innerHTML = `
      <div class="version-label">
        <span class="dot" style="background:${swatchColor(v.color)}"></span>
        Versão ${v.color}
      </div>
      <div class="version-actions">
        <button class="primary" data-action="online" data-v="${v.index}">Responder online</button>
        <a href="/api/simulados/${data.id}/versions/${v.index}/pdf?mode=caderno" target="_blank">Caderno · PDF</a>
        <a href="/api/simulados/${data.id}/versions/${v.index}/docx?mode=caderno" target="_blank">Caderno · Word</a>
        <a href="/api/simulados/${data.id}/versions/${v.index}/pdf?mode=gabarito" target="_blank">Gabarito · PDF</a>
        <a href="/api/simulados/${data.id}/versions/${v.index}/docx?mode=gabarito" target="_blank">Gabarito · Word</a>
      </div>
    `;
    list.appendChild(div);
  });

  list.querySelectorAll('button[data-action="online"]').forEach((btn) => {
    btn.addEventListener("click", () => openQuiz(data.id, parseInt(btn.dataset.v, 10)));
  });
}

// ---------------------------------------------------------------------
// Quiz (student mode)
// ---------------------------------------------------------------------

async function openQuiz(simId, versionIndex) {
  const res = await fetch(`/api/simulados/${simId}/versions/${versionIndex}`);
  const data = await res.json();
  state.currentQuiz = data;
  state.currentVersionIndex = versionIndex;
  state.currentSimId = simId;
  renderQuiz(data);
  showView("quiz");
}

function renderQuiz(data) {
  $("#quizTitle").textContent = data.title;
  $("#quizColor").textContent = `Versão ${data.color}`;
  $("#quizColor").style.background = swatchColor(data.color);
  $("#quizScore").classList.add("hidden");
  $("#quizScore").innerHTML = "";

  const container = $("#quizQuestions");
  container.innerHTML = "";

  data.questions.forEach((q, i) => {
    const block = document.createElement("div");
    block.className = "q-block";
    block.dataset.index = i;
    block.dataset.discipline = q.discipline;
    block.style.setProperty("--area-color", AREA_COLORS[q.discipline] || "#14213D");

    let html = `<div class="q-num">Questão ${i + 1} <span class="q-year">(ENEM ${q.year} · ${AREA_SHORT[q.discipline] || ""})</span></div>`;

    (q.content || []).forEach((seg) => {
      if (seg.type === "text") {
        html += `<div class="q-context">${mdToHtml(seg.value)}</div>`;
      } else if (seg.type === "image") {
        html += `<img src="/${seg.path}" alt="Imagem da questão" />`;
      }
    });

    (q.images || []).forEach((img) => {
      html += `<img src="/${img}" alt="Imagem da questão" />`;
    });

    if (q.alternatives_introduction) {
      html += `<div class="q-context">${mdToHtml(q.alternatives_introduction)}</div>`;
    }

    q.alternatives.forEach((alt) => {
      html += `
        <label class="q-alt" data-letter="${alt.letter}">
          <input type="radio" name="q${i}" value="${alt.letter}" />
          <span class="letter-badge">${alt.letter}</span>
          <span class="alt-text">${mdToHtml(alt.text || "")}</span>
        </label>
      `;
    });

    block.innerHTML = html;
    container.appendChild(block);

    q.alternatives.forEach((alt) => {
      if (alt.image) {
        const altText = block.querySelector(`.q-alt[data-letter="${alt.letter}"] .alt-text`);
        const img = document.createElement("img");
        img.src = "/" + alt.image;
        img.style.maxWidth = "220px";
        img.style.display = "block";
        img.style.marginTop = "6px";
        altText.appendChild(img);
      }
    });
  });

  container.querySelectorAll('input[type="radio"]').forEach((el) => {
    el.addEventListener("change", updateProgress);
  });
  updateProgress();
}

function updateProgress() {
  const total = document.querySelectorAll(".q-block").length;
  const answered = document.querySelectorAll(".q-block input[type=radio]:checked").length;
  const pct = total ? Math.round((answered / total) * 100) : 0;
  $("#progressFill").style.width = pct + "%";
  $("#progressLabel").textContent = `${answered} de ${total} respondidas`;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str || "";
  return div.innerHTML;
}

// Convert **bold** / _italic_ markdown (present in some source citations)
// into real <strong>/<em> tags, escaping everything else first.
function mdToHtml(str) {
  let escaped = escapeHtml(str);
  escaped = escaped.replace(/\*\*(.+?)\*\*/gs, "<strong>$1</strong>");
  escaped = escaped.replace(/(?<!_)_([^_]+)_(?!_)/gs, "<em>$1</em>");
  return escaped;
}

// ---------------------------------------------------------------------
// Submit + score
// ---------------------------------------------------------------------

async function submitQuiz() {
  const answers = {};
  document.querySelectorAll(".q-block").forEach((block) => {
    const i = block.dataset.index;
    const checked = block.querySelector(`input[name="q${i}"]:checked`);
    if (checked) answers[i] = checked.value;
  });

  const res = await fetch(
    `/api/simulados/${state.currentSimId}/versions/${state.currentVersionIndex}/submit`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    }
  );
  const data = await res.json();

  const byArea = {};
  data.results.forEach((r) => {
    const block = document.querySelector(`.q-block[data-index="${r.index}"]`);
    if (block) {
      block.querySelectorAll(".q-alt").forEach((el) => {
        el.classList.remove("correct", "wrong");
        if (el.dataset.letter === r.correct) el.classList.add("correct");
        else if (el.dataset.letter === r.given && !r.is_correct) el.classList.add("wrong");
      });
    }
    const area = r.discipline;
    byArea[area] = byArea[area] || { correct: 0, total: 0 };
    byArea[area].total += 1;
    if (r.is_correct) byArea[area].correct += 1;
  });

  renderScore(data.score, data.total, byArea);
}

function renderScore(score, total, byArea) {
  const pct = total ? Math.round((score / total) * 100) : 0;
  const r = 40;
  const circumference = 2 * Math.PI * r;
  const offset = circumference * (1 - pct / 100);

  const gaugeSvg = `
    <svg width="96" height="96" viewBox="0 0 96 96">
      <circle cx="48" cy="48" r="${r}" fill="none" stroke="rgba(255,255,255,0.15)" stroke-width="8" />
      <circle cx="48" cy="48" r="${r}" fill="none" stroke="#F2C94C" stroke-width="8"
        stroke-dasharray="${circumference}" stroke-dashoffset="${offset}"
        stroke-linecap="round" transform="rotate(-90 48 48)" />
      <text x="48" y="54" text-anchor="middle" class="pct" fill="white">${pct}%</text>
    </svg>
  `;

  const breakdown = Object.entries(byArea)
    .map(([area, v]) => {
      const areaPct = v.total ? Math.round((v.correct / v.total) * 100) : 0;
      return `
        <div class="score-row">
          <span>${AREA_SHORT[area] || area}</span>
          <span class="bar-bg"><span class="bar-fill" style="width:${areaPct}%;background:${AREA_COLORS[area] || "#fff"}"></span></span>
          <span class="value">${v.correct}/${v.total}</span>
        </div>
      `;
    })
    .join("");

  const scoreBox = $("#quizScore");
  scoreBox.classList.remove("hidden");
  scoreBox.innerHTML = `
    <div class="score-top">
      <div class="score-gauge">${gaugeSvg}</div>
      <div>
        <div class="score-headline">Você acertou ${score} de ${total} questões</div>
        <div class="score-sub">Confira o desempenho por área abaixo.</div>
      </div>
    </div>
    <div class="score-breakdown">${breakdown}</div>
  `;
  scoreBox.scrollIntoView({ behavior: "smooth" });
}

// ---------------------------------------------------------------------
// Events
// ---------------------------------------------------------------------

$("#generateBtn").addEventListener("click", generateSimulado);
$("#backToConfig").addEventListener("click", () => showView("config"));
$("#backToResult").addEventListener("click", () => {
  renderResult(state.currentSim);
  showView("result");
});
$("#submitQuiz").addEventListener("click", submitQuiz);

loadMeta();

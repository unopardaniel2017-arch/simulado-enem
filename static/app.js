document.addEventListener("DOMContentLoaded", async () => {
  const yearMin = document.getElementById("yearMin");
  const yearMax = document.getElementById("yearMax");
  const languageSelect = document.getElementById("languageSelect");
  const titleInput = document.getElementById("titleInput");
  const disciplineList = document.getElementById("disciplineList");
  const vDecrease = document.getElementById("vDecrease");
  const vIncrease = document.getElementById("vIncrease");
  const versionSwatches = document.getElementById("versionSwatches");
  const shuffleAlts = document.getElementById("shuffleAlts");
  const generateBtn = document.getElementById("generateBtn");
  const genWarnings = document.getElementById("genWarnings");

  const viewConfig = document.getElementById("view-config");
  const viewResult = document.getElementById("view-result");
  const viewQuiz = document.getElementById("view-quiz");

  const resultTitle = document.getElementById("resultTitle");
  const resultSummary = document.getElementById("resultSummary");
  const versionsList = document.getElementById("versionsList");
  const backToConfig = document.getElementById("backToConfig");

  const quizTitle = document.getElementById("quizTitle");
  const quizColor = document.getElementById("quizColor");
  const progressFill = document.getElementById("progressFill");
  const progressLabel = document.getElementById("progressLabel");
  const backToResult = document.getElementById("backToResult");
  const quizQuestions = document.getElementById("quizQuestions");
  const submitQuiz = document.getElementById("submitQuiz");
  const quizScore = document.getElementById("quizScore");

  let metaData = null;
  let numVersions = 1;
  const maxVersions = 8;
  let currentSimId = null;
  let currentVersionIdx = null;

  // Função para alternar entre as telas e salvar no localStorage
  function showView(viewId, saveState = true) {
    viewConfig.classList.add("hidden");
    viewResult.classList.add("hidden");
    viewQuiz.classList.add("hidden");

    if (viewId === "config") viewConfig.classList.remove("hidden");
    else if (viewId === "result") viewResult.classList.remove("hidden");
    else if (viewId === "quiz") viewQuiz.classList.remove("hidden");

    if (saveState) {
      localStorage.setItem("enem_current_view", viewId);
      localStorage.setItem("enem_sim_id", currentSimId || "");
      localStorage.setItem("enem_version_idx", currentVersionIdx !== null ? currentVersionIdx : "");
    }
  }

  // Carrega metadados iniciais
  try {
    const res = await fetch("/api/meta");
    metaData = await res.json();

    metaData.years.forEach(y => {
      yearMin.add(new Option(y, y));
      yearMax.add(new Option(y, y));
    });
    if (metaData.years.length > 0) {
      yearMin.value = metaData.years[0];
      yearMax.value = metaData.years[metaData.years.length - 1];
    }

    metaData.disciplines.forEach(d => {
      const div = document.createElement("div");
      div.className = "discipline-item";
      div.innerHTML = `
        <div class="discipline-info">
          <strong>${d.label}</strong>
          <span>${d.available} disponíveis</span>
        </div>
        <div class="discipline-stepper">
          <button type="button" data-disc="${d.value}" data-action="dec">−</button>
          <input type="number" id="disc_${d.value}" value="0" min="0" max="${d.available}" />
          <button type="button" data-disc="${d.value}" data-action="inc">+</button>
        </div>
      `;
      disciplineList.appendChild(div);
    });

    disciplineList.addEventListener("click", e => {
      if (e.target.tagName === "BUTTON") {
        const disc = e.target.getAttribute("data-disc");
        const action = e.target.getAttribute("data-action");
        const input = document.getElementById(`disc_${disc}`);
        let val = parseInt(input.value) || 0;
        if (action === "inc") val += 5;
        if (action === "dec") val = Math.max(0, val - 5);
        input.value = val;
      }
    });

  } catch (err) {
    console.error("Erro ao carregar meta:", err);
  }

  function renderSwatches() {
    versionSwatches.innerHTML = "";
    const colorNames = ["Amarela", "Azul", "Rosa", "Cinza", "Verde", "Laranja", "Roxa", "Branca"];
    for (let i = 0; i < numVersions; i++) {
      const span = document.createElement("span");
      span.className = "version-swatch";
      span.textContent = colorNames[i];
      versionSwatches.appendChild(span);
    }
  }
  renderSwatches();

  vDecrease.addEventListener("click", () => {
    if (numVersions > 1) {
      numVersions--;
      renderSwatches();
    }
  });

  vIncrease.addEventListener("click", () => {
    if (numVersions < maxVersions) {
      numVersions++;
      renderSwatches();
    }
  });

  generateBtn.addEventListener("click", async () => {
    genWarnings.textContent = "Gerando simulado...";
    const counts = {};
    if (metaData) {
      metaData.disciplines.forEach(d => {
        const input = document.getElementById(`disc_${d.value}`);
        counts[d.value] = parseInt(input.value) || 0;
      });
    }

    const payload = {
      title: titleInput.value,
      year_min: parseInt(yearMin.value),
      year_max: parseInt(yearMax.value),
      language: languageSelect.value,
      num_versions: numVersions,
      shuffle_alternatives: shuffleAlts.checked,
      counts: counts
    };

    try {
      const res = await fetch("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (!res.ok) {
        genWarnings.textContent = data.error || "Erro ao gerar.";
        return;
      }

      currentSimId = data.id;
      genWarnings.textContent = "";
      renderResultView(data);
      showView("result");

    } catch (err) {
      genWarnings.textContent = "Erro de conexão com o servidor.";
    }
  });

  function renderResultView(data) {
    resultTitle.textContent = data.title;
    resultSummary.textContent = `${data.num_questions} questões selecionadas · ${data.versions.length} versões criadas`;
    
    if (data.warnings && data.warnings.length > 0) {
      resultSummary.textContent += " (Avisos: " + data.warnings.join(" ") + ")";
    }

    versionsList.innerHTML = "";
    data.versions.forEach(v => {
      const card = document.createElement("div");
      card.className = "version-card";
      card.innerHTML = `
        <div class="version-card-info">
          <strong>Caderno ${v.color}</strong>
          <span>Versão pronta para impressão ou resolução online</span>
        </div>
        <div class="version-card-actions">
          <button class="btn-ghost small" onclick="openQuiz('${data.id}', ${v.index})">Responder online</button>
          <a class="btn-ghost small" href="/api/simulados/${data.id}/versions/${v.index}/pdf?mode=caderno" target="_blank">Baixar Caderno (PDF)</a>
          <a class="btn-ghost small" href="/api/simulados/${data.id}/versions/${v.index}/pdf?mode=gabarito" target="_blank">Gabarito (PDF)</a>
          <a class="btn-ghost small" href="/api/simulados/${data.id}/versions/${v.index}/docx?mode=caderno" target="_blank">Caderno (Word)</a>
        </div>
      `;
      versionsList.appendChild(card);
    });
  }

  window.openQuiz = async function(simId, vIdx) {
    currentSimId = simId;
    currentVersionIdx = vIdx;
    showView("quiz");
    quizScore.classList.add("hidden");
    quizScore.innerHTML = "";

    try {
      const res = await fetch(`/api/simulados/${simId}/versions/${vIdx}`);
      const data = await res.json();

      quizTitle.textContent = data.title;
      quizColor.textContent = `Caderno ${data.color}`;
      quizQuestions.innerHTML = "";

      data.questions.forEach((q, i) => {
        const qDiv = document.createElement("div");
        qDiv.className = "quiz-question";
        
        let contentHtml = "";
        q.content.forEach(seg => {
          if (seg.type === "text") contentHtml += `<p>${seg.value}</p>`;
          else if (seg.type === "image") contentHtml += `<div class="q-img-wrap"><img src="/images/${seg.path}" /></div>`;
        });

        q.images.forEach(img => {
          contentHtml += `<div class="q-img-wrap"><img src="/images/${img}" /></div>`;
        });

        let altsHtml = "";
        q.alternatives.forEach(alt => {
          altsHtml += `
            <label class="quiz-alt">
              <input type="radio" name="q_${i}" value="${alt.letter}" />
              <span><b>${alt.letter})</b> ${alt.text}</span>
            </label>
          `;
        });

        qDiv.innerHTML = `
          <div class="quiz-q-num">Questão ${i + 1} <span style="color:#888;">(ENEM ${q.year})</span></div>
          <div class="quiz-q-text">${contentHtml}</div>
          <div class="quiz-alts">${altsHtml}</div>
        `;
        quizQuestions.appendChild(qDiv);
      });

      updateProgress();
    } catch (err) {
      alert("Erro ao carregar o simulado para resolução.");
    }
  };

  quizQuestions.addEventListener("change", updateProgress);

  function updateProgress() {
    const total = quizQuestions.querySelectorAll(".quiz-question").length;
    if (total === 0) return;
    let answered = 0;
    quizQuestions.querySelectorAll(".quiz-question").forEach(q => {
      if (q.querySelector("input[type='radio']:checked")) answered++;
    });
    const pct = (answered / total) * 100;
    progressFill.style.width = `${pct}%`;
    progressLabel.textContent = `${answered} de ${total} respondidas`;
  }

  submitQuiz.addEventListener("click", async () => {
    const answers = {};
    quizQuestions.querySelectorAll(".quiz-question").forEach((q, i) => {
      const checked = q.querySelector("input[type='radio']:checked");
      if (checked) answers[i] = checked.value;
    });

    try {
      const res = await fetch(`/api/simulados/${currentSimId}/versions/${currentVersionIdx}/submit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answers })
      });
      const data = await res.json();

      quizScore.classList.remove("hidden");
      quizScore.innerHTML = `<h3>Resultado: ${data.score} de ${data.total} acertos</h3>`;

      data.results.forEach(r => {
        const qEl = quizQuestions.children[r.index];
        if (qEl) {
          qEl.style.borderColor = r.is_correct ? "#22c55e" : "#ef4444";
        }
      });
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      alert("Erro ao enviar respostas.");
    }
  });

  backToResult.addEventListener("click", () => {
    showView("result");
  });

  backToConfig.addEventListener("click", () => {
    localStorage.removeItem("enem_current_view");
    localStorage.removeItem("enem_sim_id");
    localStorage.removeItem("enem_version_idx");
    currentSimId = null;
    currentVersionIdx = null;
    showView("config");
  });

  // Restaurar o estado anterior caso a página seja atualizada
  const savedView = localStorage.getItem("enem_current_view");
  const savedSimId = localStorage.getItem("enem_sim_id");
  const savedVersionIdx = localStorage.getItem("enem_version_idx");

  if (savedView === "result" && savedSimId) {
    try {
      const res = await fetch(`/api/simulados/${savedSimId}`);
      if (res.ok) {
        const data = await res.json();
        currentSimId = savedSimId;
        renderResultView(data);
        showView("result", false);
      }
    } catch (e) {
      showView("config", false);
    }
  } else if (savedView === "quiz" && savedSimId && savedVersionIdx !== "") {
    openQuiz(savedSimId, parseInt(savedVersionIdx));
  } else {
    showView("config", false);
  }
});

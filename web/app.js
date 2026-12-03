"use strict";

const ui = Object.fromEntries([...document.querySelectorAll("[id]")].map(node => [node.id, node]));
const theme = getComputedStyle(document.documentElement);
const chartColor = Object.fromEntries(["edge", "muted", "aqua", "blue", "amber", "red"].map(
  name => [name, theme.getPropertyValue(`--${name}`).trim()]
));
const secondsPerPacket = 2;
const roles = ["dispatcher", "engineer", "worker"];
const idleLabels = ["Наблюдает", "Готов", "На станции"];
const exercises = {
  access: {
    code: "М1 · М4", preview: "Шлюз выявляет подозрительный вход и контролирует полномочия сеанса.",
    input: { user: "Подрядчик", failures: 3, signedIn: true, requestValid: true, inScope: false },
    actions: [
      ["dispatcher", "Сверить заявку", "ЦДП", "Вход сопоставлен с журналом и заявкой. Инженеру передан номер сеанса."],
      ["engineer", "Отозвать сеанс", "PAM", "Сеанс закрыт на шлюзе и на инженерном АРМ. Временный допуск снят."],
      ["dispatcher", "Закрыть тревогу", "ЦДП", "Свежая телеметрия подтверждена. Права смены сохранились."]
    ],
    done: "Сеанс отозван. Штатные права смены и управление станцией сохранены."
  },
  change: {
    code: "М2 · М5", preview: "ПЛК сохраняет рабочую версию при попытке записи без согласования.",
    input: { version: "2.5.0", approvedVersion: "2.4.1", requestValid: false, localApproval: false },
    actions: [
      ["dispatcher", "Вызвать станцию", "Рация", "ЦДП запросил у местной смены состояние насоса и режим ПЛК."],
      ["worker", "Доложить режим", "НС‑01", "По рации подтверждены работа насоса и местный режим."],
      ["engineer", "Сверить версию", "ОТ", "Контрольная версия 2.4.1 совпала. Местный запрет снят по допуску смены."]
    ],
    done: "Версия ПЛК 2.4.1 сохранена, работа насоса подтверждена местной сменой."
  },
  trust: {
    code: "М5", preview: "Станция сверяет доверие к узлу и право на удалённую команду.",
    input: { peerTrusted: false, activeOwner: false, command: "Стоп Н‑01" },
    actions: [
      ["dispatcher", "Вызвать по рации", "Рация", "ЦДП запросил независимую проверку давления и насоса."],
      ["worker", "Доложить режим", "НС‑01", "Местная смена подтвердила давление и работу насоса."],
      ["engineer", "Подтвердить узел", "Тех. DMZ", "Недоверенный узел исключён. Подтверждён один активный источник команд."],
      ["dispatcher", "Принять наблюдение", "ЦДП", "ЦДП сверил свежий пакет с местными показаниями и принял наблюдение."]
    ],
    done: "Узел исключён. Доверенный источник и показания сверены, насос работает."
  },
  supply: {
    code: "М6", preview: "Изолированный стенд проверяет поведение пакета даже при действительной подписи.",
    input: { version: "7.4.0", signatureValid: true, expected: "Чтение архива", observed: "Недопустимая операция записи" },
    actions: [
      ["dispatcher", "Принять тревогу", "ЦДП", "Тревога поставки зарегистрирована, инженер получил карточку пакета."],
      ["engineer", "Отклонить выпуск", "F6", "Пакет 7.4.0 изолирован. На SCADA осталась утверждённая сборка 7.3.2."]
    ],
    done: "Сборка 7.3.2 продолжает работу. Отклонение 7.4.0 зафиксировано."
  },
  office: {
    code: "М7", preview: "Сигнал офисного узла сопоставляется с запретом F7 и защитой копии.",
    input: { changedFiles: 120, source: "Офис", destination: "ПЛК", backupRole: false },
    actions: [
      ["dispatcher", "Передать инженеру", "ЦДП", "Тревога М7 передана инженеру. Наблюдение за НС‑01 продолжается."],
      ["engineer", "Изолировать офис", "МЭ", "Учебный офисный узел изолирован. Права технологической смены сохранены."],
      ["engineer", "Проверить копию", "Архив", "Контрольный файл восстановлен. Изменённая копия отклонена по хешу."]
    ],
    done: "Офис изолирован, F7 закрыт. Восстановление контрольного файла подтверждено."
  },
  reserve: {
    code: "П2", preview: "При отказе оптики ЦДП ждёт первый свежий пакет по LTE.",
    actions: [
      ["dispatcher", "Подтвердить LTE", "ЦДП", "Диспетчер принял свежие данные по резервному каналу."],
      ["engineer", "Вернуть оптику", "Связь", "Оптика восстановлена. ЦДП ожидает свежий пакет."]
    ],
    done: "Данные приняты по резерву. Тревога М3 не формировалась."
  },
  outage: {
    code: "М3 · П3", preview: "При отказе обоих каналов показания устаревают. ПЛК продолжает местную работу.",
    actions: [
      ["dispatcher", "Вызвать по рации", "Рация", "ЦДП связался со станцией отдельным голосовым каналом."],
      ["worker", "Доложить режим", "НС‑01", "Местная смена подтвердила насос и показания датчиков."],
      ["engineer", "Вернуть LTE", "Связь", "Резервный канал доступен. Диспетчер ждёт новый пакет."],
      ["dispatcher", "Принять данные", "ЦДП", "Свежесть пакета LTE проверена. Диспетчерское наблюдение принято."]
    ],
    done: "Наблюдение восстановлено по LTE. Местная подача воды сохранялась."
  }
};

let state;
const format = (value, fraction = 0) => value.toLocaleString("ru-RU", {
  minimumFractionDigits: fraction, maximumFractionDigits: fraction
});
const time = seconds => [Math.floor(seconds / 60), seconds % 60].map(unit => String(unit).padStart(2, "0")).join(":");

function log(source, message, tone = "muted", marker = false) {
  const item = document.createElement("li");
  item.className = "event";
  item.dataset.tone = tone;
  const stamp = document.createElement("time");
  stamp.textContent = time(state.tick);
  const label = document.createElement("span");
  label.className = "event-source";
  label.textContent = source;
  const detail = document.createElement("span");
  detail.textContent = message;
  item.append(stamp, label, detail);
  const atTop = ui.events.scrollTop === 0;
  ui.events.prepend(item);
  if (ui.events.childElementCount > 80) ui.events.lastElementChild.remove();
  if (atTop) ui.events.scrollTop = 0;
  if (marker) state.markers.push({ tick: state.tick, tone });
}

function incident(title, detail, tone) {
  ui["incident-title"].textContent = title;
  ui["incident-detail"].textContent = detail;
  ui.incident.dataset.tone = tone;
}

function alarm(code, detail, title, explanation) {
  state.alarms += 1;
  log(code, detail, "bad", true);
  incident(title, explanation, "bad");
}

function updateControls() {
  const scenario = exercises[state.active];
  const action = scenario?.actions[state.actionIndex];
  const next = state.ready && !state.restoring && !state.pending ? action?.[0] : null;
  roles.forEach((role, index) => {
    const button = ui[role];
    button.setAttribute("aria-disabled", String(role !== next));
    button.textContent = role === next ? action[1] : state.roleLabels[role] ?? idleLabels[index];
  });
  const busy = Boolean(scenario) && !state.complete;
  ui.run.setAttribute("aria-disabled", String(busy));
  ui.scenario.disabled = busy;
  const phase = state.complete ? "done" : state.ready ? "responding" : state.active ? "running" : "idle";
  if (ui.phases.dataset.phase !== phase) {
    ui.phases.dataset.phase = phase;
    for (const stage of ui.phases.children) {
      if (stage.dataset.stage === phase) stage.setAttribute("aria-current", "step");
      else stage.removeAttribute("aria-current");
    }
  }
}

function preview() {
  ui.rule.textContent = exercises[ui.scenario.value].code;
  incident("Готов к пуску", exercises[ui.scenario.value].preview, "muted");
}

function reset() {
  state = {
    tick: 0, paused: false, active: null, actionIndex: 0, ready: false, complete: false,
    primary: true, backup: true, carrier: "primary", pending: false, stale: false,
    localMode: false, radio: false, lastPacket: 0, alarms: 0, generation: secondsPerPacket,
    plant: { pressure: 4.2, flow: 312, level: 72 },
    packet: { pressure: 4.2, flow: 312, level: 72 },
    history: [], markers: [], roleLabels: {}
  };
  for (let tick = -60; tick <= 0; tick += 1) state.history.push({ tick, ...sample(tick) });
  ui.events.replaceChildren();
  log("ПЛК", "Н‑01 в работе, Н‑02 в резерве. Контрольная версия 2.4.1.", "good");
  log("ЦДП", "Свежие данные НС‑01 поступают по оптике.", "good");
  preview();
  updateControls();
  render();
}

function start() {
  if (ui.run.getAttribute("aria-disabled") === "true") return;
  if (state.complete) reset();
  state.active = ui.scenario.value;
  state.started = state.tick;
  state.paused = false;
  ui.rule.textContent = exercises[state.active].code;
  incident("Учение запущено", exercises[state.active].preview, "warn");
  log(state.active === "reserve" || state.active === "outage" ? "Проверка" : "Учение", ui.scenario.selectedOptions[0].textContent, "warn", true);
  updateControls();
  render();
}

function modelAccess(input, elapsed) {
  if (elapsed === 1) log("VPN", `${input.user} · отказов: ${input.failures} · площадка НС‑01.`, "warn");
  if (elapsed === 2 && input.signedIn) {
    log("PAM", "Вход успешен. Сеанс ограничен одним АРМ; действует режим чтения.", "warn");
    if (input.failures >= 3) alarm("М1", "Вход после серии отказов по тому же пользователю и площадке.", "Подозрительная сессия", "PAM ограничил права. Диспетчер сверяет заявку и историю входа.");
  }
  if (elapsed !== 3) return;
  if (!input.requestValid || !input.inScope) {
    alarm("М4", "Запись вне назначения сеанса отклонена на инженерном АРМ.", "Запись заблокирована", "Чтение по заявке допущено. Запись вне назначения закрыта, насос продолжает работу.");
  }
  state.ready = true;
}

function modelChange(input, elapsed) {
  if (elapsed === 1) log("OT‑L3", `Запрос записи версии ${input.version} в ПЛК.`, "warn");
  if (elapsed !== 2) return;
  if (!input.requestValid || input.version !== input.approvedVersion) {
    alarm("М2", "Заявка на изменение отсутствует. Контрольная версия сохранена.", "Изменение отклонено", "Запись требует подтверждения на станции. Активная версия ПЛК 2.4.1.");
  }
  if (!input.localApproval) {
    state.localMode = true;
    alarm("М5", "Станционный контроль отклонил изменение: местного допуска нет.", "Запись в ПЛК отклонена", "Заявка и местное подтверждение отсутствуют. Версия 2.4.1 и подача воды сохранены.");
  }
  state.ready = true;
}

function modelTrust(input, elapsed) {
  if (elapsed === 1) log("F3", "В Тех. DMZ появился источник с недоверенным сертификатом.", "warn");
  if (elapsed !== 2) return;
  log("ЦДП", `Получена учебная команда «${input.command}».`, "warn");
  if (!input.peerTrusted || !input.activeOwner) {
    state.localMode = true;
    alarm("М5", "Команда отклонена. Подтверждённый канал продолжает передавать показания.", "Команда «Стоп» отклонена", "Станция заблокировала удалённое управление от недоверенного узла. Насос работает.");
  }
  state.ready = true;
}

function modelSupply(input, elapsed) {
  if (elapsed === 1) log("F6", `Пакет ${input.version}. Подпись в модели действительна.`, "warn");
  if (elapsed !== 2) return;
  if (!input.signatureValid || input.expected !== input.observed) {
    log("Стенд", `Ожидалось: ${input.expected.toLowerCase()}. Получено: ${input.observed.toLowerCase()}.`, "warn");
    alarm("М6", "Допуск пакета остановлен на изолированном стенде.", "Выпуск остановлен", "Подпись верна. Стенд выявил недопустимую запись. На SCADA работает сборка 7.3.2.");
  }
  state.ready = true;
}

function modelOffice(input, elapsed) {
  if (elapsed === 1) log("Офис", `Защита узла отметила массовое изменение файлов: ${input.changedFiles}.`, "warn");
  if (elapsed !== 2) return;
  const boundaryBlocked = input.source === "Офис" && input.destination === "ПЛК";
  if (boundaryBlocked) log("F7", "Межсетевой экран заблокировал прямой доступ офиса к ПЛК.", "bad");
  if (!input.backupRole) log("Архив", "Офисная роль не имеет доступа к изолированной копии.", "good");
  if (input.changedFiles >= 100 && boundaryBlocked) {
    alarm("М7", "Массовое изменение файлов и запрет на границе связаны в один эпизод.", "Граница OT удержана", "Инцидент виден в офисе. ПЛК и телеметрия работают, изолированная копия защищена правами.");
  }
  state.ready = true;
}

function modelLinks(id, elapsed) {
  if (elapsed === 1) {
    state.primary = false;
    state.carrier = null;
    state.pending = true;
    log("Оптика", "Основной канал недоступен. ЦДП ожидает пакет с резерва.", "warn", true);
    incident("Оптика недоступна", "Диспетчер ждёт подтверждения свежести по LTE.", "warn");
  }
  if (id === "reserve" && elapsed === 3) {
    state.carrier = "backup";
    state.generation = state.tick + secondsPerPacket;
    log("LTE", "Резервный канал выбран. Приём ещё не подтверждён.", "warn");
  }
  if (id !== "outage") return;
  if (elapsed === 2) {
    state.backup = false;
    state.pending = false;
    log("LTE", "Резервный канал недоступен.", "bad");
  }
  if (elapsed === 4 && !state.primary && !state.backup) {
    state.stale = true;
    state.localMode = true;
    log("SCADA", "Свежих пакетов нет. Последние значения оставлены с отметкой об устаревании.", "warn");
    alarm("М3", "НС‑01: отказ оптики, отказ LTE и устаревание данных.", "Потеря наблюдения", "Телеметрия устарела. ПЛК управляет насосом на месте. Свяжитесь со станцией по рации.");
    state.ready = true;
  }
}

const models = { access: modelAccess, change: modelChange, trust: modelTrust, supply: modelSupply, office: modelOffice };

function sample(tick) {
  return {
    pressure: 4.22 + 0.095 * Math.sin(tick / 6) + 0.045 * Math.sin(tick / 3),
    flow: 312 + 19 * Math.sin(tick / 8 + 0.2) + 5 * Math.sin(tick / 2.7),
    level: 72 + 2.2 * Math.sin(tick / 16)
  };
}

function receivePacket() {
  if (!state.carrier || state.tick < state.generation) return false;
  state.generation = state.tick + secondsPerPacket;
  state.packet = { ...state.plant };
  state.lastPacket = state.tick;
  if (state.pending) {
    state.pending = false;
    state.stale = false;
    const channel = state.carrier === "primary" ? "Оптика" : "LTE";
    log(channel, "Свежий пакет НС‑01 принят и проверен.", "good", true);
    if (state.finishOnPacket) {
      finish();
    } else {
      state.ready = true;
      incident("Наблюдение доступно", `Получен свежий пакет. Канал: ${channel}.`, "good");
    }
  }
  return true;
}

function tick() {
  if (state.paused) return;
  state.tick += 1;
  state.plant = sample(state.tick);
  if (state.active && !state.complete) {
    const elapsed = state.tick - state.started;
    const model = models[state.active];
    if (model) model(exercises[state.active].input, elapsed);
    else modelLinks(state.active, elapsed);
  }
  const received = receivePacket();
  if (state.pending || state.stale || !state.carrier) state.history.push({ tick: state.tick });
  else if (received) state.history.push({ tick: state.tick, ...state.packet });
  state.history = state.history.filter(point => point.tick >= state.tick - 62);
  state.markers = state.markers.filter(marker => marker.tick >= state.tick - 62);
  render();
  updateControls();
}

function finish() {
  state.complete = true;
  state.localMode = false;
  state.radio = false;
  log("Итог", exercises[state.active].done, "good", true);
  incident("Учение завершено", exercises[state.active].done, "good");
  updateControls();
}

function restoreLink(primary) {
  if (primary) state.primary = true;
  else state.backup = true;
  state.carrier = primary ? "primary" : "backup";
  state.pending = true;
  state.generation = state.tick + secondsPerPacket;
  incident("Канал восстановлен", "ЦДП ожидает подтверждённый свежий пакет.", "warn");
}

async function act(role) {
  if (ui[role].getAttribute("aria-disabled") === "true") return;
  const scenario = exercises[state.active];
  const [actor, , source, message] = scenario.actions[state.actionIndex];
  if (actor !== role) return;
  if (state.active === "office" && state.actionIndex === 2) {
    const exercise = state;
    state.restoring = true;
    updateControls();
    incident("Проверка копии", "Стенд сверяет целостность контрольного файла.", "warn");
    try {
      const response = await fetch("/api/resilience", { signal: AbortSignal.timeout(6000) });
      if (!response.ok || !(await response.json()).some(check => check.id === "FT-4" && check.passed)) {
        throw new Error("FT-4 не пройдена");
      }
    } catch {
      if (state === exercise) {
        log("Архив", "FT‑4: результат проверки копии не получен.", "warn");
        incident("Проверка не подтверждена", "Проверьте доступность локального сервера и повторите проверку копии.", "warn");
        state.restoring = false;
        updateControls();
      }
      return;
    }
    if (state !== exercise) return;
    state.restoring = false;
  }

  if (source === "Рация") state.radio = true;
  const localReading = role === "worker" ? ` Давление ${format(state.plant.pressure, 1)} бар, расход ${format(state.plant.flow)} м³/ч.` : "";
  log(source, message + localReading, "good");
  state.roleLabels[role] = { dispatcher: "Принял", engineer: "Проверил", worker: "Доложил" }[role];
  state.actionIndex += 1;
  if (state.active === "outage" && source === "Связь") restoreLink(false);
  if (state.active === "reserve" && source === "Связь") {
    state.finishOnPacket = true;
    restoreLink(true);
  }
  if (state.actionIndex === scenario.actions.length && !state.pending) finish();
  updateControls();
  render();
}

function showLink(id, available, active, reserveLabel) {
  ui[id].dataset.tone = available ? active ? "good" : "muted" : "bad";
  ui[id + "-state"].textContent = available ? active ? (id === "fiber" ? "Активна" : "Активен") : reserveLabel : "Нет связи";
}

function render() {
  const actual = state.plant;
  const packet = state.packet;
  ui.pressure.textContent = format(packet.pressure, 1);
  ui.flow.textContent = format(packet.flow);
  ui.level.textContent = format(packet.level);
  ui["tank-fill"].setAttribute("height", Math.round(actual.level * 1.12));
  ui["tank-fill"].setAttribute("y", 170 - Math.round(actual.level * 1.12));
  ui["svg-level"].textContent = format(actual.level) + "%";
  ui["svg-pressure"].textContent = format(actual.pressure, 1) + " бар";
  ui.packet.dataset.tone = state.stale ? "bad" : state.pending || !state.carrier ? "warn" : "good";
  ui.packet.textContent = state.stale ? `Старый · ${state.tick - state.lastPacket} с` :
    state.pending || !state.carrier ? "Ожидание" : "Свежий";
  ui["plant-mode"].textContent = state.localMode ? "ПЛК‑01 · Местный режим" : "ПЛК‑01 · Автоматика";
  ui["plant-mode"].dataset.tone = state.localMode ? "warn" : "muted";
  ui["station-state"].textContent = state.localMode ? "Местный режим" : state.carrier === "backup" ? "Работа по LTE" : state.pending || !state.carrier ? "Ожидание данных" : "Штатный режим";
  ui["station-state"].dataset.tone = state.localMode || state.pending || !state.carrier ? "warn" : "good";
  showLink("fiber", state.primary, state.carrier === "primary", "Резерв");
  showLink("lte", state.backup, state.carrier === "backup", "Резерв");
  ui.radio.dataset.tone = state.radio ? "good" : "muted";
  ui["radio-state"].textContent = state.radio ? "На связи" : "Готова";
  ui.clock.textContent = time(state.tick);
  ui.pause.textContent = state.paused ? "Продолжить" : "Пауза";
  ui.pause.setAttribute("aria-pressed", String(state.paused));
  ui["alarm-count"].textContent = `Тревог: ${state.alarms}`;
  drawChart();
}

function drawChart() {
  const canvas = ui.chart;
  const { width, height } = canvas.getBoundingClientRect();
  if (width < 90 || height < 30) return;
  const ratio = window.devicePixelRatio || 1;
  const pixelsWide = Math.round(width * ratio);
  const pixelsHigh = Math.round(height * ratio);
  if (canvas.width !== pixelsWide || canvas.height !== pixelsHigh) {
    canvas.width = pixelsWide;
    canvas.height = pixelsHigh;
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, width, height);
  const left = 35, right = width - 34, top = 8, bottom = height - 19;
  const x = tick => right - (state.tick - tick) / 60 * (right - left);
  const y = fraction => bottom - fraction * (bottom - top);
  ctx.font = "10px ui-monospace, monospace";
  ctx.textBaseline = "middle";
  [0, 0.5, 1].forEach(fraction => {
    ctx.strokeStyle = chartColor.edge;
    ctx.beginPath();
    ctx.moveTo(left, y(fraction));
    ctx.lineTo(right, y(fraction));
    ctx.stroke();
    ctx.fillStyle = chartColor.aqua;
    ctx.textAlign = "right";
    ctx.fillText(format(3.8 + fraction * 0.8, 1), left - 5, y(fraction));
    ctx.fillStyle = chartColor.blue;
    ctx.textAlign = "left";
    ctx.fillText(String(240 + fraction * 140), right + 5, y(fraction));
  });
  ctx.fillStyle = chartColor.muted;
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "center";
  [60, 45, 30, 15, 0].forEach(age => ctx.fillText(age === 0 ? "0 с" : `−${age}`, x(state.tick - age), height - 3));
  ctx.save();
  ctx.beginPath();
  ctx.rect(left, top - 4, right - left + 1, bottom - top + 8);
  ctx.clip();
  state.markers.forEach(marker => {
    const color = { warn: chartColor.amber, bad: chartColor.red, good: chartColor.aqua }[marker.tone];
    const axis = x(marker.tick);
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    ctx.moveTo(axis, top);
    ctx.lineTo(axis, bottom);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillRect(axis - 2, top - 3, 4, 4);
  });
  [
    ["pressure", 3.8, 0.8, chartColor.aqua],
    ["flow", 240, 140, chartColor.blue]
  ].forEach(([key, min, spread, color]) => {
    ctx.lineWidth = 2;
    ctx.strokeStyle = color;
    ctx.beginPath();
    let connected = false;
    state.history.forEach(point => {
      if (point[key] === undefined) {
        connected = false;
        return;
      }
      const horizontal = x(point.tick);
      const vertical = y((point[key] - min) / spread);
      if (connected) ctx.lineTo(horizontal, vertical);
      else ctx.moveTo(horizontal, vertical);
      connected = true;
    });
    ctx.stroke();
  });
  ctx.restore();
}

ui.run.addEventListener("click", start);
ui.reset.addEventListener("click", reset);
ui.scenario.addEventListener("change", preview);
ui.pause.addEventListener("click", () => {
  state.paused = !state.paused;
  render();
});
roles.forEach(role => ui[role].addEventListener("click", () => act(role)));
reset();
new ResizeObserver(drawChart).observe(ui.chart);
setInterval(tick, 1000);

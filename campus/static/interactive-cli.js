const suggestions = ["show version", "show interfaces status", "show ip interface brief", "show vlan brief"];
const retainedCharacters = 48_000;
const pollInterval = 450;
const pagePrompt = /(?:^|\s)--More--\s*$/i;
const secretPrompt = /(?:^|\n)[^\n]*(?:password|senha|passphrase|passcode)(?:\s*\[[^\]]*\])?\s*:\s*$/iu;

// Interpret line editing and strip control sequences. Text has no HTML or links.
function transcript() {
  let text = "", cursor = 0, escape = "", pendingReturn = false;
  const beginningOfLine = () => cursor === 0 ? 0 : text.lastIndexOf("\n", cursor - 1) + 1;
  const endOfLine = () => {
    const end = text.indexOf("\n", cursor);
    return end < 0 ? text.length : end;
  };
  function put(character) {
    const tail = text[cursor] === "\n" ? cursor : cursor + character.length;
    text = cursor === text.length ? text + character : text.slice(0, cursor) + character + text.slice(tail);
    cursor += character.length;
  }
  function append(chunk) {
    for (const character of chunk) {
      if (pendingReturn) {
        cursor = character === "\n" ? endOfLine() : beginningOfLine();
        pendingReturn = false;
      }
      if (escape) {
        if (escape === "\x1b") {
          escape = character === "[" ? "[" : "]PX^_".includes(character) ? "string" : "";
        } else if (escape === "[") {
          if (character >= "@" && character <= "~") {
            if (character === "K") text = text.slice(0, cursor) + text.slice(endOfLine());
            escape = "";
          }
        } else if (character === "\x07" || (escape === "end" && character === "\\")) {
          escape = "";
        } else {
          escape = character === "\x1b" ? "end" : "string";
        }
        continue;
      }
      if (character === "\x1b") escape = character;
      else if (character === "\r") pendingReturn = true;
      else if (character === "\b" || character === "\x7f") cursor = Math.max(beginningOfLine(), cursor - 1);
      else if (character === "\n") {
        cursor = endOfLine();
        if (cursor === text.length) text += "\n";
        cursor++;
      } else if (character === "\t" || (character >= " " && !(character >= "\x7f" && character <= "\x9f"))) {
        put(character);
      }
    }
    if (text.length > retainedCharacters) {
      const cut = text.length - retainedCharacters;
      text = text.slice(cut);
      cursor = Math.max(0, cursor - cut);
    }
    return text;
  }
  return {append};
}

function element(tag, content, cls) {
  const node = document.createElement(tag);
  if (content) node.textContent = content;
  if (cls) node.className = cls;
  return node;
}

function control(label, action) {
  const button = element("button", label);
  button.type = "button";
  button.addEventListener("click", action);
  return button;
}

export function initInteractiveCLI({root, selected, api, authorized, tell = () => {}}) {
  let session = null;
  const title = element("h2", "Terminal IOS");
  title.id = "interactive-cli-title";
  const subtitle = element("p", "Canal interativo via SSH · sessão privada");
  subtitle.id = "interactive-cli-source";
  const status = element("p", "", "interactive-cli-status");
  status.setAttribute("role", "status");

  const screen = element("pre", "", "interactive-cli-output");
  screen.tabIndex = 0;
  screen.setAttribute("aria-label", "Saída do canal SSH");
  const form = element("form", "", "interactive-cli-form");
  const label = element("label", "Entrada do terminal");
  const field = element("input");
  field.id = "interactive-cli-input";
  label.htmlFor = field.id;
  field.type = "text";
  field.autocomplete = "off";
  field.setAttribute("autocapitalize", "off");
  field.spellcheck = false;
  field.maxLength = 1023;
  field.setAttribute("aria-describedby", "interactive-cli-keys");

  const shortcuts = element("div", "", "interactive-cli-shortcuts");
  const help = control("? · Ajuda IOS", () => sendKeys("?"));
  const complete = control("Tab · Completar", () => sendKeys("\t"));
  const erase = control("Apagar", () => eraseCharacter());
  const nextPage = control("Espaço · Próxima página", () => {
    if (session?.more) sendKeys(" ");
  });
  nextPage.hidden = true;
  const interrupt = control("Ctrl+C", () => {
    field.value = "";
    sendKeys("\x03");
  });
  const enter = element("button", "Enviar");
  enter.type = "submit";
  form.addEventListener("submit", event => {
    event.preventDefault();
    sendKeys("\r");
  });

  const keyGuide = element("p", "Enter envia. ↑ e ↓ recuperam consultas seguras desta sessão. Use ? e Tab para consultar ou completar no IOS.", "interactive-cli-keys");
  keyGuide.id = "interactive-cli-keys";
  const hintList = element("div", "", "interactive-cli-suggestions");
  hintList.setAttribute("aria-label", "Rascunhos de consulta");
  hintList.append(element("span", "Inserir no campo"));
  const hintButtons = suggestions.map(command => control(command, () => {
    if (!session?.terminal || field.disabled || field.type === "password" || session.remoteLine) return;
    field.value = command;
    field.focus();
  }));
  hintList.append(...hintButtons);
  shortcuts.append(help, complete, erase, interrupt, nextPage);
  const entry = element("div", "", "interactive-cli-entry");
  entry.append(field, enter);
  form.append(label, entry, shortcuts);
  const closeButton = control("Fechar terminal", close);
  const header = element("header", "", "interactive-cli-head");
  header.append(title, closeButton);
  root.setAttribute("aria-labelledby", title.id);
  root.setAttribute("aria-describedby", subtitle.id);
  root.replaceChildren(header, subtitle, status, screen, form, keyGuide, hintList);

  function configureControls() {
    const connected = !!session?.terminal;
    const ready = connected && !session.sending;
    const secret = field.type === "password";
    field.disabled = !connected || secret;
    interrupt.disabled = !ready;
    nextPage.disabled = !ready || secret;
    nextPage.hidden = !session?.more;
    for (const item of [enter, erase, help, complete]) item.disabled = !ready || secret;
    for (const item of hintButtons) item.disabled = !ready || secret || session.remoteLine;
  }

  function endpoint(item) {
    return "/api/nodes/" + encodeURIComponent(item.id) + "/terminal";
  }

  function current(run) {
    const item = selected();
    return session === run && root.open && item && String(item.id) === run.id && authorized(item);
  }

  function stop() {
    const run = session;
    session = null;
    field.value = "";
    field.type = "text";
    label.textContent = "Entrada do terminal";
    screen.textContent = "";
    configureControls();
    if (!run) return;
    clearTimeout(run.poll);
    run.history.length = 0;
    run.transcript = null;
    if (run.terminal) api(run.url, {action:"close", terminal:run.terminal}).catch(() => {});
  }

  function close() {
    stop();
    if (root.open) root.close();
  }

  function selectionChanged() {
    if (session && !current(session)) close();
  }

  function fail(run, error) {
    if (session !== run) return;
    stop();
    status.textContent = error?.status === 401 || error?.status === 403
      ? "A sessão local expirou ou o acesso deixou de ser permitido. Abra a bancada novamente."
      : "O canal SSH foi encerrado ou está indisponível. Confira a rede de gerência e a matrícula antes de tentar novamente.";
    closeButton.focus();
  }

  function update(run, data) {
    if (data.active === false) {
      fail(run);
      return;
    }
    let secret = field.type === "password";
    if (typeof data.output === "string" && data.output.length) {
      const following = screen.scrollHeight - screen.scrollTop - screen.clientHeight < 24;
      const output = run.transcript.append(data.output);
      screen.textContent = output;
      if (following) screen.scrollTop = screen.scrollHeight;
      const tail = output.slice(-256);
      run.more = pagePrompt.test(tail);
      secret = secretPrompt.test(tail);
    }
    if (typeof data.input_blocked === "boolean") secret = data.input_blocked;
    const changed = secret !== (field.type === "password");
    if (changed) {
      field.value = "";
      field.type = secret ? "password" : "text";
      label.textContent = secret ? "Entrada de credencial bloqueada" : "Entrada do terminal";
      status.textContent = secret
        ? "O IOS solicitou uma credencial. Use o botão Ctrl+C para cancelar e confira o privilégio e a credencial no cadastro protegido da automação."
        : "Sessão SSH aberta.";
    }
    configureControls();
    if (changed && secret) interrupt.focus();
    if (changed && !secret && document.activeElement === interrupt) field.focus();
  }

  function schedule(run) {
    clearTimeout(run.poll);
    run.poll = setTimeout(() => {
      if (!current(run)) {
        selectionChanged();
        return;
      }
      exchange(run, "");
    }, pollInterval);
  }

  function exchange(run, input) {
    clearTimeout(run.poll);
    run.pending = run.pending.then(async () => {
      try {
        if (!current(run)) {
          selectionChanged();
          return;
        }
        const data = await api(run.url, {action:"exchange", terminal:run.terminal, input});
        if (!current(run)) {
          selectionChanged();
          return;
        }
        update(run, data);
      } catch (error) {
        fail(run, error);
      } finally {
        if (input && current(run)) {
          run.sending = false;
          configureControls();
          if (!field.disabled && (!document.activeElement || document.activeElement === document.body)) field.focus();
        }
        if (current(run)) schedule(run);
      }
    });
  }

  function sendKeys(suffix) {
    const run = session;
    if (!run?.terminal || !current(run) || run.sending) return;
    if (field.type === "password" && suffix !== "\x03") return;
    const value = field.value;
    if (suffix === "\r" && field.type !== "password" && !run.remoteLine && suggestions.includes(value)) {
      if (run.history.at(-1) !== value) run.history.push(value);
      if (run.history.length > 30) run.history.shift();
    }
    run.historyPosition = run.history.length;
    run.remoteLine = ["?", "\t", "\x7f"].includes(suffix);
    const withDraft = ["?", "\t", "\r"].includes(suffix);
    const remoteInput = withDraft ? value + suffix : suffix;
    field.value = "";
    run.sending = true;
    // Keep focus and allow editing of the next draft while the remote reply arrives.
    configureControls();
    exchange(run, remoteInput);
  }

  function eraseCharacter() {
    if (field.value) {
      const end = field.selectionEnd ?? field.value.length;
      const start = field.selectionStart ?? end;
      if (start !== end) field.setRangeText("", start, end, "end");
      else if (start > 0) field.setRangeText("", start - 1, start, "end");
      field.focus();
    } else if (session?.remoteLine) {
      sendKeys("\x7f");
    }
  }

  field.addEventListener("keydown", event => {
    const run = session;
    if (!run?.terminal || event.isComposing || event.altKey || event.metaKey) return;
    if (event.ctrlKey) {
      if (event.key.toLowerCase() === "c" && field.selectionStart === field.selectionEnd && !window.getSelection()?.toString()) {
        event.preventDefault();
        field.value = "";
        sendKeys("\x03");
      }
      return;
    }
    const completion = event.key === "Tab" && !event.shiftKey && (field.value || run.remoteLine);
    if (event.key === " " && run.more && !field.value && !event.repeat) {
      event.preventDefault();
      sendKeys(" ");
    } else if ((event.key === "?" || completion) && field.type !== "password" && !event.repeat) {
      event.preventDefault();
      sendKeys(completion ? "\t" : "?");
    } else if (event.key === "Backspace" && !field.value && run.remoteLine) {
      event.preventDefault();
      sendKeys("\x7f");
    } else if ((event.key === "ArrowUp" || event.key === "ArrowDown") && field.type !== "password" && !run.remoteLine) {
      event.preventDefault();
      const offset = event.key === "ArrowUp" ? -1 : 1;
      run.historyPosition = Math.min(run.history.length, Math.max(0, run.historyPosition + offset));
      field.value = run.history[run.historyPosition] || "";
    }
  });

  root.addEventListener("cancel", event => {
    event.preventDefault();
    close();
  });
  root.addEventListener("close", () => { if (!root.open) stop(); });
  window.addEventListener("pagehide", stop);

  async function open() {
    if (root.open) return;
    const item = selected();
    if (!item || !authorized(item)) {
      tell("O terminal exige uma sessão local e um equipamento Cisco habilitado para SSH interativo.", true);
      return;
    }
    const run = {
      url:endpoint(item), id:String(item.id), pending:Promise.resolve(), transcript:transcript(),
      history:[], historyPosition:0, terminal:null, remoteLine:false, sending:false, more:false, poll:0
    };
    session = run;
    title.textContent = "Terminal IOS · " + item.name;
    label.textContent = "Entrada do terminal";
    status.textContent = "Abrindo o canal SSH…";
    configureControls();
    root.showModal();
    try {
      const opening = await api(run.url, {action:"open"});
      if (!current(run)) {
        if (opening.terminal) api(run.url, {action:"close", terminal:opening.terminal}).catch(() => {});
        selectionChanged();
        return;
      }
      if (!opening.terminal || opening.active === false) {
        fail(run);
        return;
      }
      run.terminal = opening.terminal;
      status.textContent = "Sessão SSH aberta.";
      update(run, opening);
      configureControls();
      if (field.type === "password") interrupt.focus();
      else field.focus();
      schedule(run);
    } catch (error) {
      fail(run, error);
    }
  }

  configureControls();
  return {open, close, selectionChanged};
}

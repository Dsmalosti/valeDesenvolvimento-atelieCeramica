// Conversa do assistente: envia sem recarregar a página e mostra as respostas.
(function () {
  var form = document.getElementById("chat-form");
  var lista = document.getElementById("chat-mensagens");
  var campo = document.getElementById("chat-texto");
  if (!form || !lista || !campo) return;

  function rolar() { lista.scrollTop = lista.scrollHeight; }

  // *negrito* e _itálico_ do WhatsApp, montados com nós de texto (sem innerHTML)
  function formatar(alvo, texto) {
    var partes = texto.split(/(\*[^*\n]+\*|(?:^|\s)_[^_\n]+_(?=\s|$|[.,!?]))/);
    partes.forEach(function (p) {
      if (!p) return;
      var negrito = p.match(/^\*([^*\n]+)\*$/);
      var italico = p.match(/^(\s?)_([^_\n]+)_$/);
      if (negrito) {
        var b = document.createElement("strong"); b.textContent = negrito[1]; alvo.appendChild(b);
      } else if (italico) {
        if (italico[1]) alvo.appendChild(document.createTextNode(italico[1]));
        var i = document.createElement("em"); i.textContent = italico[2]; alvo.appendChild(i);
      } else {
        alvo.appendChild(document.createTextNode(p));
      }
    });
  }

  function balao(texto, autor) {
    var div = document.createElement("div");
    div.className = "balao " + autor;
    var corpo = document.createElement("span");
    corpo.className = "balao-texto";
    formatar(corpo, texto);
    div.appendChild(corpo);
    lista.appendChild(div);
    rolar();
    return div;
  }

  form.addEventListener("submit", function (ev) {
    var texto = campo.value.trim();
    if (!texto) { ev.preventDefault(); return; }
    ev.preventDefault();
    var dados = new FormData(form);
    balao(texto, "eu");
    campo.value = "";
    var esperando = balao("…", "bot digitando");
    var botao = form.querySelector("button[type=submit]");
    botao.disabled = true;

    fetch(form.action, { method: "POST", body: dados, headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" })
      .then(function (r) {
        var tipo = r.headers.get("Content-Type") || "";
        if (!r.ok || tipo.indexOf("application/json") === -1) throw new Error("resposta inesperada");
        return r.json();
      })
      .then(function (json) {
        esperando.remove();
        (json.respostas || []).forEach(function (t) { balao(t, "bot"); });
      })
      .catch(function () {
        // sessão expirada ou erro: recarrega a página (mostra o aviso do sistema)
        window.location.reload();
      })
      .finally(function () { botao.disabled = false; campo.focus(); });
  });

  document.querySelectorAll("[data-sugestao]").forEach(function (b) {
    b.addEventListener("click", function () {
      campo.value = b.getAttribute("data-sugestao");
      campo.focus();
    });
  });

  rolar();
})();

/* Comportamentos gerais das telas (leis de UX, ver docs/UX.md). */
(function () {
  'use strict';

  // ---------- Jakob: Ctrl+K (ou "/") abre a busca, como em outros sistemas ----------
  var busca = document.getElementById('busca-geral');
  document.addEventListener('keydown', function (e) {
    if (!busca) return;
    var digitando = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName) || document.activeElement.isContentEditable;
    if ((e.key === 'k' && (e.ctrlKey || e.metaKey)) || (e.key === '/' && !digitando)) {
      e.preventDefault();
      busca.focus();
      busca.select();
    }
  });

  // ---------- Celular: menu em gaveta ----------
  var corpo = document.body;
  var fundo = document.querySelector('.fundo-menu');
  var botoesAbrir = document.querySelectorAll('[data-abrir-menu]');
  function menu(abrir) {
    corpo.classList.toggle('menu-aberto', abrir);
    if (fundo) fundo.hidden = !abrir;
    botoesAbrir.forEach(function (b) { b.setAttribute('aria-expanded', abrir ? 'true' : 'false'); });
    if (abrir) { var primeiro = document.querySelector('#menu-lateral .fechar-menu'); if (primeiro) primeiro.focus(); }
  }
  botoesAbrir.forEach(function (b) { b.addEventListener('click', function () { menu(true); }); });
  document.querySelectorAll('[data-fechar-menu]').forEach(function (b) { b.addEventListener('click', function () { menu(false); }); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && corpo.classList.contains('menu-aberto')) menu(false); });
  var lateral = document.getElementById('menu-lateral');
  if (lateral) lateral.addEventListener('click', function (e) { if (e.target.closest('nav a')) menu(false); });
  // arrastar para a esquerda fecha a gaveta
  if (lateral) {
    var x0 = null;
    lateral.addEventListener('touchstart', function (e) { x0 = e.touches[0].clientX; }, { passive: true });
    lateral.addEventListener('touchend', function (e) {
      if (x0 !== null && x0 - e.changedTouches[0].clientX > 60) menu(false);
      x0 = null;
    });
  }

  // ---------- Celular: tabelas viram cartões ----------
  // Cada célula ganha o nome da coluna (data-label); o CSS mostra "Coluna ........ valor" no celular.
  document.querySelectorAll('main table').forEach(function (tabela) {
    var cab = tabela.tHead && tabela.tHead.rows[0];
    if (!cab) return;
    var nomes = [];
    Array.prototype.forEach.call(cab.cells, function (th) {
      for (var i = 0; i < (th.colSpan || 1); i++) nomes.push(th.textContent.trim());
    });
    Array.prototype.forEach.call(tabela.tBodies, function (tb) {
      Array.prototype.forEach.call(tb.rows, function (tr) {
        var col = 0;
        Array.prototype.forEach.call(tr.cells, function (td) {
          if (nomes[col] && !td.hasAttribute('data-label')) td.setAttribute('data-label', nomes[col]);
          col += td.colSpan || 1;
        });
      });
    });
    // listas com 4+ colunas viram cartões; as menores continuam tabela
    if (!tabela.classList.contains('itens') && nomes.length >= 4) tabela.classList.add('em-cartoes');
  });
  // linhas novas nas tabelas de itens (botão "+ Adicionar") são cópias: já levam o data-label

  // ---------- Celular: filtros recolhidos atrás de um botão (menos rolagem até a lista) ----------
  if (window.matchMedia('(max-width: 800px)').matches) {
    document.querySelectorAll('main form.filtros').forEach(function (f) {
      var campos = f.querySelectorAll('select, input:not([type=search]):not([type=hidden])');
      if (campos.length < 1 || (campos.length < 2 && f.querySelector('input[type=search]'))) return;
      var ativos = Array.prototype.filter.call(f.querySelectorAll('select'), function (c) { return c.value; }).length;
      var bt = document.createElement('button');
      bt.type = 'button';
      bt.className = 'botao secundario filtros-alternar';
      bt.setAttribute('aria-expanded', 'false');
      bt.textContent = 'Filtros' + (ativos ? ' (' + ativos + ')' : '');
      bt.addEventListener('click', function () {
        var abrir = f.classList.toggle('recolhido') === false;
        bt.setAttribute('aria-expanded', abrir ? 'true' : 'false');
      });
      f.insertBefore(bt, f.firstChild);
      f.classList.add('recolhido');
    });
  }

  // ---------- Celular: campos de número com botões − e + (e atalhos +10 +50 +100 nos valores em R$) ----------
  // No computador fica o campo normal (com as setinhas do navegador).
  if (window.matchMedia('(max-width: 800px)').matches) {
    var casas = function (n) { var t = String(n); return t.indexOf('.') < 0 ? 0 : t.length - t.indexOf('.') - 1; };
    document.querySelectorAll('main .campo input[type=number]').forEach(function (campo) {
      if (campo.closest('.numero-passos') || campo.readOnly) return;
      var passoCampo = parseFloat(campo.step) || 1;
      var dinheiro = Math.abs(passoCampo - 0.01) < 1e-9;
      // + e − andam de 1 em 1 (ou do passo do campo, se for maior); kg com 3 casas anda de 0,5
      var passo = passoCampo >= 1 ? passoCampo : (passoCampo <= 0.001 ? 0.5 : 1);
      var dec = Math.max(casas(passoCampo), casas(passo));
      if (!campo.hasAttribute('inputmode')) campo.setAttribute('inputmode', passoCampo >= 1 ? 'numeric' : 'decimal');

      var caixa = document.createElement('div');
      caixa.className = 'numero-passos';
      var menos = document.createElement('button');
      var mais = document.createElement('button');
      menos.type = mais.type = 'button';
      menos.textContent = '−'; mais.textContent = '+';
      menos.setAttribute('aria-label', 'Diminuir'); mais.setAttribute('aria-label', 'Aumentar');
      menos.tabIndex = mais.tabIndex = -1;
      campo.parentNode.insertBefore(caixa, campo);
      caixa.appendChild(menos); caixa.appendChild(campo); caixa.appendChild(mais);

      function limites(v) {
        var min = campo.min !== '' ? parseFloat(campo.min) : -Infinity;
        var max = campo.max !== '' ? parseFloat(campo.max) : Infinity;
        return Math.min(max, Math.max(min, v));
      }
      function somar(delta) {
        var atual = parseFloat(String(campo.value).replace(',', '.')) || 0;
        var novo = limites(Math.round((atual + delta) * Math.pow(10, dec)) / Math.pow(10, dec));
        campo.value = novo.toFixed(dec);
        campo.dispatchEvent(new Event('input', { bubbles: true }));
        campo.dispatchEvent(new Event('change', { bubbles: true }));
        if (navigator.vibrate) { try { navigator.vibrate(4); } catch (e) {} }
        travar();
      }
      function travar() {
        var v = parseFloat(campo.value) || 0;
        menos.disabled = campo.min !== '' && v <= parseFloat(campo.min);
      }
      // segurar o botão repete (rápido para chegar em 25, 40...)
      [[menos, -1], [mais, 1]].forEach(function (par) {
        var botao = par[0], sinal = par[1], espera = null, repete = null;
        function parar() { clearTimeout(espera); clearInterval(repete); espera = repete = null; }
        botao.addEventListener('pointerdown', function (e) {
          e.preventDefault();
          somar(sinal * passo);
          espera = setTimeout(function () { repete = setInterval(function () { somar(sinal * passo); }, 90); }, 450);
        });
        ['pointerup', 'pointerleave', 'pointercancel'].forEach(function (ev) { botao.addEventListener(ev, parar); });
        botao.addEventListener('click', function (e) { if (e.detail === 0) somar(sinal * passo); });  // teclado/leitor de tela
      });
      campo.addEventListener('input', travar);
      travar();

      if (dinheiro) {
        var atalhos = document.createElement('div');
        atalhos.className = 'numero-atalhos';
        [10, 50, 100].forEach(function (n) {
          var b = document.createElement('button');
          b.type = 'button'; b.tabIndex = -1;
          b.textContent = '+' + n;
          b.setAttribute('aria-label', 'Somar ' + n + ' reais');
          b.addEventListener('click', function () { somar(n); });
          atalhos.appendChild(b);
        });
        var limpar = document.createElement('button');
        limpar.type = 'button'; limpar.tabIndex = -1; limpar.textContent = 'Zerar';
        limpar.addEventListener('click', function () { campo.value = ''; somar(0); campo.value = ''; travar(); });
        atalhos.appendChild(limpar);
        caixa.parentNode.insertBefore(atalhos, caixa.nextSibling);
      }
    });
  }

  // ---------- Murphy: avisa antes de sair de um formulário com alterações não salvas ----------
  var alterado = null;
  function formularioDeCadastro(form) {
    return form.method.toLowerCase() === 'post' && !form.classList.contains('inline') && form.querySelector('.acoes-form');
  }
  document.addEventListener('input', function (e) {
    var form = e.target.form;
    if (form && formularioDeCadastro(form)) alterado = form;
  });
  window.addEventListener('beforeunload', function (e) {
    if (alterado) { e.preventDefault(); e.returnValue = ''; }
  });

  // ---------- Doherty + Murphy: resposta imediata ao salvar e nada de envio em dobro ----------
  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (e.defaultPrevented) return;            // ex.: a pessoa cancelou o "Tem certeza?"
    if (form.dataset.enviando) { e.preventDefault(); return; }  // clique duplo
    if (form.method.toLowerCase() !== 'post') return;
    form.dataset.enviando = '1';
    if (alterado === form) alterado = null;    // está salvando: não precisa avisar ao sair
    var botao = e.submitter && e.submitter.classList.contains('botao') ? e.submitter
      : form.querySelector('button[type=submit].botao, .acoes-form button.botao');
    if (botao) {
      botao.classList.add('enviando');
      if (botao.textContent.trim() === 'Salvar') botao.lastChild.textContent = 'Salvando…';
    }
    // se a página não sair (ex.: o navegador bloqueou), libera de novo depois de alguns segundos
    setTimeout(function () {
      delete form.dataset.enviando;
      if (botao) { botao.classList.remove('enviando'); if (botao.textContent.trim() === 'Salvando…') botao.lastChild.textContent = 'Salvar'; }
    }, 8000);
  });
  // ao voltar pelo botão "voltar" do navegador, o botão não fica preso em "Salvando…"
  window.addEventListener('pageshow', function (e) {
    if (!e.persisted) return;
    document.querySelectorAll('form[data-enviando]').forEach(function (f) { delete f.dataset.enviando; });
    document.querySelectorAll('.botao.enviando').forEach(function (b) {
      b.classList.remove('enviando');
      if (b.textContent.trim() === 'Salvando…') b.lastChild.textContent = 'Salvar';
    });
  });
})();

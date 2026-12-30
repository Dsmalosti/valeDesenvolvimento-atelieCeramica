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

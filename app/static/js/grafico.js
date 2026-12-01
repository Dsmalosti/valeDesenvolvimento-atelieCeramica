// Dica (tooltip) dos gráficos de barras: mostra o mês, o total e cada origem ao passar o mouse ou tocar.
document.querySelectorAll('[data-grafico]').forEach(function (grafico) {
  const dica = grafico.querySelector('.dica-grafico');
  grafico.querySelectorAll('.barra').forEach(function (barra) {
    function mostrar(evento) {
      const linhas = (barra.dataset.detalhe || '').split('|').filter(Boolean)
        .map(l => `<div>${l}</div>`).join('');
      dica.innerHTML = `<strong>${barra.dataset.rotulo} · ${barra.dataset.total}</strong>${linhas}`;
      dica.hidden = false;
      const caixa = grafico.getBoundingClientRect();
      const x = (evento.clientX || caixa.left) - caixa.left;
      dica.style.left = Math.min(Math.max(x + 12, 0), caixa.width - dica.offsetWidth) + 'px';
      dica.style.top = '36px';
      barra.classList.add('ativa');
    }
    function esconder() { dica.hidden = true; barra.classList.remove('ativa'); }
    barra.addEventListener('mousemove', mostrar);
    barra.addEventListener('touchstart', e => mostrar(e.touches[0]), { passive: true });
    barra.addEventListener('mouseleave', esconder);
  });
});

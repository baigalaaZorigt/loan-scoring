// Формыг fetch-ээр илгээж, хуудас дахин ачаалалгүйгээр үр дүнг шинэчилнэ.
// JavaScript унтраалттай үед энгийн POST хэлбэрээр сервер талд ажиллана.

const CIRCUMFERENCE = 578.05;
const PROB_LABELS = ['approved', 'manual_review', 'rejected'];

const form = document.getElementById('score-form');
const button = form.querySelector('.submit-btn');
const card = document.getElementById('result-card');
const formError = document.getElementById('form-error');

function clearErrors() {
  formError.textContent = '';
  document.querySelectorAll('[data-error-for]').forEach((el) => {
    el.textContent = '';
    const input = document.getElementById(el.dataset.errorFor);
    if (input) input.classList.remove('invalid');
  });
}

function showErrors(errors) {
  Object.entries(errors).forEach(([field, message]) => {
    const slot = document.querySelector(`[data-error-for="${field}"]`);
    if (slot) slot.textContent = message;
    const input = document.getElementById(field);
    if (input) input.classList.add('invalid');
  });
}

function animateScore(target) {
  const el = document.getElementById('score-value');
  const start = performance.now();
  const duration = 900;

  function step(now) {
    const t = Math.min((now - start) / duration, 1);
    const eased = 1 - Math.pow(1 - t, 3);
    el.textContent = Math.round(target * eased);
    if (t < 1) requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
}

function render(result) {
  card.classList.remove('is-empty');
  card.classList.add('has-result');
  card.dataset.tone = result.decision.tone;

  const gauge = document.getElementById('gauge-value');
  gauge.style.strokeDashoffset = CIRCUMFERENCE * (1 - result.score / 1000);
  animateScore(result.score);

  document.getElementById('decision-label').textContent = result.decision.label;
  document.getElementById('decision-summary').textContent = result.decision.summary;

  PROB_LABELS.forEach((key) => {
    const row = document.querySelector(`[data-prob="${key}"]`);
    if (!row) return;
    const value = (result.probabilities[key] || 0) * 100;
    row.querySelector('b').textContent = `${value.toFixed(1)}%`;
    row.querySelector('.bar i').style.width = `${value}%`;
  });

  const set = (name, text) => {
    const el = document.querySelector(`[data-metric="${name}"]`);
    if (el) el.textContent = text;
  };
  set('ratio', `${result.metrics.amount_to_income_ratio}x`);
  set('dti', result.metrics.annual_dti);
  set('confidence', `${result.confidence}%`);
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  clearErrors();
  button.disabled = true;
  button.classList.add('loading');

  try {
    const response = await fetch('/api/score', {
      method: 'POST',
      body: new FormData(form),
    });
    const data = await response.json();

    if (!response.ok || !data.ok) {
      showErrors(data.errors || {});
      if (!data.errors) formError.textContent = 'Скор тооцоолоход алдаа гарлаа.';
      return;
    }
    render(data);
  } catch (error) {
    formError.textContent = 'Сервертэй холбогдож чадсангүй. Дахин оролдоно уу.';
  } finally {
    button.disabled = false;
    button.classList.remove('loading');
  }
});

// Сервер талаас рендерлэсэн үр дүн байвал хэмжүүрийг анимацитай эхлүүлнэ.
if (card.classList.contains('has-result')) {
  const initial = parseInt(document.getElementById('score-value').textContent, 10);
  if (!Number.isNaN(initial)) {
    const gauge = document.getElementById('gauge-value');
    gauge.style.strokeDashoffset = CIRCUMFERENCE;
    requestAnimationFrame(() => {
      gauge.style.strokeDashoffset = CIRCUMFERENCE * (1 - initial / 1000);
      animateScore(initial);
    });
  }
}

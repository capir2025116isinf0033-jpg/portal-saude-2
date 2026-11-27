// Botão de olho (exibir/ocultar senha)
document.querySelectorAll('.eye').forEach(btn => btn.addEventListener('click', () => {
  const campo = btn.previousElementSibling;
  const oculto = campo.type === 'password';
  campo.type = oculto ? 'text' : 'password';
  btn.textContent = oculto ? '🙈' : '👁';
}));

// Detector de Caps Lock: keydown, keyup e focus (e também mouse, para avisar
// antes do primeiro caractere ser digitado)
const caps = document.getElementById('caps');
const checaCaps = e => { if (caps && e.getModifierState) caps.hidden = !e.getModifierState('CapsLock'); };
['keydown', 'keyup', 'focus', 'focusin', 'mousemove', 'mousedown'].forEach(ev =>
  document.addEventListener(ev, checaCaps, true));

// Confirmação de senha
document.querySelectorAll('form[data-confirmar]').forEach(form => {
  const s = form.querySelector('[name=senha]'), c = form.querySelector('[name=confirmar]');
  const v = () => c.setCustomValidity(s.value !== c.value ? 'As senhas não conferem.' : '');
  s.addEventListener('input', v); c.addEventListener('input', v);
});

// Campo de código só aparece para a função admin
const sel = document.getElementById('funcao'), cod = document.getElementById('campo-codigo');
if (sel && cod) {
  const alterna = () => { cod.hidden = sel.value !== 'admin'; cod.querySelector('input').required = !cod.hidden; };
  sel.addEventListener('change', alterna); alterna();
}

// Limite de 2 MB na foto
const foto = document.getElementById('foto');
if (foto) foto.addEventListener('change', () => foto.setCustomValidity(
  foto.files[0] && foto.files[0].size > 2 * 1024 * 1024 ? 'A foto deve ter no máximo 2 MB.' : ''));

// Confirmação em ações destrutivas
document.querySelectorAll('form[data-confirm]').forEach(f => f.addEventListener('submit', e => {
  if (!confirm(f.dataset.confirm)) e.preventDefault();
}));

// Busca na tabela do painel admin
const busca = document.getElementById('busca');
if (busca) busca.addEventListener('input', () => {
  const q = busca.value.toLowerCase();
  document.querySelectorAll('#tabela tbody tr').forEach(tr => tr.hidden = !tr.textContent.toLowerCase().includes(q));
});

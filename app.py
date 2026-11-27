import json
import os
import re
import secrets
import threading
from datetime import datetime
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, abort, session, g, flash
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def carregar_env(caminho=os.path.join(BASE_DIR, ".env")):
    """Lê o arquivo .env (CHAVE=valor) sem depender de bibliotecas externas."""
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as f:
            for linha in f:
                linha = linha.strip()
                if linha and not linha.startswith("#") and "=" in linha:
                    chave, valor = linha.split("=", 1)
                    os.environ.setdefault(chave.strip(), valor.strip().strip("\"'"))


carregar_env()

app = Flask(__name__)
if not os.environ.get("SECRET_KEY"):
    print("AVISO: defina SECRET_KEY no arquivo .env (usando chave temporária).")
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(MAX_CONTENT_LENGTH=2 * 1024 * 1024, SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SAMESITE="Lax")

DB_PATH = os.environ.get("DATABASE_JSON", os.path.join(BASE_DIR, "data", "database.json"))
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")
AVATAR_PADRAO = "static/images/default_avatar.png"
EXT_OK = {"png", "jpg", "jpeg", "gif", "webp"}
FUNCOES = ("comum", "admin")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_lock = threading.RLock()

OPERACOES = {
    "soma": ("Soma", "+"),
    "subtracao": ("Subtração", "-"),
    "multiplicacao": ("Multiplicação", "×"),
    "divisao": ("Divisão", "÷"),
}
EQUIPE = ["Aluno Um", "Aluno Dois", "Aluno Três"]  # troque pelos nomes da sua equipe
METAS = ["Calcular o IMC mensalmente", "Praticar atividade física 3x por semana",
         "Manter uma alimentação balanceada"]
FAIXAS_GORDURA = {
    "m": [(5, "Essencial"), (13, "Atlético"), (17, "Fitness"), (24, "Aceitável")],
    "f": [(13, "Essencial"), (20, "Atlético"), (24, "Fitness"), (31, "Aceitável")],
}
RECOMENDACOES = {
    "Magreza": "Procure um nutricionista para avaliar sua alimentação e considere aumentar a ingestão calórica de forma saudável.",
    "Normal": "Mantenha uma alimentação equilibrada, hidrate-se e pratique atividade física regularmente.",
    "Sobrepeso": "Priorize alimentos naturais, reduza ultraprocessados e inclua exercícios aeróbicos e de força na rotina.",
    "Obesidade": "Busque acompanhamento médico e nutricional para montar um plano seguro de emagrecimento.",
}


# ───────────────────────── Persistência (data/database.json) ─────────────────────────
def ler_usuarios():
    with _lock, open(DB_PATH, encoding="utf-8") as f:
        return json.load(f)


def salvar_usuarios(usuarios):
    with _lock:
        tmp = DB_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(usuarios, f, ensure_ascii=False, indent=4)
        os.replace(tmp, DB_PATH)  # gravação atômica


def novo_registro(uid, nome, email, senha, funcao="comum", foto=AVATAR_PADRAO, **extras):
    return {
        "id": uid, "nome": nome, "email": email,
        "senha_hash": generate_password_hash(senha, method="pbkdf2:sha256"),
        "foto_perfil": foto,
        "data_cadastro": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "funcao": funcao, "excluido": False, **extras,
    }


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    if not os.path.exists(DB_PATH):
        email = os.environ.get("ADMIN_EMAIL", "admin@portal.com")
        senha = os.environ.get("ADMIN_PASSWORD", "admin123")
        salvar_usuarios([novo_registro(1, "Administrador", email, senha, "admin")])
        print(f"database.json criado. Admin padrão: {email} (troque a senha!)")


init_db()


def buscar(uid):
    return next((u for u in ler_usuarios() if u["id"] == uid), None)


def buscar_email(email, ignorar_id=None):
    return next((u for u in ler_usuarios()
                 if u["email"].lower() == email.lower() and u["id"] != ignorar_id), None)


def admins_ativos(usuarios):
    return [u for u in usuarios if u["funcao"] == "admin" and not u["excluido"]]


def publico(u):
    """Cópia do usuário sem o hash da senha."""
    return {k: v for k, v in u.items() if k != "senha_hash"}


def salvar_foto(arquivo, uid):
    if not arquivo or not arquivo.filename:
        return None
    ext = arquivo.filename.rsplit(".", 1)[-1].lower() if "." in arquivo.filename else ""
    if ext not in EXT_OK:
        raise ValueError("Formato de imagem inválido (use PNG, JPG, GIF ou WEBP).")
    for e in EXT_OK:
        antigo = os.path.join(UPLOAD_DIR, f"usuario_{uid}.{e}")
        if os.path.exists(antigo):
            os.remove(antigo)
    arquivo.save(os.path.join(UPLOAD_DIR, f"usuario_{uid}.{ext}"))
    return f"static/uploads/usuario_{uid}.{ext}"


def validar(f, uid=None, exigir_senha=True):
    erros = []
    nome = f.get("nome", "").strip()
    email = f.get("email", "").strip().lower()
    senha = f.get("senha", "")
    if len(nome) < 2:
        erros.append("Informe seu nome completo.")
    if not EMAIL_RE.match(email):
        erros.append("Informe um e-mail válido.")
    elif buscar_email(email, uid):
        erros.append("Este e-mail já está em uso.")
    if exigir_senha or senha:
        if len(senha) < 6:
            erros.append("A senha deve ter ao menos 6 caracteres.")
        elif senha != f.get("confirmar", ""):
            erros.append("As senhas não conferem.")
    extras = {}
    for campo, tipo in (("idade", int), ("peso", float), ("altura", float)):
        bruto = f.get(campo, "").strip().replace(",", ".")
        if not bruto:
            extras[campo] = None
            continue
        try:
            valor = tipo(bruto)
        except ValueError:
            valor = 0
        if valor <= 0:
            erros.append(f"Valor inválido em {campo}.")
            valor = None
        extras[campo] = valor
    extras["sexo"] = f.get("sexo") if f.get("sexo") in ("m", "f") else None
    return {"nome": nome, "email": email, "senha": senha, "extras": extras}, erros


def criar_usuario(f, arquivo, funcao):
    dados, erros = validar(f)
    if erros:
        return None, erros
    with _lock:
        usuarios = ler_usuarios()
        uid = max((u["id"] for u in usuarios), default=0) + 1
        try:
            foto = salvar_foto(arquivo, uid) or AVATAR_PADRAO
        except ValueError as e:
            return None, [str(e)]
        u = novo_registro(uid, dados["nome"], dados["email"], dados["senha"], funcao, foto, **dados["extras"])
        usuarios.append(u)
        salvar_usuarios(usuarios)
    return u, []


# ───────────────────────── Sessão, CSRF e controle de acesso ─────────────────────────
@app.before_request
def preparar():
    g.user = None
    if request.method == "POST":
        token = session.get("csrf", "")
        if not token or not secrets.compare_digest(token, request.form.get("csrf_token", "")):
            abort(400, "Sessão expirada ou formulário inválido. Volte e tente novamente.")
    uid = session.get("user_id")
    if uid:
        u = buscar(uid)
        if u and not u["excluido"]:
            g.user = u
            session["email"], session["funcao"] = u["email"], u["funcao"]
        else:
            session.clear()


@app.context_processor
def globais():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return {"csrf_token": lambda: session["csrf"]}


@app.template_filter("foto_url")
def foto_url(caminho):
    return url_for("static", filename=(caminho or AVATAR_PADRAO).removeprefix("static/"))


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            abort(401)
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            abort(401)
        if session.get("funcao") != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapper


ERROS = {
    400: ("⚠️", "HTTP 400: Requisição inválida", "Não foi possível concluir", "", "Voltar ao Início", "index"),
    401: ("🔒", "HTTP 401: NÃO AUTORIZADO", "Acesso Restrito",
          "Você precisa estar logado para acessar esta página. Por favor, autentique-se para continuar.",
          "Ir para o Login", "login"),
    403: ("🛡️", "HTTP 403 Forbidden", "Acesso Restrito a Administradores",
          "Sua conta não possui permissão de administrador para acessar esta área.", "Voltar para o Início", "index"),
    404: ("🔎", "HTTP 404: Não encontrado", "Página não encontrada", "O endereço acessado não existe.",
          "Voltar para o Início", "index"),
    413: ("📦", "HTTP 413: Arquivo muito grande", "Envio recusado", "O arquivo excede o limite de 2 MB.",
          "Voltar para o Início", "index"),
}


def pagina_erro(e):
    icone, titulo, sub, msg, botao, destino = ERROS[e.code]
    if e.code == 400:
        msg = e.description
    return render_template("erro.html", icone=icone, titulo=titulo, sub=sub, msg=msg,
                           botao=botao, destino=destino), e.code


for _codigo in ERROS:
    app.register_error_handler(_codigo, pagina_erro)


# ───────────────────────── Páginas públicas ─────────────────────────
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/about")
def about():
    recursos = [
        ("🧮", "Calculadora de IMC", "Descubra seu Índice de Massa Corporal em segundos."),
        ("⚖️", "Peso ideal", "Veja a faixa de peso saudável para a sua altura."),
        ("📊", "Gordura corporal", "Estimativa pela fórmula de Deurenberg."),
        ("➕", "Operações matemáticas", "Soma, subtração, multiplicação e divisão."),
    ]
    return render_template("about.html", equipe=EQUIPE, recursos=recursos)


# ───────────────────────── Autenticação e CRUD ─────────────────────────
@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("profile"))
    if request.method == "POST":
        f = request.form
        funcao = f.get("funcao", "comum") if f.get("funcao") in FUNCOES else "comum"
        codigo = os.environ.get("ADMIN_CODE", "")
        erros = []
        if funcao == "admin" and not (codigo and secrets.compare_digest(
                f.get("codigo_admin", "").encode(), codigo.encode())):
            erros.append("Código de administrador inválido.")
        u = None
        if not erros:
            u, erros = criar_usuario(f, request.files.get("foto"), funcao)
        if u:
            session.clear()
            session.update(user_id=u["id"], email=u["email"], funcao=u["funcao"])
            flash("Conta criada com sucesso!", "ok")
            return redirect(url_for("index"))
        for e in erros:
            flash(e, "erro")
        return render_template("register.html", form=f, admin_mode=False)
    return render_template("register.html", form={}, admin_mode=False)


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("index"))
    email = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        u = buscar_email(email)
        if u and check_password_hash(u["senha_hash"], senha):
            if u["excluido"]:
                flash("Esta conta foi desativada. Procure um administrador.", "erro")
            else:
                session.clear()
                session.update(user_id=u["id"], email=u["email"], funcao=u["funcao"])
                return redirect(url_for("index"))
        else:
            flash("E-mail ou senha incorretos. Tente novamente.", "erro")
    return render_template("login.html", email=email)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Você saiu da sua conta.", "ok")
    return redirect(url_for("login"))


@app.route("/profile")
@login_required
def profile():
    return render_template("profile.html", u=publico(g.user), metas=METAS)


def _editar(uid, admin):
    alvo = buscar(uid)
    if alvo is None:
        abort(404)
    valores = {k: ("" if v is None else v) for k, v in publico(alvo).items()}
    if request.method == "POST":
        f = request.form
        dados, erros = validar(f, uid=uid, exigir_senha=False)
        funcao = alvo["funcao"]
        if admin and f.get("funcao") in FUNCOES:
            funcao = f["funcao"]
        with _lock:
            usuarios = ler_usuarios()
            if (funcao != "admin" and alvo["funcao"] == "admin" and not alvo["excluido"]
                    and len(admins_ativos(usuarios)) <= 1):
                erros.append("Não é possível remover o último administrador.")
            if not erros:
                u = next(x for x in usuarios if x["id"] == uid)
                try:
                    foto = salvar_foto(request.files.get("foto"), uid)
                except ValueError as e:
                    erros.append(str(e))
                else:
                    u.update(nome=dados["nome"], email=dados["email"], funcao=funcao, **dados["extras"])
                    if foto:
                        u["foto_perfil"] = foto
                    if dados["senha"]:
                        u["senha_hash"] = generate_password_hash(dados["senha"], method="pbkdf2:sha256")
                    salvar_usuarios(usuarios)  # data_cadastro nunca é alterado
        if not erros:
            flash("Dados atualizados com sucesso.", "ok")
            return redirect(url_for("admin_dashboard" if admin else "profile"))
        for e in erros:
            flash(e, "erro")
        valores = f.to_dict()
        valores.setdefault("funcao", alvo["funcao"])
    return render_template("editar_usuario.html", alvo=publico(alvo), valores=valores, admin=admin)


@app.route("/usuario/editar", methods=["GET", "POST"])
@login_required
def editar_usuario():
    return _editar(g.user["id"], admin=False)


def _soft_delete(uid, excluir):
    with _lock:
        usuarios = ler_usuarios()
        alvo = next((u for u in usuarios if u["id"] == uid), None)
        if alvo is None:
            abort(404)
        if excluir and alvo["funcao"] == "admin" and not alvo["excluido"] and len(admins_ativos(usuarios)) <= 1:
            return False
        alvo["excluido"] = excluir
        salvar_usuarios(usuarios)
    return True


@app.route("/usuario/excluir", methods=["POST"])
@login_required
def excluir_conta():
    if not _soft_delete(g.user["id"], True):
        flash("Você é o último administrador ativo e não pode excluir a conta.", "erro")
        return redirect(url_for("editar_usuario"))
    session.clear()
    flash("Sua conta foi desativada.", "ok")
    return redirect(url_for("index"))


# ───────────────────────── Painel administrativo ─────────────────────────
@app.route("/admin")
@admin_required
def admin_dashboard():
    usuarios = ler_usuarios()
    hoje = datetime.now().strftime("%Y-%m-%d")
    stats = {
        "Total": len(usuarios),
        "Ativos": sum(not u["excluido"] for u in usuarios),
        "Excluídos": sum(u["excluido"] for u in usuarios),
        "Admins": len(admins_ativos(usuarios)),
        "Cadastros hoje": sum(u["data_cadastro"].startswith(hoje) for u in usuarios),
    }
    return render_template("admin_dashboard.html", usuarios=[publico(u) for u in usuarios], stats=stats)


@app.route("/admin/usuarios/novo", methods=["GET", "POST"])
@admin_required
def admin_novo():
    if request.method == "POST":
        f = request.form
        funcao = f.get("funcao") if f.get("funcao") in FUNCOES else "comum"
        u, erros = criar_usuario(f, request.files.get("foto"), funcao)
        if u:
            flash(f"Usuário {u['nome']} criado.", "ok")
            return redirect(url_for("admin_dashboard"))
        for e in erros:
            flash(e, "erro")
        return render_template("register.html", form=f, admin_mode=True)
    return render_template("register.html", form={}, admin_mode=True)


@app.route("/admin/usuarios/<int:uid>/editar", methods=["GET", "POST"])
@admin_required
def admin_editar(uid):
    return _editar(uid, admin=True)


@app.route("/admin/usuarios/<int:uid>/excluir", methods=["POST"])
@admin_required
def admin_excluir(uid):
    if not _soft_delete(uid, True):
        flash("Não é possível excluir o último administrador ativo.", "erro")
    elif uid == g.user["id"]:
        session.clear()
        flash("Sua conta foi desativada.", "ok")
        return redirect(url_for("index"))
    else:
        flash("Usuário excluído (exclusão lógica).", "ok")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/usuarios/<int:uid>/reativar", methods=["POST"])
@admin_required
def admin_reativar(uid):
    _soft_delete(uid, False)
    flash("Usuário reativado.", "ok")
    return redirect(url_for("admin_dashboard"))


# ───────────────────────── Calculadoras ─────────────────────────
def para_float(valor):
    try:
        return float(str(valor).replace(",", "."))
    except ValueError:
        abort(400, "Valor numérico inválido.")


def fmt(n):
    return f"{round(n, 6):g}"


def classificar_imc(imc):
    if imc < 18.5:
        return "Magreza", "azul"
    if imc < 25:
        return "Normal", "verde"
    if imc < 30:
        return "Sobrepeso", "amarelo"
    return "Obesidade", "vermelho"


def classificar_gordura(pct, sexo):
    for limite, nome in FAIXAS_GORDURA[sexo]:
        if pct <= limite:
            return nome
    return "Obesidade"


@app.route("/calcular", methods=["POST"])
def calcular():
    op = request.form.get("operacao", "soma")
    a = request.form.get("a", "0") or "0"
    b = request.form.get("b", "0") or "0"
    return redirect(url_for("math_result", op=op, a=a, b=b))


@app.route("/math/<op>/<a>/<b>")
def math_result(op, a, b):
    if op not in OPERACOES:
        abort(404)
    x, y = para_float(a), para_float(b)
    nome, simbolo = OPERACOES[op]
    resultado, erro = None, None
    if op == "soma":
        resultado = x + y
    elif op == "subtracao":
        resultado = x - y
    elif op == "multiplicacao":
        resultado = x * y
    elif y == 0:
        erro = "Não é possível dividir por zero."
    else:
        resultado = x / y
    return render_template(
        "math.html", nome=nome, simbolo=simbolo, a=fmt(x), b=fmt(y),
        resultado=None if resultado is None else fmt(resultado), erro=erro)


@app.route("/imc-form", methods=["POST"])
def imc_form():
    peso = request.form.get("peso", "").strip()
    altura = request.form.get("altura", "").strip()
    if not peso or not altura:
        return redirect(url_for("index"))
    return redirect(url_for("imc", peso=peso, altura=altura,
                            idade=request.form.get("idade") or None,
                            sexo=request.form.get("sexo") or None))


@app.route("/imc/<peso>/<altura>")
def imc(peso, altura):
    p, h = para_float(peso), para_float(altura)
    if p <= 0 or h <= 0:
        abort(400, "Peso e altura devem ser maiores que zero.")
    valor = p / (h ** 2)
    classe, cor = classificar_imc(valor)
    ctx = dict(
        peso=fmt(p), altura=fmt(h), imc=round(valor, 1), classe=classe, cor=cor,
        peso_min=round(18.5 * h * h, 1), peso_max=round(24.9 * h * h, 1),
        marcador=max(0, min(100, (valor - 15) / 25 * 100)),
        recomendacao=RECOMENDACOES[classe], gordura=None,
        idade=request.args.get("idade", ""), sexo=request.args.get("sexo", "m"),
    )
    idade = request.args.get("idade")
    if idade:
        s = 1 if ctx["sexo"] == "m" else 0
        pct = max(0, 1.20 * valor + 0.23 * para_float(idade) - 10.8 * s - 5.4)  # Deurenberg
        ctx["gordura"] = round(pct, 1)
        ctx["classe_gordura"] = classificar_gordura(pct, "m" if s else "f")
    return render_template("imc.html", **ctx)


if __name__ == "__main__":
    app.run(debug=True)

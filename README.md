# Portal Saúde & Bem-Estar

Aplicação web em Flask para cadastro de usuários, cálculos de saúde e administração de contas.

## Funcionalidades

- Cadastro, login e edição de perfil
- Upload de foto de perfil
- Calculadora de operações matemáticas
- Calculadora de IMC e peso ideal
- Estimativa de gordura corporal
- Área administrativa para criar, editar, desativar e reativar usuários
- Proteção básica com CSRF, hashes de senha e controle de sessão

## Tecnologias

- Python 3
- Flask
- HTML e CSS
- Persistência em arquivo JSON

## Pré-requisitos

- Python 3 instalado
- `pip` instalado

## Instalação

1. Crie e ative um ambiente virtual:

```bash
python -m venv venv
source venv/bin/activate
```

No Windows:

```bash
python -m venv venv
venv\Scripts\activate
```

2. Instale as dependências:

```bash
pip install -r requirements.txt
```

3. Configure o ambiente copiando o arquivo de exemplo:

```bash
cp env.example .env
```

Edite o arquivo `.env` e defina valores próprios para:

- `SECRET_KEY`: chave usada para assinar as sessões
- `ADMIN_EMAIL`: e-mail do administrador inicial
- `ADMIN_PASSWORD`: senha do administrador inicial
- `ADMIN_CODE`: código necessário para criar contas administrativas

Também é possível definir `DATABASE_JSON` para informar um caminho personalizado para o banco JSON.

## Executando a aplicação

```bash
flask --app app --debug run
```

Abra <http://127.0.0.1:5000>.

## Administrador padrão

Na primeira execução, quando `data/database.json` ainda não existe, é criado o administrador com os valores das variáveis de ambiente ou, se elas não forem definidas:

- E-mail: `admin@portal.com`
- Senha: `admin123`

Troque a senha padrão imediatamente após o primeiro acesso.

## Estrutura do projeto

```text
app.py                 Aplicação Flask, rotas e persistência
templates/             Templates HTML
static/                CSS, JavaScript e imagens
data/database.json     Banco de usuários em formato JSON
env.example            Exemplo de configuração
requirements.txt       Dependências Python
```

## Persistência e uploads

Os usuários são armazenados em `data/database.json`. As fotos enviadas são limitadas a 2 MB e salvas em `static/uploads/`. Alterações devem ser feitas com arquivos específicos, pois o diretório de uploads é ignorado pelo Git.

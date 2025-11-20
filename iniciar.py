# iniciar.py → só dar Ctrl + S e depois F5 (ou clique no Play)
from app import app, db

print("Criando/atualizando banco de dados...")
with app.app_context():
    db.create_all()
print("Banco de dados pronto!\n")

print("=" * 60)
print("     AGENDA RODANDO!")
print("     http://127.0.0.1:5000")
print("=" * 60)
print("Para parar: Ctrl + C no terminal\n")

app.run(debug=True, port=5000, use_reloader=False)
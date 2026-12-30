import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    # modo debug só no seu computador: mostra os erros com detalhes (nunca deixe ligado no servidor)
    app.run(debug=os.getenv("FLASK_DEBUG", "1") == "1")

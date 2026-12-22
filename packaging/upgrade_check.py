"""Prova di aggiornamento nel CI: dati scritti con la versione vecchia, riletti dopo la nuova.

python packaging/upgrade_check.py write|read PERCORSO/devhub.db
"""

import sqlite3
import sys

action, file = sys.argv[1:]
db = sqlite3.connect(file)
if action == "write":
    with db:
        db.execute("INSERT INTO project (id, path, name, score, confirmed, languages, description, "
                   "command, evidence, user_name, favorite) VALUES "
                   "(1, 'C:/x/a', 'a', 60, 1, '[]', '', '', '[]', 'Nome mio', 1)")
        db.execute("INSERT INTO profile (project_id, name, command, mode, approved) "
                   "VALUES (1, 'Avvio', 'npm start', 'managed', 'impronta')")
found = db.execute("SELECT user_name, favorite, approved FROM project JOIN profile "
                   "ON project_id = project.id").fetchall()
print(action, found, "schema", db.execute("PRAGMA user_version").fetchone()[0])
sys.exit(found != [("Nome mio", 1, "impronta")])

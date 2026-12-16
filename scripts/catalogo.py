"""Acesso SQLite, identidade das ocorrências e integração nativa com o Studio."""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import re
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pack(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(pack(value).encode("utf-8")).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def read_json(path):
    value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    require(isinstance(value, dict), f"Esperado um objeto JSON em {path}.")
    return value


def write_json(path, value, *, exclusive=False):
    dest = Path(path)
    require(dest.suffix.lower() == ".json", "A saída de dados deve ser um arquivo .json.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=dest.parent,
                                         prefix=dest.name + ".", suffix=".tmp", delete=False) as f:
            tmp = Path(f.name)
            json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        if exclusive:
            os.link(tmp, dest)  # Publica a primeira redação sem substituir um arquivo existente.
        else:
            os.replace(tmp, dest)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def open_db(path, write=False):
    uri = Path(path).resolve(strict=True).as_uri()
    conn = sqlite3.connect(uri + ("?mode=rw" if write else "?mode=ro"), uri=True,
                           timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def backup(source, target):
    dest = Path(target)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with closing(open_db(source)) as src:
        with dest.open("xb"):
            pass
        try:
            with closing(sqlite3.connect(dest)) as dst:
                src.backup(dst)
                require(dst.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "Cópia SQLite inválida.")
        except BaseException:
            dest.unlink(missing_ok=True)
            raise
    return {"copy": str(dest.resolve()), "integrity_check": "ok"}


def ident(name):
    require(isinstance(name, str) and re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name),
            f"Identificador de coluna/tabela inválido: {name!r}")
    return '"' + name + '"'


def table_exists(conn, name):
    return conn.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (name,)).fetchone() is not None


def install_ledger(conn):
    # Cada DDL participa da transação do lote. executescript faria COMMIT implícito.
    statements = (
        """CREATE TABLE IF NOT EXISTS ce_batches (
           project TEXT NOT NULL, id TEXT NOT NULL, scene TEXT NOT NULL, fingerprint TEXT NOT NULL,
           result TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(project,id))""",
        """CREATE TABLE IF NOT EXISTS ce_history (
           seq INTEGER PRIMARY KEY, project TEXT NOT NULL, scene TEXT NOT NULL, ref TEXT NOT NULL,
           batch TEXT NOT NULL, status TEXT NOT NULL, text TEXT, note TEXT, evidence TEXT,
           source_hash TEXT NOT NULL, native_after TEXT NOT NULL, previous TEXT NOT NULL,
           UNIQUE(project,batch,ref))""",
        "CREATE INDEX IF NOT EXISTS ce_history_target ON ce_history(project,scene,ref,seq)",
        """CREATE TABLE IF NOT EXISTS ce_memory (
           project TEXT PRIMARY KEY, data TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS ce_mqm (
           project TEXT NOT NULL, scene TEXT NOT NULL, issue_id TEXT NOT NULL, ref TEXT NOT NULL,
           report_hash TEXT NOT NULL, finding TEXT NOT NULL, resolution TEXT, created_at TEXT NOT NULL,
           PRIMARY KEY(project,scene,issue_id))""",
    )
    for statement in statements:
        conn.execute(statement)


class StudioTransaction:
    """O Studio solicita commit por linha. O dono do lote confirma após gravar o histórico."""
    def __init__(self, connection):
        self.connection = connection

    def execute(self, *args):
        return self.connection.execute(*args)

    def commit(self):
        require(self.connection.in_transaction, "A transação do Studio foi interrompida.")


class Catalog:
    optional_fields = ("support", "speaker", "addressee", "links", "duration", "kind", "locked",
                       "automatic", "draft", "approved", "status", "approval_hash")

    def __init__(self, conn, path, profile, studio_root=None):
        self.conn = conn
        self.profile = profile
        self.project = profile["project"]
        require(isinstance(self.project, str) and bool(self.project.strip()), "Informe project no perfil.")
        self.table = ident(profile["table"])
        require(not profile["table"].lower().startswith("ce_"), "Tabela reservada ao histórico editorial.")
        languages = profile.get("languages")
        require(isinstance(languages, dict) and all(isinstance(languages.get(k), str) and languages[k].strip()
                for k in ("primary", "runtime")), "Identifique os idiomas primary e runtime no perfil.")
        self.adapter = profile["adapter"]
        require(self.adapter in ("entries", "artonelico"), "Adaptador de catálogo desconhecido.")
        self.key = profile["key"]
        require(isinstance(self.key, list) and self.key and len(set(self.key)) == len(self.key),
                "O perfil exige colunas distintas de identidade.")
        self.fields = profile["columns"]
        for field in ("scene", "primary", "runtime", "order"):
            require(self.fields.get(field), f"Falta mapear {field}.")
        require(set(self.fields) <= set(self.optional_fields) | {"scene", "primary", "runtime", "order"},
                "Campo de perfil desconhecido.")
        self.observed = profile.get("watch_columns", [])
        required = [*self.key, *self.fields.values(), *self.observed]
        cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({self.table})")}
        for col in required:
            ident(col)
            require(col in cols, f"Coluna {col!r} ausente em {self.table}. Confira o perfil do jogo.")
        writable = {"approved", "draft", "status", "approval_hash"}
        destinations = [v for k, v in self.fields.items() if k in writable]
        protected = set(self.key) | {v for k, v in self.fields.items() if k not in writable}
        require(len(set(destinations)) == len(destinations) and not protected.intersection(destinations),
                "Destinos editoriais devem ser distintos das fontes, chaves e metadados de leitura.")
        if self.adapter == "artonelico":
            expected = {"primary": "original_jp", "support": "original", "runtime": "original",
                        "scene": "event_file", "approved": "reviewed", "draft": "translation",
                        "status": "review_status", "approval_hash": "reviewed_hash", "locked": "locked"}
            require(profile["table"] == "dialogues" and self.key == ["event_file", "entry_index"]
                    and all(self.fields.get(k) == v for k, v in expected.items()),
                    "Perfil incompatível com o adaptador nativo Ar tonelico.")
            for col in ("id","original_bytes","translated_bytes","size_ok","error","review_origin","reviewed_at"):
                require(col in cols, f"Coluna nativa {col!r} ausente.")
        self.select_cols = list(dict.fromkeys(required + (["id"] if self.adapter == "artonelico" else [])))
        self.projection = ", ".join(map(ident, self.select_cols))
        self.binding = digest([os.path.normcase(str(Path(path).resolve())), profile])
        self.studio_root = studio_root
        self._native = None

    def native(self):
        if self._native is None:
            require(self.studio_root, "Informe --studio-root com o código confiável do Studio de Ar tonelico.")
            root = Path(self.studio_root).resolve(strict=True)
            target = root / "artonelico_tool" / "project.py"
            require(target.is_file(), "O diretório informado não contém artonelico_tool/project.py.")
            sys.path.insert(0, str(root))
            try:
                module = importlib.import_module("artonelico_tool.project")
                require(Path(module.__file__).resolve() == target, "Outro Studio já foi carregado neste processo.")
                quality = importlib.import_module("artonelico_tool.quality")
                self._native = (module, quality.GAME_COMMAND_PATTERN)
            finally:
                sys.path.remove(str(root))
        return self._native

    def value(self, row, field, default=None):
        col = self.fields.get(field)
        return row[col] if col else default

    def ref(self, row):
        return [row[name] for name in self.key]

    def check_ref(self, ref):
        require(isinstance(ref, list) and len(ref) == len(self.key)
                and all(type(v) in (str, int) for v in ref), f"Chave de ocorrência inválida: {ref!r}")

    def scene_rows(self, scene, *, allow_empty=False):
        require(isinstance(scene, str) and scene.strip(), "Informe o identificador da cena.")
        order = ", ".join(map(ident, dict.fromkeys([self.fields["order"], *self.key])))
        sql = f"SELECT {self.projection} FROM {self.table} WHERE {ident(self.fields['scene'])}=? ORDER BY {order}"
        rows = [dict(r) for r in self.conn.execute(sql, (scene,))]
        require(rows or allow_empty, f"Cena não encontrada: {scene}.")
        refs = [self.ref(r) for r in rows]
        for ref in refs:
            self.check_ref(ref)
        require(len({pack(k) for k in refs}) == len(rows), "Chave ambígua dentro da cena.")
        return rows

    def where(self, ref, scene):
        self.check_ref(ref)
        names = [*self.key, self.fields["scene"]]
        return " AND ".join(f"{ident(k)}=?" for k in names), [*ref, scene]

    def linked(self, ref, scene=None):
        self.check_ref(ref)
        if scene is None:
            clause = " AND ".join(f"{ident(k)}=?" for k in self.key)
            values = ref
        else:
            clause, values = self.where(ref, scene)
        rows = self.conn.execute(f"SELECT {self.projection} FROM {self.table} WHERE {clause} LIMIT 2",
                                 values).fetchall()
        require(len(rows) == 1, f"Vínculo ausente ou ambíguo: {ref}.")
        return dict(rows[0])

    def source_hash(self, row):
        return digest([self.ref(row), [self.value(row, k) for k in
                       ("scene", "primary", "support", "runtime", "order", "speaker", "addressee", "kind", "links", "duration")]])

    def native_state(self, row):
        return {col: row[col] for col in self.select_cols}

    def eligible(self, row):
        kinds = self.profile.get("include_kinds")
        return not self.value(row, "locked") and (kinds is None or self.value(row, "kind") in kinds)

    def approved(self, row):
        text = self.value(row, "approved")
        if not text or not str(text).strip():
            return False
        if self.value(row, "status") not in self.profile.get("approved_states", ["approved"]):
            return False
        return "approval_hash" not in self.fields or self.value(row, "approval_hash") == hashlib.sha256(
            text.encode("utf-8")).hexdigest()

    def read_history(self, scene):
        if not table_exists(self.conn, "ce_history"):
            return {}
        rows = self.conn.execute(
            """SELECT h.* FROM ce_history h JOIN
               (SELECT max(seq) AS seq FROM ce_history WHERE project=? AND scene=? GROUP BY ref) last
               ON last.seq=h.seq""", (self.project, scene))
        return {r["ref"]: dict(r) for r in rows}

    def update_native(self, row, action, text):
        if action not in ("propose", "approve"):
            return
        # Uma alternativa editorial pode coexistir com uma aprovação ou um legado sem estado.
        if action == "propose":
            native_status = self.value(row, "status")
            marked_approved = native_status in self.profile.get("approved_states", ["approved"])
            preserved_final = self.value(row, "approved") and native_status != self.profile.get("draft_write_state", "draft")
            if marked_approved or preserved_final:
                return
        if self.adapter == "artonelico":
            native, _ = self.native()
            if action == "propose":
                native.save_text(self.conn, row["id"], row["translation"], text, commit=False)
            else:
                native.mark_reviewed(StudioTransaction(self.conn), row["id"], row["translation"],
                                     text, origin="curadoria-codex")
            return
        field = "draft" if action == "propose" else "approved"
        column = self.fields.get(field)
        if action == "propose" and not column:
            return
        require(column and self.fields.get("status"), "Configure o destino e o estado nativos para esta operação.")
        state = self.profile["approved_write_state"] if action == "approve" else self.profile.get("draft_write_state", "draft")
        if action == "approve":
            require(state in self.profile["approved_states"], "O estado de aprovação não é reconhecido no perfil.")
        updates = {column: text, self.fields["status"]: state}
        if self.fields.get("approval_hash"):
            updates[self.fields["approval_hash"]] = hashlib.sha256(text.encode("utf-8")).hexdigest() if action == "approve" else ""
        clause, values = self.where(self.ref(row), self.value(row, "scene"))
        sql = f"UPDATE {self.table} SET " + ", ".join(f"{ident(k)}=?" for k in updates) + " WHERE " + clause
        require(self.conn.execute(sql, [*updates.values(), *values]).rowcount == 1, "A gravação perdeu a identidade da linha.")

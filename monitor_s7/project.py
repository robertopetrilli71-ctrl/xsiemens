"""Project configuration. Only the mapping and polling interval belong on disk."""

import os
import tempfile
from dataclasses import dataclass, field
from ipaddress import IPv4Address
from pathlib import Path

import yaml

from .types import ACCESS, DB_BYTE_LIMIT, LENGTH_LIMITS, SIZES, Variable


@dataclass(frozen=True)
class Endpoint:
    ip: str
    port: int = 102
    rack: int = 0
    slot: int = 1

    @property
    def label(self) -> str:
        return self.ip if self.port == 102 else f"{self.ip}:{self.port}"

    @property
    def details(self) -> str:
        return f"{self.ip}:{self.port}  /  rack {self.rack}  /  slot {self.slot}"


@dataclass
class Block:
    number: int
    name: str = ""
    variables: list[Variable] = field(default_factory=list)


@dataclass
class Server:
    endpoint: Endpoint
    name: str = ""
    blocks: list[Block] = field(default_factory=list)


@dataclass(frozen=True)
class Binding:
    endpoint: Endpoint
    db: int
    var: Variable


@dataclass
class Project:
    interval: int = 500
    servers: list[Server] = field(default_factory=list)

    def bindings(self) -> list[Binding]:
        return [Binding(server.endpoint, db.number, var)
                for server in self.servers for db in server.blocks for var in db.variables]


def integer(value, low: int, high: int, label: str) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} deve essere un intero tra {low} e {high}.")
    return value


def validate_variable(var: Variable) -> None:
    if not isinstance(var.name, str) or not var.name.strip():
        raise ValueError("Inserire il nome della variabile.")
    if var.kind not in SIZES or var.access not in ACCESS:
        raise ValueError(f"Tipo o accesso non riconosciuto per «{var.name}».")
    if var.kind == "BOOL":
        integer(var.bit, 0, 7, "Il bit")
    elif var.bit is not None:
        raise ValueError("Il campo bit si applica al tipo BOOL.")
    if var.kind in LENGTH_LIMITS:
        integer(var.length, 1, LENGTH_LIMITS[var.kind], "La lunghezza")
    elif var.length is not None:
        raise ValueError("La lunghezza si applica ai tipi stringa.")
    integer(var.offset, 0, DB_BYTE_LIMIT - var.size, "L’offset byte")


def validate_endpoint(ep: Endpoint) -> None:
    try:
        IPv4Address(ep.ip)
    except ValueError as exc:
        raise ValueError("Inserire un indirizzo IPv4 valido.") from exc
    integer(ep.port, 1, 65535, "La porta TCP")
    integer(ep.rack, 0, 7, "Il rack")
    integer(ep.slot, 0, 31, "Lo slot")


def unique(values, label: str) -> None:
    seen = set()
    for value in values:
        if value in seen:
            raise ValueError(f"{label} duplicato: {value}.")
        seen.add(value)


def validate(project: Project) -> None:
    integer(project.interval, 1, 2_147_483_647, "L’intervallo di polling")
    unique((s.endpoint for s in project.servers), "Server")
    for server in project.servers:
        validate_endpoint(server.endpoint)
        unique((db.number for db in server.blocks), f"DB su {server.endpoint.label}")
        for db in server.blocks:
            integer(db.number, 1, 65535, "Il numero DB")
            unique((v.name.casefold() for v in db.variables), f"Nome di variabile in DB {db.number}")
            for var in db.variables:
                validate_variable(var)


class ProjectLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        self.flatten_mapping(node)
        keys = [self.construct_object(key) for key, _ in node.value]
        unique(keys, "Campo YAML")
        return super().construct_mapping(node, deep=deep)


def mapping(value, where, fields):
    if not isinstance(value, dict):
        raise TypeError(f"{where}: attesa una mappa YAML.")
    for key in value:
        if key not in fields:
            raise ValueError(f"{where}: campo sconosciuto «{key}».")
    return value


def items(value, key):
    seq = value.get(key, [])
    if not isinstance(seq, list):
        raise TypeError(f"«{key}» deve contenere un elenco.")
    return seq


def text_field(value, key, required=False):
    text = value.get(key, "")
    if not isinstance(text, str) or (required and not text.strip()):
        raise ValueError(f"Il campo «{key}» richiede un testo.")
    return text.strip()


def load_project(path: Path) -> Project:
    if path.suffix.lower() not in {".yaml", ".yml"}:
        raise ValueError("Scegliere un progetto YAML (.yaml o .yml).")
    try:
        data = yaml.load(path.read_text(encoding="utf-8-sig"), Loader=ProjectLoader)
        data = mapping(data, "Progetto", ("versione", "intervallo_polling_ms", "server"))
        if type(data.get("versione")) is not int or data["versione"] != 1:
            raise ValueError("La versione del formato deve essere 1.")
        project = Project(data.get("intervallo_polling_ms", 500))
        for item in items(data, "server"):
            s = mapping(item, "Server", ("nome", "ip", "porta", "rack", "slot", "blocchi_dati"))
            ep = Endpoint(text_field(s, "ip", True), s.get("porta", 102), s.get("rack", 0), s.get("slot", 1))
            server = Server(ep, text_field(s, "nome"))
            project.servers.append(server)
            for item in items(s, "blocchi_dati"):
                b = mapping(item, "Blocco dati", ("numero", "nome", "variabili"))
                db = Block(b["numero"], text_field(b, "nome"))
                server.blocks.append(db)
                for item in items(b, "variabili"):
                    v = mapping(item, "Variabile", ("nome", "tipo", "offset_byte", "accesso", "bit", "lunghezza_massima"))
                    db.variables.append(Variable(
                        text_field(v, "nome", True), text_field(v, "tipo", True).upper(), v["offset_byte"],
                        text_field(v, "accesso", True), v.get("bit"), v.get("lunghezza_massima"),
                    ))
        validate(project)
    except (yaml.YAMLError, KeyError, TypeError, RecursionError, UnicodeError) as exc:
        raise ValueError(f"Progetto YAML non valido. {exc}") from exc
    return project


def save_project(project: Project, path: Path) -> None:
    if path.suffix.lower() not in {".yaml", ".yml"}:
        raise ValueError("Il progetto richiede l’estensione .yaml o .yml.")
    validate(project)
    servers = []
    for server in project.servers:
        ep = server.endpoint
        blocks = []
        for db in server.blocks:
            variables = []
            for v in db.variables:
                entry = {"nome": v.name, "tipo": v.kind, "offset_byte": v.offset, "accesso": v.access}
                if v.bit is not None:
                    entry["bit"] = v.bit
                if v.length is not None:
                    entry["lunghezza_massima"] = v.length
                variables.append(entry)
            blocks.append({"numero": db.number, "nome": db.name, "variabili": variables})
        servers.append({"nome": server.name, "ip": ep.ip, "porta": ep.port, "rack": ep.rack,
                        "slot": ep.slot, "blocchi_dati": blocks})
    data = {"versione": 1, "intervallo_polling_ms": project.interval, "server": servers}
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent,
                                         prefix=f".{path.stem}.", suffix=".tmp", delete=False) as handle:
            temp_name = handle.name
            yaml.safe_dump(data, handle, allow_unicode=True, sort_keys=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if temp_name is not None:
            Path(temp_name).unlink(missing_ok=True)


"""Agenda de itens. O motor consulta a fila somente entre pescas."""
from idioma import tr

KEYS = "1234567890"
MAX_INTERVAL = 9999 * 60 + 59
MAX_LIMIT = 999999


def defaults():
    return {
        "rod": "1", "immediate": False, "equip_ms": 1000, "use_ms": 1000,
        "slots": {key: dict(enabled=False, interval=900, limit=0, used=0) for key in KEYS},
    }


def validate(config):
    def integer(value, minimum, maximum=None):
        return type(value) is int and value >= minimum and (maximum is None or value <= maximum)

    if (not isinstance(config, dict) or config.get("rod") not in tuple(KEYS)
            or type(config.get("immediate")) is not bool
            or not integer(config.get("equip_ms"), 50, 10000)
            or not integer(config.get("use_ms"), 50, 10000)
            or not isinstance(config.get("slots"), dict) or set(config["slots"]) != set(KEYS)):
        raise ValueError(tr("Confira a configuração da barra de itens."))
    for key, item in config["slots"].items():
        if (not isinstance(item, dict) or type(item.get("enabled")) is not bool
                or (key == config["rod"] and item["enabled"])
                or not integer(item.get("interval"), 1, MAX_INTERVAL)
                or not integer(item.get("used"), 0)
                or not integer(item.get("limit"), 0, MAX_LIMIT)):
            raise ValueError(tr("Confira o slot {}. O intervalo mínimo é 1 segundo.").format(key))


def validate_profiles(profiles, current):
    if not isinstance(profiles, dict) or not isinstance(current, str) or (current and current not in profiles):
        raise ValueError(tr("Perfil inválido."))
    names = {"manual"}
    for name, config in profiles.items():
        if not name or name != name.strip() or len(name) > 40 or not name.isprintable():
            raise ValueError(tr("Use um nome de 1 a 40 caracteres."))
        if name.casefold() in names:
            raise ValueError(tr("Já existe um perfil com esse nome."))
        names.add(name.casefold())
        validate(config)


def selected(cfg):
    # A agenda atualiza os contadores diretamente na lista ativa.
    name = cfg["hotbar_profile"]
    return cfg["hotbar_presets"][name] if name else cfg["hotbar"]


class Schedule:
    def __init__(self, config, now):
        validate(config)
        self.config = config
        self.due = {
            key: now if config["immediate"] else now + config["slots"][key]["interval"]
            for key in KEYS if key != config["rod"] and config["slots"][key]["enabled"]
        }

    def next_due(self, now, handled):
        for key, deadline in self.due.items():
            item = self.config["slots"][key]
            if key in handled or deadline > now:
                continue
            if not item["limit"] or item["used"] < item["limit"]:
                return key
        return None

    def record(self, key, now):
        item = self.config["slots"][key]
        item["used"] += 1
        # Atrasos de uma pesca longa não devem acumular doses.
        self.due[key] = now + item["interval"]

"""Menu "Usenet and indexers": add, change or remove one provider or indexer at a time,
make a backup the main provider, or set the Easynews account. Only the answers change here; the caller applies them like
"Change settings" (only the changed part is written)."""

from roadie import questions
from roadie.i18n import t
from roadie.ui import Prompter

ACTIONS = ["add_provider", "change_provider", "remove_provider", "make_primary",
           "add_indexer", "change_indexer", "remove_indexer", "easynews", "back"]


def _show(ui: Prompter, data: dict) -> None:
    ui.info(t("usenet.providers"))
    for p in data["usenet"]["providers"]:
        ui.hint(t("usenet.provider_line", host=p["host"], user=p["username"], role=t(f"usenet.role.{p['role']}")))
    ui.info(t("usenet.indexers"))
    for ix in data["indexers"]:
        ui.hint(t("usenet.indexer_line", name=ix["name"],
                  role=t("usenet.fallback") if ix.get("fallback") else t("usenet.main")))
    easynews = data.get("easynews")
    ui.info(t("usenet.easynews", value=easynews["username"] if easynews else t("review.none")))


def _pick(ui: Prompter, label: str, items: list[tuple[str, str]]) -> int | None:
    """Index of the picked item, None for Back."""
    choice = ui.choose(label, [(str(i), text) for i, (_, text) in enumerate(items)] + [("back", t("people.back"))])
    return None if choice == "back" else int(choice)


def _set_roles(providers: list[dict]) -> None:
    for i, p in enumerate(providers):
        p["role"] = "primary" if i == 0 else "backup"


def _ask_main(ui: Prompter, indexers: list[dict], ix: dict) -> None:
    """Main or fallback for one indexer; with a single indexer there are no roles."""
    if len(indexers) < 2:
        for other in indexers:
            other.pop("fallback", None)
        return
    limit = ix.get("daily_api_limit")
    default = not ix["fallback"] if "fallback" in ix else limit is None or limit >= 100
    ix["fallback"] = not ui.confirm(t("q.indexers.is_main", name=ix["name"]), default=default)
    for other in indexers:
        other.setdefault("fallback", False)
    if all(other["fallback"] for other in indexers):
        ui.warn(t("q.indexers.no_main"))
        ix["fallback"] = False


def manage(ui: Prompter, data: dict, checks) -> bool:
    """One action on `data` (answers with secrets). True when something changed."""
    providers, indexers = data["usenet"]["providers"], data["indexers"]
    ui.heading(t("usenet.heading"))
    _show(ui, data)
    action = ui.choose(t("usenet.what"), [(a, t(f"usenet.{a}" if a != "easynews" else "usenet.easynews_action"))
                                         for a in ACTIONS])
    if action == "back":
        return False

    if action == "add_provider":
        role = "backup" if providers else "primary"
        providers.append(questions.ask_provider(ui, checks, {}, role, providers))
        return True
    if action == "remove_provider" and len(providers) == 1:
        ui.warn(t("usenet.last_provider"))
        return False
    if action == "make_primary":  # swap main and backup without typing the logins again
        backups = [i for i, p in enumerate(providers) if p["role"] == "backup"]
        if not backups:
            ui.warn(t("usenet.no_backup"))
            return False
        i = _pick(ui, t("usenet.pick_provider"),
                  [(providers[j]["host"], f"{providers[j]['host']} ({providers[j]['username']})") for j in backups])
        if i is None:
            return False
        providers.insert(0, providers.pop(backups[i]))
        _set_roles(providers)
        return True
    if action == "remove_indexer" and len(indexers) == 1:
        ui.warn(t("usenet.last_indexer"))
        return False
    if action in ("change_provider", "remove_provider"):
        i = _pick(ui, t("usenet.pick_provider"), [(p["host"], f"{p['host']} ({p['username']})") for p in providers])
        if i is None:
            return False
        if action == "change_provider":
            providers[i] = questions.ask_provider(ui, checks, providers[i], providers[i]["role"],
                                                  providers[:i])
            return True
        if not ui.confirm(t("usenet.remove_q", name=providers[i]["host"]), default=False):
            return False
        del providers[i]
        _set_roles(providers)
        return True

    if action == "add_indexer":
        ix = questions.ask_indexer(ui, checks, {}, {x["name"].lower() for x in indexers})
        indexers.append(ix)
        _ask_main(ui, indexers, ix)
        return True
    if action in ("change_indexer", "remove_indexer"):
        i = _pick(ui, t("usenet.pick_indexer"), [(x["name"], x["name"]) for x in indexers])
        if i is None:
            return False
        if action == "change_indexer":
            old = indexers[i]
            ix = questions.ask_indexer(ui, checks, old, {x["name"].lower() for j, x in enumerate(indexers) if j != i})
            if "fallback" in old:
                ix["fallback"] = old["fallback"]
            indexers[i] = ix
            _ask_main(ui, indexers, ix)
            return True
        if not ui.confirm(t("usenet.remove_q", name=indexers[i]["name"]), default=False):
            return False
        del indexers[i]
        if len(indexers) == 1 or all(x.get("fallback") for x in indexers):
            for x in indexers:
                x["fallback"] = False
            if len(indexers) == 1:
                indexers[0].pop("fallback", None)
        return True

    before = data.get("easynews")  # easynews: prefilled with the current account
    data[questions.PREFILL] = True
    try:
        questions.ask_easynews(ui, data, checks)
    finally:
        data.pop(questions.PREFILL, None)
    return data.get("easynews") != before

"""Which maps this server offers its players (owner 2026-12-25). The BDW maps (data/bdw_maps.json) and the draft maps such as T2 (data/draft_maps.json) are not released: only a server with
DRAFT_MAPS=1 (the local dev server, develop; never production) names them, takes them for a new game or lets an admin choose them. The engine itself knows them everywhere, so a position with
such a map can always be read. To release the BDW maps: let `bdw_on` return True, and set `SHOW_BDW` in web/js/mapopts.js."""
from ark_nova import data
from ark_nova.engine import map_select


def bdw_on() -> bool:
    return data.drafts_on()


def map_options(options, bdw_maps: bool = False) -> dict:
    """`map_select.normalize`, without the map packs this server does not offer."""
    return {k: v for k, v in map_select.normalize(options, bdw_maps).items() if k not in ("bdw", "draft") or bdw_on()}


def bdw_maps() -> list:
    return list(data.bdw_maps()) if bdw_on() else []


def offered(map_id: str) -> bool:
    return bdw_on() or not (data.is_bdw_map(map_id) or data.is_draft_map(map_id))

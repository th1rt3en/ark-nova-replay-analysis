"""Runtime configuration, read from environment variables (Cloud Run friendly)."""
import os
import re
from dataclasses import dataclass


DEFAULT_BQ_TABLE = "freestyle-190711.ark_nova.all_games_stat"
DEFAULT_BQ_LOGS_TABLE = "freestyle-190711.ark_nova_processing.logs_archive_mapping"
DEFAULT_BQ_RAW_TABLE = "freestyle-190711.ark_nova.all_games_stat_raw"
DEFAULT_GCS_BUCKET = "temp-common-storage"


def _flag(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    bq_table: str = DEFAULT_BQ_TABLE  # indexed games, e.g. freestyle-190711.ark_nova.all_games_stat (table_id, player_id, map)
    bq_index_table: str = ""  # optional clustered copy of the stats columns the app reads (scripts/setup_table_index.py), e.g. freestyle-190711.ark_nova.table_index; empty = read the view
    bq_raw_table: str = DEFAULT_BQ_RAW_TABLE  # the view's source table: a table missing from the index copy is first looked for here (its table_id column only, ~60 MB) before the view (~625 MB); empty = straight to the view
    bq_logs_table: str = DEFAULT_BQ_LOGS_TABLE  # e.g. freestyle-190711.ark_nova_processing.logs_archive_mapping (table_id, file_name)
    gcs_bucket: str = DEFAULT_GCS_BUCKET  # raw BGA logs, e.g. temp-common-storage
    rate_limit_enabled: bool = False  # hook exists but nothing is limited yet
    rate_limit_per_minute: int = 60
    bq_scavenging_table: str = ""  # the games a random Scavenging search picks from (scripts/setup_scavenging_index.py), e.g. freestyle-190711.ark_nova.scavenging_index; empty = no random search, only table ids
    cache_mb: int = 256  # memory kept for raw logs and built replays (the rest of what was read stays in files)
    cache_dir: str = ""  # where the files go; empty = a folder in the temp directory ("off" on Cloud Run, whose /tmp is memory: the instance's 1 GiB), "off" = no files
    cache_disk_mb: int = 2048  # the most the files may take (the least recently used go first)
    live_keeper_url: str = ""  # the Cloudflare Worker of the live games (cloudflare/); empty = the live game routes are off
    internal_secret: str = ""  # signs the calls to it (the Worker's INTERNAL_SECRET)
    live_bq_project: str = "freestyle-190711"  # the registry of the live tables (docs/live_game_plan.md 9.2): dataset ark_nova_engine, table live_table_events, view live_tables
    live_bq_dataset: str = "ark_nova_engine"
    turnstile_site_key: str = ""  # Cloudflare Turnstile on the signup form (empty = no check)
    turnstile_secret: str = ""
    store_backend: str = ""  # "d1": the accounts and the mini games live in Cloudflare D1 through the Worker (LIVE_KEEPER_URL + INTERNAL_SECRET); empty: see ACCOUNTS_DB / MINIGAMES_DB
    accounts_db: str = ""  # a SQLite file for the accounts; empty = the accounts are off (an in-memory store would lose every account on a restart; the production store is D1)
    bga_seed_table: str = "freestyle-190711.ark_nova.bga_player_elo"  # the BGA players and their latest Elo (scripts/setup_bga_player_elo.py)
    allowed_origins: str = "https://ark-nova.pages.dev,https://develop.ark-nova.pages.dev,https://emufriends.pet,https://www.emufriends.pet,https://engine.emufriends.pet"  # sites whose browsers may post to /api/auth (besides the request's own host); also the sites the email links and Google's redirect may point to
    discord_results_webhook: str = ""  # a secret: where the results of finished tournament series are posted (DISCORD_RESULTS_WEBHOOK, tournaments/discord.py); empty = nowhere
    public_url: str = ""  # the site of the email links when a request does not come from one of ALLOWED_ORIGINS (PUBLIC_URL, e.g. https://emufriends.pet)
    mail_backend: str = ""  # the account emails (docs/email_sso_plan.md): "cloudflare" (the Worker's send_email binding, needs LIVE_KEEPER_URL + INTERNAL_SECRET), "file:<folder>" (dev), "" = off
    mail_from: str = "no-reply@emufriends.pet"  # the sender (allowed in the Worker's send_email binding)
    google_client_id: str = ""  # Continue with Google (an OAuth client of type "Web application"); both empty = no Google button
    google_client_secret: str = ""
    auth_secret: str = ""  # signs the short cookies of the Google sign-in; empty = derived from INTERNAL_SECRET (and random per process without it)
    avatar_checks_per_month: int = 0  # profile pictures that Google's SafeSearch looks at per month (accounts/imagecheck.py), 0 = none; the first 1,000 a month are free for the whole billing account, so keep the sum of all servers below that (AVATAR_CHECKS_PER_MONTH)
    minigames_db: str = ""  # a SQLite file for the mini games' puzzles and submissions; empty = in memory (lost on restart: the production store is D1, written with the accounts)
    disabled_features: frozenset = frozenset()  # features switched off for the public ("live", "accounts", "minigames", "sandbox"): their routes answer coming soon (DISABLED_FEATURES)
    live_gcs_bucket: str = "temp-common-storage"  # where the records of finished / conceded games go (live/<yyyy>/<mm>/E12.json.gz); empty = nothing is exported and the keeper keeps the tables
    upload_gcs_bucket: str = ""  # logs the extension uploads are kept here as all_games_logs/<table>.txt (storage/contributions.py); empty = not kept
    replay_gcs_bucket: str = ""  # built replays kept as replay_cache/<replay version>/<name>.json.gz (storage/replays.py); default the fork bucket, "off" = none
    fork_gcs_bucket: str = ""  # forks that players export as replays are kept here as forks/<table>/<n>.json.gz (storage/forks.py); empty, or "fork_export" in DISABLED_FEATURES (production, owner 2026-12-06), = exporting a fork is switched off
    live_modes: frozenset = frozenset()  # the game modes a player may start (a table by link or a lobby), e.g. {"ark960"} on production (owner 2026-12-20); empty = every mode (LIVE_MODES, commas or spaces; a tournament's games are not limited)
    custom_map_lobbies: bool = False  # the game mode Custom map in a lobby (the host's saved map); off until the saved maps are released (owner 2026-12-15): a lobby of that mode is refused like an unknown mode (CUSTOM_MAP_LOBBIES=1)
    fork_export_daily_limit: int = 20  # forks one player (the account, else the address) may export per day (UTC), counted in the bucket: fork_quota/<day>/<hash of the player> (FORK_EXPORT_DAILY_LIMIT; 0 = no limit)
    upload_bq_table: str = ""  # and their three base projects go to this table (table_id, base_0..2, created_at), e.g. freestyle-190711.ark_nova.base_projects_appendix

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            bq_table=os.environ.get("BQ_TABLE", DEFAULT_BQ_TABLE),
            bq_index_table=os.environ.get("BQ_INDEX_TABLE", ""),
            bq_raw_table=os.environ.get("BQ_RAW_TABLE", DEFAULT_BQ_RAW_TABLE),
            bq_logs_table=os.environ.get("BQ_LOGS_TABLE", DEFAULT_BQ_LOGS_TABLE),
            gcs_bucket=os.environ.get("GCS_BUCKET", DEFAULT_GCS_BUCKET),
            rate_limit_enabled=_flag("RATE_LIMIT_ENABLED", False),
            rate_limit_per_minute=int(os.environ.get("RATE_LIMIT_PER_MINUTE", "60")),
            bq_scavenging_table=os.environ.get("BQ_SCAVENGING_TABLE", ""),
            cache_mb=int(os.environ.get("CACHE_MB", "256")),
            cache_dir=os.environ.get("CACHE_DIR", "off" if os.environ.get("K_SERVICE") else ""),
            cache_disk_mb=int(os.environ.get("CACHE_DISK_MB", "2048")),
            live_keeper_url=os.environ.get("LIVE_KEEPER_URL", ""),
            internal_secret=os.environ.get("INTERNAL_SECRET", ""),
            live_bq_project=os.environ.get("LIVE_BQ_PROJECT", "freestyle-190711"),
            live_bq_dataset=os.environ.get("LIVE_BQ_DATASET", "ark_nova_engine"),
            live_gcs_bucket=os.environ.get("LIVE_GCS_BUCKET", "temp-common-storage"),
            upload_gcs_bucket=os.environ.get("UPLOAD_GCS_BUCKET", ""),
            upload_bq_table=os.environ.get("UPLOAD_BQ_TABLE", ""),
            fork_gcs_bucket=os.environ.get("FORK_GCS_BUCKET", ""),
            replay_gcs_bucket=os.environ.get("REPLAY_GCS_BUCKET", "") or os.environ.get("FORK_GCS_BUCKET", ""),
            live_modes=frozenset(x for x in re.split(r"[,\s]+", os.environ.get("LIVE_MODES", "").strip()) if x),
            custom_map_lobbies=os.environ.get("CUSTOM_MAP_LOBBIES", "").strip().lower() in ("1", "true", "yes"),
            fork_export_daily_limit=int(os.environ.get("FORK_EXPORT_DAILY_LIMIT", "20")),
            turnstile_site_key=os.environ.get("TURNSTILE_SITE_KEY", ""),
            turnstile_secret=os.environ.get("TURNSTILE_SECRET", ""),
            store_backend=os.environ.get("STORE_BACKEND", "").strip().lower(),
            accounts_db=os.environ.get("ACCOUNTS_DB", ""),
            bga_seed_table=os.environ.get("BGA_SEED_TABLE", "freestyle-190711.ark_nova.bga_player_elo"),
            allowed_origins=os.environ.get("ALLOWED_ORIGINS", "https://ark-nova.pages.dev,https://develop.ark-nova.pages.dev,https://emufriends.pet,https://www.emufriends.pet,https://engine.emufriends.pet"),
            discord_results_webhook=os.environ.get("DISCORD_RESULTS_WEBHOOK", ""),
            public_url=os.environ.get("PUBLIC_URL", ""),
            mail_backend=os.environ.get("MAIL_BACKEND", "").strip(),
            mail_from=os.environ.get("MAIL_FROM", "no-reply@emufriends.pet"),
            google_client_id=os.environ.get("GOOGLE_CLIENT_ID", ""),
            google_client_secret=os.environ.get("GOOGLE_CLIENT_SECRET", ""),
            auth_secret=os.environ.get("AUTH_SECRET", ""),
            avatar_checks_per_month=int(os.environ.get("AVATAR_CHECKS_PER_MONTH", "0") or 0),
            minigames_db=os.environ.get("MINIGAMES_DB", ""),
            disabled_features=frozenset(x.lower() for x in re.split(r"[,\s]+", os.environ.get("DISABLED_FEATURES", "")) if x),          # (commas or spaces: gcloud stores a comma list with spaces)
        )

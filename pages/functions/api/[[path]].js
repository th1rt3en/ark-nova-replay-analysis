// Pages Function: every /api/* request goes to Cloud Run; everything else on this site is static files served by Pages.
// Env var CLOUD_RUN_URL (Pages project settings) is the service URL.
export async function onRequest({ request, env }) {
    if (!env.CLOUD_RUN_URL) {
        return new Response(JSON.stringify({ status: "error", message: "the API is not configured" }), { status: 502, headers: { "Content-Type": "application/json" } });
    }
    const url = new URL(request.url);
    const init = {};
    if (request.method === "GET" && /^\/api\/(minigames\/[a-z_]+\/leaderboard|leaderboard\/ratings)$/.test(url.pathname) && !url.searchParams.has("_")) init.cf = { cacheEverything: true, cacheTtl: 60 };       // a leaderboard is the same for everybody: the edge keeps it a minute
    else if (request.method === "GET" && /^\/api\/tables\/\d+\/replay$/.test(url.pathname)) init.cf = { cacheEverything: true };     // a replay: the edge keeps what the server marks public (s-maxage, the full replay of a finished game) and nothing else
    return fetch(new Request(env.CLOUD_RUN_URL.replace(/\/$/, "") + url.pathname + url.search, request), init);
}

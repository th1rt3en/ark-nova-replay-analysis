// The bindings of wrangler.jsonc (and the secret), also for `import { env } from "cloudflare:workers"`.
declare namespace Cloudflare {
    interface Env {
        TABLE: DurableObjectNamespace<import("./table").Table>;
        COUNTER: DurableObjectNamespace<import("./counter").Counter>;
        LOBBIES: DurableObjectNamespace<import("./lobbies").Lobbies>;
        CHAT: DurableObjectNamespace<import("./chat").Chat>;
        PRESENCE: DurableObjectNamespace<import("./presence").Presence>;
        DB: D1Database;
        EMAIL?: SendEmail;                                                           // the account emails (src/mail.ts); missing = the mail route answers 503
        INTERNAL_SECRET: string;
        CLOUD_RUN_URL: string;
        TEST_MIGRATIONS: import("cloudflare:test").D1Migration[];                  // set by vitest.config.ts only
    }
}
interface Env extends Cloudflare.Env {}

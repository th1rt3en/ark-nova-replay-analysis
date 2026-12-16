import { env, exports } from "cloudflare:workers";
import { describe, expect, it } from "vitest";
import { sign } from "../src/auth";
import { sendMail } from "../src/mail";

const mail = { to: "ann@example.test", from: { email: "no-reply@emufriends.pet", name: "Park Nova" }, subject: "Confirm", text: "t", html: "<p>h</p>" };

describe("the account emails", () => {
    it("are sent with the binding as Cloudflare's object", async () => {
        const sent: any[] = [];
        const res = await sendMail({ send: async (m: any) => { sent.push(m); return { messageId: "m1" }; } } as any, mail);
        expect(res.status).toBe(202);
        expect(await res.json()).toEqual({ status: "ok", id: "m1" });
        expect(sent).toEqual([mail]);
    });

    it("refuse a bad request, say when there is no binding, and pass on the provider's code", async () => {
        const ok = { send: async () => ({ messageId: "x" }) } as any;
        expect((await sendMail(ok, { ...mail, to: "not an address" })).status).toBe(422);
        expect((await sendMail(ok, { ...mail, subject: "" })).status).toBe(422);
        expect((await sendMail(ok, null)).status).toBe(422);
        expect((await sendMail(undefined, mail)).status).toBe(503);
        const refused = await sendMail({ send: async () => { throw Object.assign(new Error("plan"), { code: "E_RECIPIENT_PLAN_RESTRICTED" }); } } as any, mail);
        expect(refused.status).toBe(502);
        expect(((await refused.json()) as any).code).toBe("E_RECIPIENT_PLAN_RESTRICTED");
    });

    it("need the signature on the route", async () => {
        const path = "/internal/mail/send", body = JSON.stringify(mail);
        const f = (init: RequestInit) => (exports as any).default.fetch(new Request("http://live" + path, init));
        expect((await f({ method: "POST", body })).status).toBe(403);
        expect((await f({ method: "GET" })).status).toBe(405);
        const signed = await f({ method: "POST", body, headers: await sign("test-secret", "POST", path, body) });
        expect([202, 502, 503]).toContain(signed.status);                       // signed: it reaches the binding (none, or a local stand-in, in the test runtime)
        void env;
    });
});

// The account emails (docs/email_sso_plan.md): Cloud Run asks, signed, and the Worker sends with its `send_email` binding (Cloudflare Email Service), so Cloud Run holds no email key.
// The binding only sends from the addresses allowed in wrangler.jsonc (`allowed_sender_addresses`); the domain must be onboarded in Email Service (Compute > Email Service > Email Sending).

type Address = string | { email: string; name: string };
interface MailRequest { to: string; from: Address; subject: string; text: string; html: string }

const EMAIL = /^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,63}$/;

function check(m: any): MailRequest | null {
    if (!m || typeof m !== "object") return null;
    const from = m.from;
    const fromOk = typeof from === "string" ? EMAIL.test(from) : from && typeof from.email === "string" && EMAIL.test(from.email) && typeof from.name === "string";
    if (typeof m.to !== "string" || !EMAIL.test(m.to) || !fromOk) return null;
    if (typeof m.subject !== "string" || !m.subject || m.subject.length > 200) return null;
    if (typeof m.text !== "string" || typeof m.html !== "string" || m.text.length + m.html.length > 100_000) return null;
    return { to: m.to, from, subject: m.subject, text: m.text, html: m.html };
}

/** One email; the caller has already checked the signature. 202 when Cloudflare took it, 422 for a bad request, 502 with the provider's code when it refused. */
export async function sendMail(binding: SendEmail | undefined, body: unknown): Promise<Response> {
    if (!binding) return Response.json({ status: "error", code: "no_binding", message: "email sending is not configured" }, { status: 503 });
    const m = check(body);
    if (!m) return Response.json({ status: "error", code: "bad_mail", message: "to, from, subject, text and html are needed" }, { status: 422 });
    try {
        const out = await (binding as any).send(m);
        return Response.json({ status: "ok", id: out?.messageId ?? "" }, { status: 202 });
    } catch (e) {
        const code = (e as any)?.code ?? (e instanceof TypeError ? "type_error" : "unknown");
        return Response.json({ status: "error", code, message: String((e as Error)?.message ?? e) }, { status: 502 });
    }
}

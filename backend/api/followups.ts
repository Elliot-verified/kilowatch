import { createHash } from "node:crypto";
import { route, body } from "../lib/http.js";
import { followups } from "../lib/store.js";
import { ValidationError } from "../lib/validate.js";
import type { FollowUpContext } from "../lib/types.js";

/** The sentence shown next to the checkbox on the Fee Check page. Stored with each record. */
const CONSENT_TEXT = "Yes, email me about this fee check.";
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const VERDICTS = new Set(["below", "typical", "above", "well_above"]);
const MAX_BODY_CHARS = 4000;

function cleanContext(input: any): FollowUpContext {
  const out: FollowUpContext = {};
  if (!input || typeof input !== "object") return out;
  if (typeof input.query === "string" && input.query.length <= 500) out.query = input.query;
  if (typeof input.verdict === "string" && VERDICTS.has(input.verdict)) out.verdict = input.verdict;
  for (const key of ["fee", "typical", "lo", "hi", "yearTypical"] as const) {
    const value = input[key];
    if (typeof value === "number" && Number.isFinite(value) && value >= 0 && value < 1e6) out[key] = value;
  }
  return out;
}

/**
 * POST /api/followups  { email, consent: true, context? }
 *
 * The Fee Check page's optional "Keep me posted" form. Stores the email with the consent given
 * and what the person was looking at, so the team can follow up by hand. The record is keyed by
 * the email, so submitting again updates it. Nothing is emailed from here.
 */
export default route({
  async POST(req, res) {
    const b = body(req);
    if (JSON.stringify(b).length > MAX_BODY_CHARS) throw new ValidationError("That request is too large.");
    const email = String(b.email ?? "").trim().toLowerCase();
    if (email.length > 254 || !EMAIL.test(email)) throw new ValidationError("Enter a valid email address.");
    if (b.consent !== true) throw new ValidationError("Tick the box to agree to be emailed.");

    const id = createHash("sha256").update(email).digest("hex").slice(0, 32);
    const now = new Date().toISOString();
    const existing = await followups.get(id);
    await followups.save({
      id, email, consent: true, consentText: CONSENT_TEXT,
      createdAt: existing?.createdAt ?? now, updatedAt: now,
      context: cleanContext(b.context),
    });
    res.status(200).json({ ok: true });
  },
});

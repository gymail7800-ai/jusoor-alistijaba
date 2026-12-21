import {
  parsePublicRegistrationInput,
  RegistrationValidationError,
} from "./validation.ts";

const validPayload = () => ({
  head_name: "أسرة تجريبية",
  phone: "+967 770-123-456",
  governorate: "مأرب",
  district: "مدينة مأرب",
  camp: "مخيم تجريبي",
  males_count: 2,
  females_count: 3,
  children_under5: 1,
  housing_type: "خيمة",
  priority_level: "متوسطة",
  informed_consent: true,
  whatsapp_number: "770123456",
  whatsapp_consent: false,
});

function rejects(payload: unknown): boolean {
  try {
    parsePublicRegistrationInput(payload);
    return false;
  } catch (error) {
    return error instanceof RegistrationValidationError;
  }
}

Deno.test("normalizes phone digits and preserves explicit WhatsApp refusal", () => {
  const result = parsePublicRegistrationInput(validPayload());
  if (result.phone !== "967770123456") throw new Error("phone normalization failed");
  if (result.whatsapp_consent !== false) throw new Error("explicit refusal was not preserved");
});

Deno.test("does not infer WhatsApp consent when the field is omitted", () => {
  const payload = validPayload();
  delete (payload as Partial<typeof payload>).whatsapp_consent;
  const result = parsePublicRegistrationInput(payload);
  if (result.whatsapp_consent !== false) throw new Error("missing consent must remain false");
});

Deno.test("rejects unknown fields including client-controlled lifecycle fields", () => {
  if (!rejects({ ...validPayload(), status: "active", registered_by: "admin" })) {
    throw new Error("unknown privileged fields must be rejected");
  }
});

Deno.test("requires affirmative general processing consent", () => {
  if (!rejects({ ...validPayload(), informed_consent: false })) {
    throw new Error("missing general consent must be rejected");
  }
});

Deno.test("rejects unsupported governorates and select values", () => {
  if (!rejects({ ...validPayload(), governorate: "غير معروفة" })) throw new Error("invalid governorate accepted");
  if (!rejects({ ...validPayload(), housing_type: "خيار غير معتمد" })) throw new Error("invalid housing type accepted");
  if (!rejects({ ...validPayload(), priority_level: "طارئة" })) throw new Error("invalid priority accepted");
});

Deno.test("rejects negative, fractional, and non-numeric counts", () => {
  if (!rejects({ ...validPayload(), males_count: -1 })) throw new Error("negative count accepted");
  if (!rejects({ ...validPayload(), females_count: 1.5 })) throw new Error("fractional count accepted");
  if (!rejects({ ...validPayload(), children_under5: "2" })) throw new Error("string count accepted");
});

Deno.test("rejects malformed WhatsApp values and contact fields", () => {
  if (!rejects({ ...validPayload(), whatsapp_number: "123" })) throw new Error("bad WhatsApp number accepted");
  if (!rejects({ ...validPayload(), phone: "abc-1234567" })) throw new Error("bad phone accepted");
});

Deno.test("rejects malformed bodies and overlong fields", () => {
  if (!rejects(null)) throw new Error("null body accepted");
  if (!rejects({ ...validPayload(), head_name: "ن".repeat(121) })) throw new Error("long name accepted");
});

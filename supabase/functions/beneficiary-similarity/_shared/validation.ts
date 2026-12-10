export type SimilarityInput = {
  phone: string | null;
  name: string | null;
  camp: string | null;
};

export class InputValidationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "InputValidationError";
  }
}

function optionalText(value: unknown, field: string, maxLength: number): string | null {
  if (value === undefined || value === null || value === "") return null;
  if (typeof value !== "string") {
    throw new InputValidationError(`${field} must be text`);
  }
  const normalized = value.trim().replace(/\s+/g, " ");
  if (normalized.length > maxLength) {
    throw new InputValidationError(`${field} is too long`);
  }
  return normalized || null;
}

export function parseSimilarityInput(value: unknown): SimilarityInput {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new InputValidationError("Request body must be a JSON object");
  }

  const body = value as Record<string, unknown>;
  const allowedFields = new Set(["phone", "name", "camp"]);
  if (Object.keys(body).some((key) => !allowedFields.has(key))) {
    throw new InputValidationError("Request contains unsupported fields");
  }
  const rawPhone = optionalText(body.phone, "phone", 32);
  const name = optionalText(body.name, "name", 120);
  const camp = optionalText(body.camp, "camp", 160);

  if (rawPhone && !/^[+0-9()\s.-]+$/.test(rawPhone)) {
    throw new InputValidationError("phone contains unsupported characters");
  }
  const phoneDigits = rawPhone ? rawPhone.replace(/\D/g, "") : "";
  if (rawPhone && (phoneDigits.length < 7 || phoneDigits.length > 15)) {
    throw new InputValidationError("phone must contain 7 to 15 digits");
  }

  if (!phoneDigits && (!name || name.length < 2)) {
    throw new InputValidationError("Provide a valid phone or a name of at least 2 characters");
  }

  return {
    phone: phoneDigits || null,
    name,
    camp,
  };
}

export class RegistrationValidationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "RegistrationValidationError";
  }
}

const GOVERNORATES = new Set([
  "مأرب", "تعز", "عدن", "الحديدة", "حجة", "صنعاء", "إب", "ذمار",
  "لحج", "أبين", "الضالع", "شبوة", "حضرموت", "الجوف", "صعدة", "عمران",
  "البيضاء", "المحويت", "ريمة", "المهرة", "سقطرى",
]);
const HOUSING_TYPES = new Set([
  "خيمة", "مأوى جماعي", "مسكن مستأجر", "عند أقارب/مستضيفين", "مأوى طارئ / العراء",
]);
const PRIORITY_LEVELS = new Set(["حرجة", "عالية", "متوسطة"]);

export type PublicRegistrationInput = {
  head_name: string;
  phone: string;
  governorate: string;
  district: string;
  camp: string | null;
  males_count: number;
  females_count: number;
  children_under5: number;
  housing_type: string;
  priority_level: string;
  informed_consent: true;
  whatsapp_number: string | null;
  whatsapp_consent: boolean;
};

function textField(value: unknown, field: string, min: number, max: number, optional = false): string | null {
  if (optional && (value === undefined || value === null || value === "")) return null;
  if (typeof value !== "string") throw new RegistrationValidationError(field + "_invalid");
  const normalized = value.trim().replace(/\s+/g, " ");
  if (normalized.length < min || normalized.length > max) {
    throw new RegistrationValidationError(field + "_length_invalid");
  }
  return normalized;
}

function countField(value: unknown, field: string): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0) {
    throw new RegistrationValidationError(field + "_invalid");
  }
  return value;
}

function normalizeDigits(value: string): string {
  const arabic = "٠١٢٣٤٥٦٧٨٩";
  const persian = "۰۱۲۳۴۵۶۷۸۹";
  return value.replace(/[٠-٩۰-۹]/g, (digit) => {
    const index = arabic.indexOf(digit);
    return String(index >= 0 ? index : persian.indexOf(digit));
  });
}

/** Pure syntax checks only; no lifecycle, persistence, CAPTCHA, rate-limit, or eligibility decisions. */
export function parsePublicRegistrationInput(value: unknown): PublicRegistrationInput {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new RegistrationValidationError("body_invalid");
  }
  const body = value as Record<string, unknown>;
  const allowed = new Set([
    "head_name", "phone", "governorate", "district", "camp",
    "males_count", "females_count", "children_under5", "housing_type",
    "priority_level", "informed_consent", "whatsapp_number", "whatsapp_consent",
  ]);
  if (Object.keys(body).some((key) => !allowed.has(key))) {
    throw new RegistrationValidationError("unsupported_field");
  }

  const headName = textField(body.head_name, "head_name", 2, 120)!;
  const rawPhone = normalizeDigits(textField(body.phone, "phone", 7, 32)!);
  if (!/^[+0-9()\s.-]+$/.test(rawPhone)) throw new RegistrationValidationError("phone_invalid");
  const phone = rawPhone.replace(/\D/g, "");
  if (phone.length < 7 || phone.length > 15) throw new RegistrationValidationError("phone_invalid");

  const governorate = textField(body.governorate, "governorate", 2, 40)!;
  if (!GOVERNORATES.has(governorate)) throw new RegistrationValidationError("governorate_invalid");
  const district = textField(body.district, "district", 2, 100)!;
  const camp = textField(body.camp, "camp", 1, 160, true);

  const housingType = textField(body.housing_type, "housing_type", 2, 80)!;
  if (!HOUSING_TYPES.has(housingType)) throw new RegistrationValidationError("housing_type_invalid");
  const priorityLevel = textField(body.priority_level, "priority_level", 2, 20)!;
  if (!PRIORITY_LEVELS.has(priorityLevel)) throw new RegistrationValidationError("priority_level_invalid");

  if (body.informed_consent !== true) throw new RegistrationValidationError("informed_consent_required");
  if (body.whatsapp_consent !== undefined && typeof body.whatsapp_consent !== "boolean") {
    throw new RegistrationValidationError("whatsapp_consent_invalid");
  }

  let whatsappNumber: string | null = null;
  if (body.whatsapp_number !== undefined && body.whatsapp_number !== null && body.whatsapp_number !== "") {
    const normalized = normalizeDigits(String(body.whatsapp_number).trim());
    if (!/^7\d{8}$/.test(normalized)) throw new RegistrationValidationError("whatsapp_number_invalid");
    whatsappNumber = normalized;
  }

  return {
    head_name: headName,
    phone,
    governorate,
    district,
    camp,
    males_count: countField(body.males_count, "males_count"),
    females_count: countField(body.females_count, "females_count"),
    children_under5: countField(body.children_under5, "children_under5"),
    housing_type: housingType,
    priority_level: priorityLevel,
    informed_consent: true,
    whatsapp_number: whatsappNumber,
    whatsapp_consent: body.whatsapp_consent === true,
  };
}
